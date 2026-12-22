"""Statements: generation, totals, payout marking, detail and PDF."""

from datetime import date, datetime
from decimal import Decimal

from django.utils import timezone
from rest_framework import status

from .. import services
from ..models import (
    MilkIntake,
    MonthlyStatement,
    MpesaTransaction,
    StoreCreditTransaction,
)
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


def _shift_month(year: int, month: int, delta: int = 1):
    month += delta
    while month > 12:
        month -= 12
        year += 1
    while month < 1:
        month += 12
        year -= 1
    return year, month


class DebtCarryoverTests(ApiTestCase):
    """
    Store debt has to survive the month boundary.

    Each statement used to look only at the credit and repayments of its own
    month, so the shop book reset to zero on the 1st: a credit row entered
    after its month's statement had been generated was never recovered, and
    a farmer who repaid in cash after the deduction was charged twice.
    """

    def setUp(self):
        today = timezone.localdate()
        self.this_year, self.this_month = today.year, today.month
        self.prev_year, self.prev_month = _shift_month(today.year, today.month, -1)
        self.next_year, self.next_month = _shift_month(today.year, today.month, 1)

    def _generate(self, year, month):
        response = self.client_for(self.manager).post(
            "/api/v1/statements/", {"year": year, "month": month}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response

    def _statement(self, year, month):
        return MonthlyStatement.objects.get(
            farmer=self.farmer, year=year, month=month
        )

    def _credit(self, amount, on):
        return StoreCreditTransaction.objects.create(
            cooler=self.cooler,
            farmer=self.farmer,
            item_name="Dairy meal",
            quantity=Decimal("1"),
            unit_price_kes=Decimal(str(amount)),
            recorded_by=self.manager,
            transaction_date=on,
        )

    def _repay(self, amount, on):
        txn = MpesaTransaction.objects.create(
            cooler=self.cooler,
            farmer=self.farmer,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            amount_kes=Decimal(str(amount)),
            phone_number="254712345678",
            account_reference="RF",
            checkout_request_id=f"ws-carry-{on.strftime('%Y%m%d')}-{amount}",
            status=MpesaTransaction.Status.SUCCESS,
        )
        ## created_at is auto_now_add, so move it into the month it settles.
        MpesaTransaction.objects.filter(pk=txn.pk).update(created_at=on)
        return txn

    def _milk(self, litres, on):
        return MilkIntake.objects.create(
            cooler=self.cooler,
            farmer=self.farmer,
            collection_date=on,
            session=MilkIntake.Session.MORNING,
            accepted_litres=Decimal(str(litres)),
            recorded_by=self.manager,
        )

    def test_debt_carries_into_the_next_statement(self):
        prev_day = date(self.prev_year, self.prev_month, 10)
        self._credit(1500, prev_day)
        self._generate(self.prev_year, self.prev_month)

        ## No milk last month, so nothing could be withheld: the debt stands
        ## and is flagged rather than quietly dropped.
        previous = self._statement(self.prev_year, self.prev_month)
        self.assertEqual(previous.store_credit_deducted_kes, Decimal("0.00"))
        self.assertEqual(
            previous.payout_status, MonthlyStatement.PayoutStatus.DEBT_CARRYOVER
        )

        ## This month's milk is worth 1000 (20L @ KES 50), which can cover
        ## only part of the 1500 owed.
        self._milk(20, timezone.localdate())
        self._generate(self.this_year, self.this_month)
        statement = self._statement(self.this_year, self.this_month)

        self.assertEqual(statement.carried_forward_kes, Decimal("1500.00"))
        self.assertEqual(statement.store_credit_deducted_kes, Decimal("1000.00"))
        ## The payout is never negative: the co-op withholds what the milk is
        ## worth and the rest waits for next month.
        self.assertEqual(statement.net_payout_kes, Decimal("0.00"))
        self.assertEqual(
            statement.payout_status, MonthlyStatement.PayoutStatus.DEBT_CARRYOVER
        )

        ## The 500 the payout could not cover is what the next month opens
        ## with, not a fresh zero.
        self._generate(self.next_year, self.next_month)
        following = self._statement(self.next_year, self.next_month)
        self.assertEqual(following.carried_forward_kes, Decimal("500.00"))

    def test_repayment_in_an_earlier_month_clears_the_debt(self):
        self._credit(1000, date(self.prev_year, self.prev_month, 10))
        self._repay(
            1000, timezone.make_aware(datetime(self.prev_year, self.prev_month, 20))
        )
        self._generate(self.this_year, self.this_month)

        statement = self._statement(self.this_year, self.this_month)
        self.assertEqual(statement.carried_forward_kes, Decimal("0.00"))
        self.assertEqual(statement.store_credit_deducted_kes, Decimal("0.00"))
        self.assertEqual(
            statement.payout_status, MonthlyStatement.PayoutStatus.PENDING
        )

    def test_credit_backdated_after_its_own_statement_reappears(self):
        ## The statement for last month is generated first, then a credit
        ## row dated last month is entered. The old month-scoped arithmetic
        ## lost that credit forever; it must surface in the next statement.
        self._generate(self.prev_year, self.prev_month)
        self.assertEqual(
            self._statement(self.prev_year, self.prev_month).store_credit_deducted_kes,
            Decimal("0.00"),
        )
        self._credit(1000, date(self.prev_year, self.prev_month, 10))

        self._generate(self.this_year, self.this_month)
        statement = self._statement(self.this_year, self.this_month)
        self.assertEqual(statement.carried_forward_kes, Decimal("1000.00"))

    def test_overpayment_offsets_future_credit(self):
        ## Paid back more than was owed: the surplus is carried as a credit
        ## balance instead of being discarded at the month boundary.
        self._credit(500, date(self.prev_year, self.prev_month, 10))
        self._repay(
            800, timezone.make_aware(datetime(self.prev_year, self.prev_month, 20))
        )
        self._credit(500, timezone.localdate())
        self._milk(20, timezone.localdate())

        self._generate(self.this_year, self.this_month)
        statement = self._statement(self.this_year, self.this_month)
        self.assertEqual(statement.carried_forward_kes, Decimal("-300.00"))
        self.assertEqual(statement.store_credit_deducted_kes, Decimal("200.00"))

    def test_portal_balance_is_zero_once_the_payout_withheld_it(self):
        ## 500 owed against 1000 of milk: the co-op keeps 500 out of the
        ## payout, so the portal must not prompt the farmer to repay it too.
        self._credit(500, timezone.localdate())
        self._milk(20, timezone.localdate())
        self._generate(self.this_year, self.this_month)

        summary = services.farmer_summary(self.farmer, self.this_year, self.this_month)
        self.assertEqual(summary["unpaid_credit_kes"], Decimal("0.00"))
        self.assertEqual(summary["carried_forward_kes"], Decimal("0.00"))

    def test_portal_balance_keeps_what_the_payout_could_not_cover(self):
        ## 1500 owed against 1000 of milk: 1000 is withheld and 500 is still
        ## on the shop book, which is exactly what the farmer is prompted for.
        self._credit(1500, timezone.localdate())
        self._milk(20, timezone.localdate())
        self._generate(self.this_year, self.this_month)

        summary = services.farmer_summary(self.farmer, self.this_year, self.this_month)
        self.assertEqual(summary["unpaid_credit_kes"], Decimal("500.00"))

    def test_closing_balance_on_the_printout_matches_the_ledger(self):
        ## The printed "still on the shop book after this milk" figure is the
        ## remainder, not the amount that was withheld: 1500 carried in,
        ## 1000 of milk this month, so 500 is still owed afterwards.
        self._credit(1500, date(self.prev_year, self.prev_month, 10))
        self._milk(20, timezone.localdate())
        self._generate(self.this_year, self.this_month)

        statement = self._statement(self.this_year, self.this_month)
        response = self.client_for(self.manager).get(
            f"/api/v1/statements/{statement.pk}/detail/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["carried_forward_kes"], "1500.00")
        ## A SerializerMethodField returns the raw Decimal, which the JSON
        ## renderer turns into a number rather than a string.
        self.assertEqual(response.data["shop_balance_after_kes"], Decimal("500.00"))
