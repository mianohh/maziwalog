"""Statements: generation, totals, payout marking, detail and PDF."""

from decimal import Decimal

from django.utils import timezone
from rest_framework import status

from ..models import MilkIntake, MonthlyStatement
from .base import ApiTestCase


class StatementTests(ApiTestCase):
    def setUp(self):
        MilkIntake.objects.create(
            cooler=self.cooler,
            farmer=self.farmer,
            collection_date=timezone.localdate(),
            session=MilkIntake.Session.MORNING,
            accepted_litres=Decimal("20.00"),
            recorded_by=self.manager,
        )

    def _generate(self, client=None):
        today = timezone.localdate()
        return (client or self.client_for(self.manager)).post(
            "/api/v1/statements/",
            {"year": today.year, "month": today.month},
            format="json",
        )

    def test_generate_creates_statement_with_totals(self):
        response = self._generate()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["generated"], 1)
        self.assertEqual(response.data["totals"]["litres"], "20.00")
        ## 20L @ KES 50 = 1000, no credit → net 1000.
        self.assertEqual(response.data["totals"]["gross"], "1000.00")
        self.assertEqual(response.data["totals"]["net"], "1000.00")
        self.assertEqual(len(response.data["statements"]), 1)

    def test_get_returns_masthead_and_matches_post(self):
        self._generate()
        today = timezone.localdate()
        response = self.client_for(self.manager).get(
            f"/api/v1/statements/?year={today.year}&month={today.month}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["cooler"]["name"], "Refactor Coolers")
        self.assertEqual(response.data["cooler"]["till_or_paybill"], "121122")
        self.assertEqual(response.data["totals"]["litres"], "20.00")
        self.assertIn("prior_month_open", response.data)

    def test_invalid_period_is_400(self):
        response = self.client_for(self.manager).get(
            "/api/v1/statements/?year=abc&month=1"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_mark_paid_records_receipt(self):
        self._generate()
        statement = MonthlyStatement.objects.get(
            farmer=self.farmer, year=timezone.localdate().year,
            month=timezone.localdate().month,
        )
        response = self.client_for(self.manager).post(
            f"/api/v1/statements/{statement.pk}/mark-paid/",
            {"receipt": "SFH123456789"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        statement.refresh_from_db()
        self.assertEqual(statement.payout_status, MonthlyStatement.PayoutStatus.PAID)
        self.assertEqual(statement.coop_mpesa_payout_receipt, "SFH123456789")

    def test_mark_paid_rejects_duplicate_receipt(self):
        self._generate()
        statement = MonthlyStatement.objects.get(farmer=self.farmer)
        MonthlyStatement.objects.create(
            cooler=self.cooler,
            farmer=self.farmer,
            year=timezone.localdate().year - 1,
            month=12,
            applied_rate_kes=50,
            coop_mpesa_payout_receipt="SFH000000001",
        )
        response = self.client_for(self.manager).post(
            f"/api/v1/statements/{statement.pk}/mark-paid/",
            {"receipt": "SFH000000001"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_detail_carries_cooler_masthead(self):
        self._generate()
        statement = MonthlyStatement.objects.get(farmer=self.farmer)
        response = self.client_for(self.manager).get(
            f"/api/v1/statements/{statement.pk}/detail/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["cooler"]["name"], "Refactor Coolers")
        self.assertEqual(response.data["member_number"], "RF-0001")
        self.assertEqual(len(response.data["intakes"]), 1)

    def test_pdf_downloads(self):
        self._generate()
        statement = MonthlyStatement.objects.get(farmer=self.farmer)
        response = self.client_for(self.manager).get(
            f"/api/v1/statements/{statement.pk}/pdf/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
