"""Farmer directory: search, paginated listing, creation."""

from django.db.models import Q
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from ... import services
from ...models import Farmer
from ..permissions import MANAGER_CLERK, HasRole
from ..serializers import FarmerCreateSerializer, FarmerSerializer
from .base import _require_cooler


class FarmerListCreate(APIView):
    """
    GET /api/v1/farmers/
      - no ``page``: plain array (dropdown pickers)
      - ``page``/``search``: {total, active_total, count, page, next, previous, results}
    POST /api/v1/farmers/
    """

    ## Deliberately NOT ``IsWriteRole``: its SAFE_METHODS bypass would let a
    ## FARMER pull the whole register - every member's phone number and
    ## national ID - which is exactly what the SPA hides from them. The
    ## Members screen and the staff-only pickers are the only consumers.
    permission_classes = [HasRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        ## FarmerSerializer renders `cooler.name`, so join it up front or every
        ## row in the directory costs its own query.
        qs = (
            Farmer.objects.filter(cooler=cooler)
            .select_related("cooler")
            .order_by("full_name")
        )
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(full_name__icontains=search)
                | Q(member_number__icontains=search)
                | Q(phone_number__icontains=search)
            )

        if "page" not in request.query_params:
            return Response(FarmerSerializer(qs, many=True).data)

        paginator = PageNumberPagination()
        paginator.page_size = 25
        page = paginator.paginate_queryset(qs, request)
        return Response(
            {
                "total": Farmer.objects.filter(cooler=cooler).count(),
                "active_total": Farmer.objects.filter(cooler=cooler, is_active=True).count(),
                "count": qs.count(),
                "page": paginator.page.number if paginator.page else 1,
                "next": paginator.get_next_link(),
                "previous": paginator.get_previous_link(),
                "results": FarmerSerializer(page, many=True).data,
            }
        )

    def post(self, request):
        cooler = _require_cooler(request)
        serializer = FarmerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        member_number = (data.get("member_number") or "").strip()
        if not member_number:
            ## Allocation lives in services so the API and allauth signup agree.
            member_number = services.next_member_number(cooler)
        if Farmer.objects.filter(cooler=cooler, member_number=member_number).exists():
            return Response(
                {"member_number": ["This member number is already registered in this cooler."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        farmer = Farmer.objects.create(
            cooler=cooler,
            member_number=member_number,
            full_name=data["full_name"],
            phone_number=data["phone_number"],
            national_id=data.get("national_id") or "",
            is_active=data.get("is_active", True),
        )
        return Response(FarmerSerializer(farmer).data, status=status.HTTP_201_CREATED)
