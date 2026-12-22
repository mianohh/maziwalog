"""Role matrix: who may call what (mirrors the SPA's route guards)."""

from unittest.mock import patch

from rest_framework import status

from ..models import Farmer, Membership, MpesaTransaction
from .base import ApiTestCase


class RoleMatrixTests(ApiTestCase):
    ## Statements - manager-level only (SPA: /app/statements is MANAGER_ROLES).

    def test_clerk_cannot_list_statements(self):
        response = self.client_for(self.clerk).get("/api/v1/statements/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_farmer_cannot_list_statements(self):
        response = self.client_for(self.farmer_user).get("/api/v1/statements/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_manager_can_list_statements(self):
        response = self.client_for(self.manager).get("/api/v1/statements/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_cooler_admin_can_list_statements(self):
        admin = self._coolers_admin()
        response = self.client_for(admin).get("/api/v1/statements/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    ## Payments - staff history, but STK push is open to every member.

    def test_farmer_cannot_list_payments(self):
        response = self.client_for(self.farmer_user).get("/api/v1/payments/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_clerk_can_list_payments(self):
        response = self.client_for(self.clerk).get("/api/v1/payments/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @patch("myapp.services.initiate_stk_push")
    def test_manager_can_initiate_stk_push(self, initiate):
        ## Regression: managers see the Payments screen but used to get 403
        ## here because the endpoint only allowed FARMER + CLERK.
        txn = MpesaTransaction(
            cooler=self.cooler,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            amount_kes=100,
            phone_number="254712345678",
            account_reference="RF",
            checkout_request_id="ws-co-1",
            status=MpesaTransaction.Status.PENDING,
        )
        initiate.return_value = txn
        response = self.client_for(self.manager).post(
            "/api/v1/payments/stk-push/",
            {"phone": "0712345678", "amount": "100", "member_number": "RF-0001"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    @patch("myapp.services.initiate_stk_push")
    def test_farmer_can_prompt_own_debt(self, initiate):
        txn = MpesaTransaction(
            cooler=self.cooler,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            amount_kes=50,
            phone_number="254712345678",
            account_reference="RF",
            checkout_request_id="ws-co-2",
            status=MpesaTransaction.Status.PENDING,
        )
        initiate.return_value = txn
        response = self.client_for(self.farmer_user).post(
            "/api/v1/payments/stk-push/",
            {"phone": "254712345678", "amount": "50"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    ## Rates - writing is manager-level (SPA: /app/settings is MANAGER_ROLES).

    def test_clerk_cannot_change_rate(self):
        response = self.client_for(self.clerk).post(
            "/api/v1/cooler/rates/", {"rate_per_litre_kes": "55"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_manager_can_change_rate(self):
        response = self.client_for(self.manager).post(
            "/api/v1/cooler/rates/", {"rate_per_litre_kes": "55"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_any_member_can_read_rates(self):
        response = self.client_for(self.farmer_user).get("/api/v1/cooler/rates/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    ## Intake - clerk and manager record deliveries; farmers do not.

    def test_clerk_can_record_intake(self):
        response = self.client_for(self.clerk).post(
            "/api/v1/intake/",
            {"member_number": "RF-0001", "session": "MORNING", "accepted_litres": "12.50"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_farmer_cannot_record_intake(self):
        response = self.client_for(self.farmer_user).post(
            "/api/v1/intake/",
            {"member_number": "RF-0001", "session": "MORNING", "accepted_litres": "12.50"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_duplicate_intake_is_rejected(self):
        payload = {
            "member_number": "RF-0001",
            "session": "EVENING",
            "accepted_litres": "10.00",
        }
        first = self.client_for(self.clerk).post("/api/v1/intake/", payload, format="json")
        second = self.client_for(self.clerk).post("/api/v1/intake/", payload, format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)

    ## Superuser administration.

    def test_cooler_admin_cannot_mint_cooler_admins(self):
        admin = self._coolers_admin()
        response = self.client_for(admin).post(
            "/api/v1/admin/cooler-admins/",
            {"email": "another@example.com", "cooler_id": self.cooler.id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_user_is_not_enough_to_mint_cooler_admins(self):
        response = self.client_for(self.staff).post(
            "/api/v1/admin/cooler-admins/",
            {"email": "another@example.com", "cooler_id": self.cooler.id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_superuser_can_grant_and_revoke(self):
        grant = self.client_for(self.superuser).post(
            "/api/v1/admin/cooler-admins/",
            {"email": "newadmin@example.com", "cooler_id": self.cooler.id},
            format="json",
        )
        self.assertEqual(grant.status_code, status.HTTP_201_CREATED, grant.data)
        revoke = self.client_for(self.superuser).delete(
            f"/api/v1/admin/cooler-admins/{grant.data['id']}/"
        )
        self.assertEqual(revoke.status_code, status.HTTP_200_OK)
        self.assertFalse(
            Membership.objects.filter(
                user__email="newadmin@example.com", is_active=True
            ).exists()
        )

    ## Approve clerk - manager-level.

    def test_manager_can_approve_clerk(self):
        response = self.client_for(self.manager).post(
            "/api/v1/auth/approve-clerk/", {"email": "farmer@example.com"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.farmer_user.refresh_from_db()
        membership = Membership.objects.get(user=self.farmer_user, cooler=self.cooler)
        self.assertEqual(membership.role, Membership.Role.CLERK)

    def test_clerk_cannot_approve_clerk(self):
        response = self.client_for(self.clerk).post(
            "/api/v1/auth/approve-clerk/", {"email": "farmer@example.com"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_approve_clerk_cannot_demote_a_manager(self):
        ## Promotion only ever runs farmer -> clerk. Without that rule one
        ## manager account could rewrite a MANAGER down to clerk and strip
        ## the cooperative of its own administration in a single request.
        response = self.client_for(self.manager).post(
            "/api/v1/auth/approve-clerk/", {"email": "manager@example.com"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        membership = Membership.objects.get(user=self.manager, cooler=self.cooler)
        self.assertEqual(membership.role, Membership.Role.MANAGER)

    def test_approve_clerk_cannot_demote_a_cooler_admin(self):
        admin = self._coolers_admin()
        response = self.client_for(self.manager).post(
            "/api/v1/auth/approve-clerk/", {"email": admin.email}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        membership = Membership.objects.get(user=admin, cooler=self.cooler)
        self.assertEqual(membership.role, Membership.Role.COOLER_ADMIN)

    def test_approve_clerk_twice_stays_a_clerk(self):
        first = self.client_for(self.manager).post(
            "/api/v1/auth/approve-clerk/", {"email": "farmer@example.com"}, format="json"
        )
        second = self.client_for(self.manager).post(
            "/api/v1/auth/approve-clerk/", {"email": "farmer@example.com"}, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        ## Re-approving is a no-op rather than an error, so a double click on
        ## the same member does not read as a failure.
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        membership = Membership.objects.get(user=self.farmer_user, cooler=self.cooler)
        self.assertEqual(membership.role, Membership.Role.CLERK)

    ## Cross-tenant isolation.

    def test_foreign_cooler_header_falls_back_to_own_workspace(self):
        from ..models import Cooler

        other = Cooler.objects.create(
            name="Other Co-op", county="Kiambu", till_or_paybill="999", account_prefix="OT"
        )
        Farmer.objects.create(
            cooler=other,
            member_number="OT-0001",
            full_name="Stranger",
            phone_number="254700000001",
        )

        from rest_framework.authtoken.models import Token

        client = self.client_for(self.manager)  ## ensures the token exists
        client.credentials(
            HTTP_AUTHORIZATION=f"Token {Token.objects.get_or_create(user=self.manager)[0].key}",
            HTTP_X_COOLER_ID=str(other.id),
        )
        response = client.get("/api/v1/farmers/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        member_numbers = [row["member_number"] for row in response.data]
        ## The caller has no membership in `other`, so the middleware keeps
        ## them in their own workspace instead of leaking the foreign one.
        self.assertIn("RF-0001", member_numbers)
        self.assertNotIn("OT-0001", member_numbers)

    def _coolers_admin(self):
        """A user holding COOLER_ADMIN in this workspace."""
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_user(
            "cooleradmin@example.com", password="correct-horse-9", full_name="CA"
        )
        Membership.objects.create(
            user=user, cooler=self.cooler, role=Membership.Role.COOLER_ADMIN
        )
        return user
