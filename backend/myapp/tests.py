"""
Focused smoke suite for the live Render deployment.

These are the failure modes that would silently break production: losing
tenant isolation, letting a duplicate row through, mis-stating a farmer's
payout, or an endpoint that needs the database to answer a health probe.

Run with:

    python manage.py test --settings=maziwalog.test_settings
"""

from decimal import Decimal

from django.core import mail
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from . import services
from .models import (
    Cooler,
    DailyMilkRate,
    Farmer,
    Membership,
    MilkIntake,
    MonthlyStatement,
    MpesaTransaction,
    StoreCreditTransaction,
    User,
)

TODAY = timezone.localdate()
MONTH_START = TODAY.replace(day=1)
RATE = Decimal("60.00")


class WorkspaceMixin:
    """Two isolated coolers, each with a manager, clerk and farmer."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()  # DRF throttles share the cache between test cases
        self.client = APIClient()

        self.cooler_a = Cooler.objects.create(
            name="Alpha Dairy", county="Nakuru", till_or_paybill="111111",
            account_prefix="AA",
        )
        self.cooler_b = Cooler.objects.create(
            name="Beta Dairy", county="Kiambu", till_or_paybill="222222",
            account_prefix="BB",
        )
        for cooler in (self.cooler_a, self.cooler_b):
            DailyMilkRate.objects.create(
                cooler=cooler, effective_date=MONTH_START, rate_per_litre_kes=RATE
            )

        self.manager_a = self._user("manager@alpha.test", "Manager A")
        self._membership(self.manager_a, self.cooler_a, Membership.Role.MANAGER)
        self.clerk_a = self._user("clerk@alpha.test", "Clerk A")
        self._membership(self.clerk_a, self.cooler_a, Membership.Role.CLERK)
        self.manager_b = self._user("manager@beta.test", "Manager B")
        self._membership(self.manager_b, self.cooler_b, Membership.Role.MANAGER)

        self.farmer_a = Farmer.objects.create(
            cooler=self.cooler_a, member_number="AA-0001", full_name="Jane Wanjiku",
            phone_number="254711000001",
        )
        self.farmer_b = Farmer.objects.create(
            cooler=self.cooler_b, member_number="BB-0001", full_name="John Otieno",
            phone_number="254711000002",
        )

    @staticmethod
    def _user(email, full_name):
        return User.objects.create_user(
            email=email, password="correct-horse-battery", full_name=full_name
        )

    @staticmethod
    def _membership(user, cooler, role):
        return Membership.objects.create(user=user, cooler=cooler, role=role)

    def auth_as(self, user, cooler=None):
        """Authenticate the DRF client and optionally pin the workspace header."""
        response = self.client.post(
            "/api/v1/auth/token/",
            {"email": user.email, "password": "correct-horse-battery"},
            format="json",
        )
        assert response.status_code == 200, response.data
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        if cooler is not None:
            self.client.credentials(
                HTTP_AUTHORIZATION=f"Token {response.data['token']}",
                HTTP_X_COOLER_ID=str(cooler.pk),
            )
        return response.data


class HealthEndpointTests(WorkspaceMixin, TestCase):
    def test_health_answers_without_touching_the_database(self):
        with self.assertNumQueries(0):
            response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class AuthenticationTests(WorkspaceMixin, TestCase):
    def test_token_login_returns_identity_and_memberships(self):
        payload = self.auth_as(self.manager_a)
        self.assertEqual(payload["email"], self.manager_a.email)
        self.assertEqual(payload["role"], Membership.Role.MANAGER)
        self.assertEqual(payload["active_cooler_id"], self.cooler_a.pk)

    def test_wrong_password_is_rejected(self):
        response = self.client.post(
            "/api/v1/auth/token/",
            {"email": self.manager_a.email, "password": "nope"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_register_rejects_a_duplicate_email(self):
        response = self.client.post(
            "/api/v1/auth/register/",
            {
                "full_name": "Dup",
                "email": self.manager_a.email,
                "account_type": "FARMER",
                "cooler_id": self.cooler_a.pk,
                "phone_number": "0711000009",
                "password": "another-passphrase",
                "password_confirmation": "another-passphrase",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_register_creates_membership_and_farmer_profile(self):
        response = self.client.post(
            "/api/v1/auth/register/",
            {
                "full_name": "New Farmer",
                "email": "new.farmer@alpha.test",
                "account_type": "FARMER",
                "cooler_id": self.cooler_a.pk,
                "phone_number": "0711000008",
                "password": "another-passphrase",
                "password_confirmation": "another-passphrase",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(email="new.farmer@alpha.test")
        self.assertTrue(Farmer.objects.filter(user=user, cooler=self.cooler_a).exists())
        # Sequential numbering must not collide with the seeded AA-0001.
        self.assertEqual(
            Farmer.objects.get(user=user).member_number, "AA-0002"
        )

    def test_password_reset_revokes_existing_api_tokens(self):
        self.auth_as(self.manager_a)
        from rest_framework.authtoken.models import Token

        self.assertEqual(Token.objects.filter(user=self.manager_a).count(), 1)

        self.client.post(
            "/api/v1/auth/password-reset/",
            {"email": self.manager_a.email},
            format="json",
        )
        body = mail.outbox[0].body
        uid = body.split("/password-reset/confirm/")[1].split("/")[0]
        token = body.split("/password-reset/confirm/")[1].split("/")[1].strip()

        response = self.client.post(
            f"/api/v1/auth/password-reset/confirm/{uid}/{token}/",
            {"password": "brand-new-passphrase", "password_confirmation": "brand-new-passphrase"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Token.objects.filter(user=self.manager_a).count(), 0)

    def test_password_reset_rejects_a_tampered_token(self):
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        uid = urlsafe_base64_encode(force_bytes(self.manager_a.pk))
        response = self.client.post(
            f"/api/v1/auth/password-reset/confirm/{uid}/not-a-real-token/",
            {"password": "brand-new-passphrase", "password_confirmation": "brand-new-passphrase"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            User.objects.get(pk=self.manager_a.pk).check_password(
                "correct-horse-battery"
            ),
            True,
        )


class TenantIsolationTests(WorkspaceMixin, TestCase):
    def test_list_endpoints_only_return_the_active_workspace(self):
        MilkIntake.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a, session="MORNING",
            accepted_litres=Decimal("30.00"), recorded_by=self.clerk_a,
        )
        MilkIntake.objects.create(
            cooler=self.cooler_b, farmer=self.farmer_b, session="MORNING",
            accepted_litres=Decimal("99.00"), recorded_by=self.manager_b,
        )

        self.auth_as(self.clerk_a, cooler=self.cooler_a)
        rows = self.client.get("/api/v1/intake/").json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["member_number"], "AA-0001")

    def test_another_workspaces_id_does_not_leak_its_rows(self):
        """A forged X-Cooler-ID must fall back to the caller's own membership."""
        self.auth_as(self.manager_a)
        response = self.client.get(
            "/api/v1/farmers/", HTTP_X_COOLER_ID=str(self.cooler_b.pk)
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {row["member_number"] for row in response.json()}, {"AA-0001"}
        )

    def test_cross_tenant_detail_is_404(self):
        statement = MonthlyStatement.objects.create(
            cooler=self.cooler_b, farmer=self.farmer_b, year=TODAY.year,
            month=TODAY.month, applied_rate_kes=RATE,
        )
        self.auth_as(self.manager_a, cooler=self.cooler_a)
        response = self.client.get(f"/api/v1/statements/{statement.pk}/detail/")
        self.assertEqual(response.status_code, 404)

        response = self.client.get("/api/v1/farmers/BB-0001/summary/")
        self.assertEqual(response.status_code, 404)

    def test_farmer_without_membership_is_denied_business_endpoints(self):
        outsider = self._user("outsider@test.test", "Outsider")
        self.auth_as(outsider)
        response = self.client.get("/api/v1/dashboard/")
        self.assertEqual(response.status_code, 403)


class IntakeTests(WorkspaceMixin, TestCase):
    def _payload(self, **overrides):
        payload = {
            "member_number": "AA-0001",
            "session": "MORNING",
            "accepted_litres": "42.50",
        }
        payload.update(overrides)
        return payload

    def test_clerk_records_a_delivery(self):
        self.auth_as(self.clerk_a, cooler=self.cooler_a)
        response = self.client.post("/api/v1/intake/", self._payload(), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        intake = MilkIntake.objects.get()
        self.assertEqual(intake.recorded_by, self.clerk_a)
        self.assertEqual(intake.cooler, self.cooler_a)

    def test_farmer_cannot_record_intake(self):
        farmer_user = self._user("farmer@alpha.test", "Farmer User")
        self._membership(farmer_user, self.cooler_a, Membership.Role.FARMER)
        self.auth_as(farmer_user, cooler=self.cooler_a)
        response = self.client.post("/api/v1/intake/", self._payload(), format="json")
        self.assertEqual(response.status_code, 403)

    def test_duplicate_session_is_rejected(self):
        self.auth_as(self.clerk_a, cooler=self.cooler_a)
        self.client.post("/api/v1/intake/", self._payload(), format="json")
        response = self.client.post("/api/v1/intake/", self._payload(), format="json")
        self.assertEqual(response.status_code, 400)

    def test_rejection_without_a_reason_is_rejected(self):
        self.auth_as(self.clerk_a, cooler=self.cooler_a)
        response = self.client.post(
            "/api/v1/intake/",
            self._payload(accepted_litres="0.00", rejected_litres="4.00"),
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_intake_for_another_workspace_is_404(self):
        self.auth_as(self.clerk_a, cooler=self.cooler_a)
        response = self.client.post(
            "/api/v1/intake/", self._payload(member_number="BB-0001"), format="json"
        )
        self.assertEqual(response.status_code, 404)


class StatementTests(WorkspaceMixin, TestCase):
    def setUp(self):
        super().setUp()
        MilkIntake.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a, session="MORNING",
            accepted_litres=Decimal("100.00"), recorded_by=self.clerk_a,
        )
        StoreCreditTransaction.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a, item_name="Dairy meal",
            quantity=Decimal("1.00"), unit_price_kes=Decimal("500.00"),
            recorded_by=self.clerk_a,
        )

    def test_statement_math_is_litres_times_rate_minus_credit(self):
        statement = services.generate_monthly_statement(
            self.farmer_a, TODAY.year, TODAY.month
        )
        self.assertEqual(statement.gross_earnings_kes, Decimal("6000.00"))
        self.assertEqual(statement.store_credit_deducted_kes, Decimal("500.00"))
        self.assertEqual(statement.net_payout_kes, Decimal("5500.00"))
        self.assertEqual(statement.payout_status, MonthlyStatement.PayoutStatus.PENDING)

    def test_debtor_with_more_credit_than_earnings_is_flagged(self):
        StoreCreditTransaction.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a, item_name="Mineral salts",
            quantity=Decimal("1.00"), unit_price_kes=Decimal("9000.00"),
            recorded_by=self.clerk_a,
        )
        statement = services.generate_monthly_statement(
            self.farmer_a, TODAY.year, TODAY.month
        )
        self.assertEqual(statement.net_payout_kes, Decimal("-3500.00"))
        self.assertEqual(
            statement.payout_status, MonthlyStatement.PayoutStatus.DEBT_CARRYOVER
        )

    def test_manager_generates_and_reads_the_month(self):
        self.auth_as(self.manager_a, cooler=self.cooler_a)
        response = self.client.post(
            "/api/v1/statements/",
            {"year": TODAY.year, "month": TODAY.month},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json()["generated"], 1)
        self.assertEqual(response.json()["totals"]["net"], "5500.00")

    def test_receipt_codes_are_unique_across_statements(self):
        other = Farmer.objects.create(
            cooler=self.cooler_a, member_number="AA-0002", full_name="Other Farmer",
            phone_number="254711000003",
        )
        first = services.generate_monthly_statement(self.farmer_a, TODAY.year, TODAY.month)
        second = services.generate_monthly_statement(other, TODAY.year, TODAY.month)

        self.auth_as(self.manager_a, cooler=self.cooler_a)
        response = self.client.post(
            f"/api/v1/statements/{first.pk}/mark-paid/",
            {"receipt": "SFF7XK21LM"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            f"/api/v1/statements/{second.pk}/mark-paid/",
            {"receipt": "SFF7XK21LM"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        second.refresh_from_db()
        self.assertEqual(second.payout_status, MonthlyStatement.PayoutStatus.PENDING)


class FarmerPortalTests(WorkspaceMixin, TestCase):
    def setUp(self):
        super().setUp()
        MilkIntake.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a, session="MORNING",
            accepted_litres=Decimal("10.00"), recorded_by=self.clerk_a,
        )
        self.farmer_user = self._user("jane@alpha.test", "Jane Wanjiku")
        self._membership(self.farmer_user, self.cooler_a, Membership.Role.FARMER)
        self.farmer_a.user = self.farmer_user
        self.farmer_a.save(update_fields=["user"])

    def test_farmer_sees_only_their_own_position(self):
        self.auth_as(self.farmer_user, cooler=self.cooler_a)
        payload = self.client.get("/api/v1/farmer/portal/").json()
        self.assertEqual(payload["farmer"]["member_number"], "AA-0001")
        self.assertEqual(payload["summary"]["accepted_litres"], "10.00")
        self.assertEqual(payload["summary"]["net_kes"], "600.00")

    def test_manager_without_a_profile_gets_a_clear_403(self):
        self.auth_as(self.manager_a, cooler=self.cooler_a)
        response = self.client.get("/api/v1/farmer/portal/")
        self.assertEqual(response.status_code, 403)

    def test_summary_endpoint_is_workspace_scoped(self):
        self.auth_as(self.farmer_user, cooler=self.cooler_a)
        response = self.client.get("/api/v1/farmers/AA-0001/summary/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["net_kes"], "600.00")

        response = self.client.get("/api/v1/farmers/BB-0001/summary/")
        self.assertEqual(response.status_code, 404)


class RegistrationServiceTests(WorkspaceMixin, TestCase):
    def test_attaching_twice_is_idempotent(self):
        user = self._user("twice@alpha.test", "Twice")
        services.attach_membership(user, self.cooler_a, Membership.Role.CLERK)
        services.attach_membership(user, self.cooler_a, Membership.Role.CLERK)
        self.assertEqual(Membership.objects.filter(user=user).count(), 1)

    def test_farmer_registration_allocates_the_next_member_number(self):
        user = self._user("third@alpha.test", "Third")
        services.attach_membership(
            user, self.cooler_a, Membership.Role.FARMER, phone="0711000007"
        )
        farmer = Farmer.objects.get(user=user)
        self.assertEqual(farmer.member_number, "AA-0002")
        self.assertEqual(farmer.phone_number, "254711000007")

    def test_member_numbers_stay_inside_one_workspace(self):
        user = self._user("beta@beta.test", "Beta Farmer")
        services.attach_membership(user, self.cooler_b, Membership.Role.FARMER)
        self.assertEqual(Farmer.objects.get(user=user).member_number, "BB-0002")


class DashboardTests(WorkspaceMixin, TestCase):
    def setUp(self):
        super().setUp()
        MilkIntake.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a, session="MORNING",
            accepted_litres=Decimal("100.00"), recorded_by=self.clerk_a,
        )
        MilkIntake.objects.create(
            cooler=self.cooler_b, farmer=self.farmer_b, session="MORNING",
            accepted_litres=Decimal("777.00"), recorded_by=self.manager_b,
        )

    def test_dashboard_counts_only_the_active_workspace(self):
        self.auth_as(self.manager_a, cooler=self.cooler_a)
        payload = self.client.get("/api/v1/dashboard/").json()
        self.assertEqual(payload["stats"]["litres_today"], 100.0)
        self.assertEqual(payload["stats"]["gross_month"], 6000.0)
        self.assertEqual(payload["stats"]["farmers"], 1)
        self.assertEqual(len(payload["recent_intakes"]), 1)

    def test_dashboard_uses_the_local_calendar_day(self):
        """`litres_today` must follow Africa/Nairobi, not the UTC server clock."""
        from django.utils import timezone as tz

        MilkIntake.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a, session="EVENING",
            accepted_litres=Decimal("5.00"), recorded_by=self.clerk_a,
            collection_date=tz.localdate(),
        )
        self.auth_as(self.manager_a, cooler=self.cooler_a)
        payload = self.client.get("/api/v1/dashboard/").json()
        self.assertEqual(payload["today"], tz.localdate().isoformat())
        self.assertEqual(payload["stats"]["litres_today"], 105.0)


class DarajaTests(TestCase):
    def test_stk_password_timestamp_is_east_african_time(self):
        """Render's clock is UTC; Daraja rejects a timestamp that is not EAT."""
        from .daraja import DarajaClient

        _, timestamp = DarajaClient(shortcode="174379", passkey="x")._generate_password(
            "174379", "x"
        )
        self.assertEqual(timestamp, timezone.localtime().strftime("%Y%m%d%H%M%S"))
        self.assertEqual(len(timestamp), 14)
        self.assertNotEqual(timestamp, timezone.now().strftime("%Y%m%d%H%M%S"))


class PaymentTests(WorkspaceMixin, TestCase):
    def test_payment_history_is_workspace_scoped(self):
        MpesaTransaction.objects.create(
            cooler=self.cooler_a, farmer=self.farmer_a,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            amount_kes=Decimal("500.00"), phone_number="254711000001",
            account_reference="Maziwalog", checkout_request_id="a-1",
            status=MpesaTransaction.Status.SUCCESS,
            mpesa_receipt_number="RCPT1",
        )
        MpesaTransaction.objects.create(
            cooler=self.cooler_b, farmer=self.farmer_b,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            amount_kes=Decimal("900.00"), phone_number="254711000002",
            account_reference="Maziwalog", checkout_request_id="b-1",
            status=MpesaTransaction.Status.SUCCESS,
            mpesa_receipt_number="RCPT2",
        )
        self.auth_as(self.manager_a, cooler=self.cooler_a)
        rows = self.client.get("/api/v1/payments/").json()
        self.assertEqual([row["mpesa_receipt_number"] for row in rows], ["RCPT1"])

    def test_status_endpoint_is_workspace_scoped(self):
        MpesaTransaction.objects.create(
            cooler=self.cooler_b,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            amount_kes=Decimal("900.00"), phone_number="254711000002",
            account_reference="Maziwalog", checkout_request_id="secret-b-1",
            status=MpesaTransaction.Status.PENDING,
        )
        self.auth_as(self.manager_a, cooler=self.cooler_a)
        response = self.client.get("/api/v1/payments/status/secret-b-1/")
        self.assertEqual(response.status_code, 404)
