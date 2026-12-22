"""Manager home: roll-up stats plus today's intake sheet."""

from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from ... import services
from ...models import MilkIntake
from ..permissions import MANAGER_CLERK, HasRole
from ..serializers import MilkIntakeSerializer
from .base import _require_cooler


class Dashboard(APIView):
    """GET /api/v1/dashboard/ - manager home stats + today's sheet."""

    ## Staff-only: the payload is a full-cooler roll-up plus every farmer's
    ## recent deliveries. ``IsCoolerMember`` would have handed it to FARMER
    ## seats, which the SPA routes to the portal instead.
    permission_classes = [HasRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        today = timezone.localdate()
        stats = services.cooler_dashboard_stats(cooler)
        rejected_today = (
            MilkIntake.objects.filter(cooler=cooler, collection_date=today).aggregate(
                total=Sum("rejected_litres")
            )["total"]
            or Decimal("0.00")
        )
        ## `recorded_by` is a StringRelatedField on the serializer: without the
        ## join this costs one extra query for each of the 12 rows.
        recent = (
            MilkIntake.objects.filter(cooler=cooler)
            .select_related("farmer", "recorded_by")[:12]
        )
        return Response(
            {
                "today": today.isoformat(),
                "stats": {
                    "litres_today": stats["litres_today"],
                    "rejected_today": rejected_today,
                    "gross_month": stats["gross_month"],
                    "litres_month": stats["litres_month"],
                    "shop_balance": stats["credit_outstanding"],
                    "farmers": stats["farmers"],
                    "rate": stats["rate"],
                    "credit_month": stats["credit_month"],
                },
                "recent_intakes": MilkIntakeSerializer(recent, many=True).data,
            }
        )
