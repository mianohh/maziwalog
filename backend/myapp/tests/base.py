"""Shared fixtures for the MaziwaLog API test suite."""

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from ..models import Cooler, DailyMilkRate, Farmer, Membership

User = get_user_model()


class ApiTestCase(APITestCase):
    """
    One workspace with a user per role, plus a genuine superuser.

    Every request goes out the way the SPA sends it: ``Token`` auth and the
    ``X-Cooler-ID`` header, so the middleware and the permissions under test
    are the production ones.
    """

    @classmethod
    def setUpTestData(cls):
        cls.cooler = Cooler.objects.create(
            name="Refactor Coolers",
            county="Nyandarua",
            till_or_paybill="121122",
            account_prefix="RF",
        )
        DailyMilkRate.objects.create(
            cooler=cls.cooler, rate_per_litre_kes="50.00"
        )

        cls.manager = User.objects.create_user(
            "manager@example.com", password="correct-horse-9", full_name="M Manager"
        )
        cls.clerk = User.objects.create_user(
            "clerk@example.com", password="correct-horse-9", full_name="C Clerk"
        )
        cls.farmer_user = User.objects.create_user(
            "farmer@example.com", password="correct-horse-9", full_name="F Farmer"
        )
        cls.staff = User.objects.create_user(
            "staff@example.com", password="correct-horse-9", full_name="S Staff",
            is_staff=True,
        )
        cls.superuser = User.objects.create_superuser(
            "root@example.com", password="correct-horse-9"
        )

        for user, role in (
            (cls.manager, Membership.Role.MANAGER),
            (cls.clerk, Membership.Role.CLERK),
            (cls.farmer_user, Membership.Role.FARMER),
        ):
            Membership.objects.create(user=user, cooler=cls.cooler, role=role)

        cls.farmer = Farmer.objects.create(
            cooler=cls.cooler,
            user=cls.farmer_user,
            member_number="RF-0001",
            full_name="F Farmer",
            phone_number="254712345678",
        )

    def client_for(self, user) -> APIClient:
        """An API client authenticated as ``user`` in the test workspace."""
        client = APIClient()
        token = user.auth_token.key if hasattr(user, "auth_token") else None
        if token is None:
            from rest_framework.authtoken.models import Token

            token = Token.objects.get_or_create(user=user)[0].key
        client.credentials(
            HTTP_AUTHORIZATION=f"Token {token}",
            HTTP_X_COOLER_ID=str(self.cooler.id),
        )
        return client

    def anon(self) -> APIClient:
        client = APIClient()
        client.credentials(HTTP_X_COOLER_ID=str(self.cooler.id))
        return client
