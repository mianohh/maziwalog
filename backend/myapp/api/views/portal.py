"""Farmer self-service portal: own milk, credit and payout position."""

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ... import services
from ...models import MilkIntake, MonthlyStatement, StoreCreditTransaction
from ..permissions import IsCoolerMember
from ..serializers import (
    FarmerSummarySerializer,
    MilkIntakeSerializer,
    StatementListSerializer,
    StoreCreditSerializer,
)
from .base import _require_cooler


class FarmerPortal(APIView):
    """GET /api/v1/farmer/portal/ - self-service milk / credit / statements."""

    permission_classes = [IsCoolerMember]

    def get(self, request):
        cooler = _require_cooler(request)
        farmer = getattr(request.user, "farmer_profile", None)
        if farmer is None or farmer.cooler_id != cooler.id:
            if request.user.is_staff or request.user.is_superuser:
                return Response(
                    {
                        "farmer": {
                            "member_number": "",
                            "phone_number": "",
                            "cooler_name": cooler.name if cooler else "",
                        },
                        "summary": {},
                        "intakes": [],
                        "statements": [],
                        "credits": [],
                    }
                )
            return Response(
                {"detail": "Your account is not linked to a farmer profile."},
                status=status.HTTP_403_FORBIDDEN,
            )
        today = timezone.localdate()
        summary = services.farmer_summary(farmer, today.year, today.month)
        ## Each serializer walks `farmer`/`recorded_by` as related strings, so
        ## without these joins the portal costs ~40 queries per page load.
        intakes = MilkIntake.objects.filter(farmer=farmer).select_related(
            "farmer", "recorded_by"
        )[:15]
        credits = StoreCreditTransaction.objects.filter(farmer=farmer).select_related(
            "farmer", "recorded_by"
        )[:15]
        statements = MonthlyStatement.objects.filter(farmer=farmer).select_related(
            "farmer"
        )[:12]
        return Response(
            {
                "farmer": {
                    "member_number": farmer.member_number,
                    "phone_number": farmer.phone_number,
                    "full_name": farmer.full_name,
                    "cooler_name": cooler.name if cooler else "",
                },
                "summary": FarmerSummarySerializer(summary).data,
                "intakes": MilkIntakeSerializer(intakes, many=True).data,
                "statements": StatementListSerializer(statements, many=True).data,
                "credits": StoreCreditSerializer(credits, many=True).data,
            }
        )
