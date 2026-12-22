"""Auth endpoints: register, login, identity, password reset."""

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework import status

from ..models import Membership
from .base import ApiTestCase

User = get_user_model()


class AuthTests(ApiTestCase):
    def test_login_returns_identity_and_token(self):
        response = self.client.post(
            "/api/v1/auth/token/",
            {"email": "manager@example.com", "password": "correct-horse-9"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["token"])
        self.assertEqual(response.data["role"], Membership.Role.MANAGER)
        self.assertEqual(response.data["active_cooler_id"], self.cooler.id)

    def test_login_rejects_bad_password(self):
        response = self.client.post(
            "/api/v1/auth/token/",
            {"email": "manager@example.com", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("token", response.data)

    def test_me_requires_token(self):
        self.assertEqual(
            self.anon().get("/api/v1/auth/me/").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_me_returns_identity(self):
        response = self.client_for(self.clerk).get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "clerk@example.com")
        self.assertEqual(response.data["role"], Membership.Role.CLERK)

    def test_register_creates_account_and_membership(self):
        response = self.anon().post(
            "/api/v1/auth/register/",
            {
                "full_name": "New Farmer",
                "email": "newfarmer@example.com",
                "password": "a-perfectly-fine-passphrase",
                "password_confirmation": "a-perfectly-fine-passphrase",
                "account_type": "FARMER",
                "cooler_id": self.cooler.id,
                "phone_number": "0712345678",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["token"])
        user = User.objects.get(email="newfarmer@example.com")
        self.assertTrue(
            Membership.objects.filter(
                user=user, cooler=self.cooler, role=Membership.Role.FARMER
            ).exists()
        )

    def test_register_rejects_duplicate_email(self):
        payload = {
            "full_name": "Dup",
            "email": "manager@example.com",
            "password": "a-perfectly-fine-passphrase",
            "password_confirmation": "a-perfectly-fine-passphrase",
            "account_type": "FARMER",
            "cooler_id": self.cooler.id,
            "phone_number": "0712345678",
        }
        response = self.anon().post("/api/v1/auth/register/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_rejects_clerk_self_signup(self):
        ## Self-service signup is farmer-only: a clerk is granted by a manager
        ## through /auth/approve-clerk/. Without this the anonymous register
        ## endpoint would let anyone join any active cooler as a clerk and
        ## read its member register, credit ledger and payment numbers.
        response = self.anon().post(
            "/api/v1/auth/register/",
            {
                "full_name": "Crafty Clerk",
                "email": "crafty@example.com",
                "password": "a-perfectly-fine-passphrase",
                "password_confirmation": "a-perfectly-fine-passphrase",
                "account_type": "CLERK",
                "cooler_id": self.cooler.id,
                "phone_number": "0712345678",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("account_type", response.data)
        self.assertFalse(User.objects.filter(email="crafty@example.com").exists())

    def test_register_enforces_password_validators(self):
        payload = {
            "full_name": "Weak",
            "email": "weak@example.com",
            "password": "12345678",
            "password_confirmation": "12345678",
            "account_type": "FARMER",
            "cooler_id": self.cooler.id,
            "phone_number": "0712345678",
        }
        response = self.anon().post("/api/v1/auth/register/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_workspace_setup_rejects_clerk_self_signup(self):
        ## The Google hand-off path has the same exposure as /register/: an
        ## authenticated newcomer must not be able to claim a staff role in a
        ## cooler they simply chose from a list.
        response = self.client_for(self.farmer_user).post(
            "/api/v1/auth/workspace-setup/",
            {"cooler_id": self.cooler.id, "account_type": "CLERK"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("account_type", response.data)

    def test_registration_options_lists_active_coolers(self):
        response = self.anon().get("/api/v1/auth/registration-options/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [c["name"] for c in response.data["coolers"]]
        self.assertIn("Refactor Coolers", names)

    def test_password_reset_never_enumerates(self):
        known = self.anon().post(
            "/api/v1/auth/password-reset/",
            {"email": "manager@example.com"},
            format="json",
        )
        unknown = self.anon().post(
            "/api/v1/auth/password-reset/",
            {"email": "nobody@example.com"},
            format="json",
        )
        self.assertEqual(known.status_code, status.HTTP_200_OK)
        self.assertEqual(unknown.status_code, status.HTTP_200_OK)
        self.assertEqual(known.data, unknown.data)

    def test_password_reset_confirm_notifies_by_email(self):
        uid = urlsafe_base64_encode(force_bytes(self.manager.pk))
        token = default_token_generator.make_token(self.manager)
        response = self.anon().post(
            f"/api/v1/auth/password-reset/confirm/{uid}/{token}/",
            {
                "password": "fresh-passphrase-7",
                "password_confirmation": "fresh-passphrase-7",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("password was changed", mail.outbox[0].subject)
        self.assertIn(self.manager.email, mail.outbox[0].to)
        ## The new password actually works.
        login = self.client.post(
            "/api/v1/auth/token/",
            {"email": self.manager.email, "password": "fresh-passphrase-7"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)

    def test_logout_revokes_token(self):
        client = self.client_for(self.manager)
        self.assertEqual(client.post("/api/v1/auth/logout/").status_code, 204)
        self.assertEqual(
            client.get("/api/v1/auth/me/").status_code, status.HTTP_401_UNAUTHORIZED
        )
