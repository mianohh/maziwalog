"""Milk price schedule for the active cooler."""

from datetime import date
from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...models import DailyMilkRate
from ..permissions import MANAGER_LEVEL, IsWriteRole
from ..serializers import DailyMilkRateSerializer
from .base import _require_cooler


class CoolerRates(APIView):
    """GET/POST /api/v1/cooler/rates/ - milk price schedule."""

    ## Reads stay open to the workspace (IsWriteRole's SAFE_METHODS path);
    ## changing the rate is a manager action, matching the Settings screen.
    permission_classes = [IsWriteRole]
    allowed_roles = MANAGER_LEVEL

    def get(self, request):
        cooler = _require_cooler(request)
        rates = DailyMilkRate.objects.filter(cooler=cooler).order_by("-effective_date")[:24]
        return Response(
            {
                "cooler": {
                    "id": cooler.id,
                    "name": cooler.name,
                    "county": cooler.county,
                    "till_or_paybill": cooler.till_or_paybill,
                    "account_prefix": cooler.account_prefix,
                },
                "current_rate": str(DailyMilkRate.rate_for(cooler)),
                "rates": DailyMilkRateSerializer(rates, many=True).data,
            }
        )

    def post(self, request):
        cooler = _require_cooler(request)
        effective_date = request.data.get("effective_date")
        rate = request.data.get("rate_per_litre_kes")
        if rate is None:
            return Response(
                {"rate_per_litre_kes": ["This field is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            rate_value = Decimal(str(rate))
        except (ValueError, TypeError, ArithmeticError):
            return Response(
                {"rate_per_litre_kes": ["Provide a rate as a decimal number."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        ## A negative or zero rate would price every subsequent statement at a
        ## loss (or nothing at all), so refuse it here rather than at payout.
        if not rate_value.is_finite() or rate_value <= 0:
            return Response(
                {"rate_per_litre_kes": ["The rate must be greater than zero."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            effective = (
                date.fromisoformat(effective_date) if effective_date else timezone.localdate()
            )
        except (ValueError, TypeError):
            return Response(
                {"effective_date": ["Use the YYYY-MM-DD format."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj, _ = DailyMilkRate.objects.update_or_create(
            cooler=cooler,
            effective_date=effective,
            defaults={"rate_per_litre_kes": rate_value},
        )
        return Response(
            DailyMilkRateSerializer(obj).data, status=status.HTTP_201_CREATED
        )
