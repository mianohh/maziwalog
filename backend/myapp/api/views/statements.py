"""Monthly statements: month ledger, generation, payout marking, PDF."""

import calendar
from decimal import Decimal

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ... import services
from ...models import MonthlyStatement
from ...pdf import render_statement_pdf
from ..permissions import MANAGER_LEVEL, HasRole
from ..serializers import (
    CoolerSerializer,
    StatementDetailSerializer,
    StatementListSerializer,
)
from .base import _require_cooler

## A sane window for statement queries: month must be 1-12 and the year must
## fall inside this range. Without it `month=13`/`month=0` sails past the
## int() cast and blows up later in ``month_bounds``/``__month=13`` as an
## uncaught ValidationError - a 500 instead of a 400.
YEAR_MIN, YEAR_MAX = 2000, 2100


def _parse_year_month(raw_year, raw_month, today):
    """Query/body year+month as ints, or None when they are not in range."""
    try:
        year = int(raw_year if raw_year is not None else today.year)
        month = int(raw_month if raw_month is not None else today.month)
    except (TypeError, ValueError):
        return None
    if not (YEAR_MIN <= year <= YEAR_MAX and 1 <= month <= 12):
        return None
    return year, month


def _statement_rows(cooler, year: int, month: int) -> list:
    qs = (
        MonthlyStatement.objects.filter(cooler=cooler, year=year, month=month)
        .select_related("farmer")
        .order_by("farmer__full_name")
    )
    return StatementListSerializer(qs, many=True).data


def _totals(rows) -> dict:
    return {
        "litres": str(sum(Decimal(str(r["total_accepted_litres"])) for r in rows)),
        "gross": str(sum(Decimal(str(r["gross_earnings_kes"])) for r in rows)),
        "credit": str(sum(Decimal(str(r["store_credit_deducted_kes"])) for r in rows)),
        "net": str(sum(Decimal(str(r["net_payout_kes"])) for r in rows)),
    }


def _prior_month_open(cooler, year: int, month: int, today) -> bool:
    """True when the month before this one still has unpaid statements."""
    if month == 1:
        prior_year, prior_month = year - 1, 12
    else:
        prior_year, prior_month = year, month - 1
    return (
        MonthlyStatement.objects.filter(
            cooler=cooler,
            year=prior_year,
            month=prior_month,
            payout_status=MonthlyStatement.PayoutStatus.PENDING,
        ).exists()
        and (prior_year, prior_month) < (today.year, today.month)
    )


def _month_payload(cooler, year: int, month: int, *, generated: int | None = None) -> dict:
    """Rows + totals + warnings for one cooler/month (shared by GET and POST)."""
    rows = _statement_rows(cooler, year, month)
    payload = {
        ## The preview prints this as the statement masthead.
        "cooler": CoolerSerializer(cooler).data,
        "totals": _totals(rows),
        "prior_month_open": _prior_month_open(cooler, year, month, timezone.localdate()),
        "statements": rows,
        "year": year,
        "month": month,
        "month_name": calendar.month_name[month],
    }
    if generated is not None:
        payload["generated"] = generated
    return payload


class StatementListCreate(APIView):
    """GET month ledger + totals; POST generates statements for the month."""

    ## Payout data: manager-level only, matching the SPA's route guard.
    permission_classes = [HasRole]
    allowed_roles = MANAGER_LEVEL

    def get(self, request):
        cooler = _require_cooler(request)
        parsed = _parse_year_month(
            request.query_params.get("year"),
            request.query_params.get("month"),
            timezone.localdate(),
        )
        if parsed is None:
            return Response(
                {"detail": "Choose a valid year and month."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        year, month = parsed
        return Response(_month_payload(cooler, year, month))

    def post(self, request):
        cooler = _require_cooler(request)
        parsed = _parse_year_month(
            request.data.get("year"), request.data.get("month"), timezone.localdate()
        )
        if parsed is None:
            return Response(
                {"detail": "Choose a valid year and month."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        year, month = parsed
        count = services.generate_cooler_statements(cooler, year, month)
        return Response(_month_payload(cooler, year, month, generated=count))


class StatementDetail(APIView):
    """GET /api/v1/statements/<id>/detail/ - print preview payload."""

    permission_classes = [HasRole]
    allowed_roles = MANAGER_LEVEL

    def get(self, request, pk):
        cooler = _require_cooler(request)
        statement = get_object_or_404(
            MonthlyStatement.objects.select_related("farmer", "cooler"),
            pk=pk,
            cooler=cooler,
        )
        return Response(StatementDetailSerializer(statement).data)


class StatementMarkPaid(APIView):
    """POST /api/v1/statements/<id>/mark-paid/ {receipt}."""

    permission_classes = [HasRole]
    allowed_roles = MANAGER_LEVEL

    def post(self, request, pk):
        cooler = _require_cooler(request)
        statement = get_object_or_404(MonthlyStatement, pk=pk, cooler=cooler)
        receipt = (request.data.get("receipt") or "").strip()
        if not receipt:
            return Response(
                {"receipt": ["Enter the M-Pesa receipt code from the co-op till."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if (
            MonthlyStatement.objects.filter(coop_mpesa_payout_receipt=receipt)
            .exclude(pk=statement.pk)
            .exists()
        ):
            return Response(
                {"receipt": ["That M-Pesa receipt code is already recorded."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        statement.coop_mpesa_payout_receipt = receipt
        statement.payout_status = MonthlyStatement.PayoutStatus.PAID
        statement.save(
            update_fields=["coop_mpesa_payout_receipt", "payout_status", "generated_at"]
        )
        return Response(StatementListSerializer(statement).data)


class StatementPdf(APIView):
    """GET /api/v1/statements/<id>/pdf/ - downloadable PDF."""

    permission_classes = [HasRole]
    allowed_roles = MANAGER_LEVEL

    def get(self, request, pk):
        cooler = _require_cooler(request)
        statement = get_object_or_404(
            MonthlyStatement.objects.select_related("farmer", "cooler"),
            pk=pk,
            cooler=cooler,
        )
        payload = render_statement_pdf(statement)
        filename = (
            f"statement-{statement.farmer.member_number}-"
            f"{statement.year}-{statement.month:02d}.pdf"
        )
        response = HttpResponse(payload, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
