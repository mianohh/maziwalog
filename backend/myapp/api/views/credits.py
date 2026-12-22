"""Agrovet / dairy-meal credit ledger."""

from decimal import Decimal

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...models import Farmer, StoreCreditTransaction
from ..permissions import MANAGER_CLERK, HasRole
from ..serializers import StoreCreditCreateSerializer, StoreCreditSerializer
from .base import _require_cooler


class StoreCreditListCreate(APIView):
    """GET/POST /api/v1/store-credit/ - agrovet credit ledger."""

    ## Not ``IsWriteRole``: the SAFE_METHODS bypass would expose every
    ## farmer's agrovet debt to every farmer. Staff-only, like the screen.
    permission_classes = [HasRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        ## `recorded_by` renders as a related string in the serializer, so it
        ## must be joined here or the list costs one extra query per row.
        qs = (
            StoreCreditTransaction.objects.filter(cooler=cooler)
            .select_related("farmer", "recorded_by")
            .order_by("-transaction_date", "-id")[:200]
        )
        txns = StoreCreditSerializer(qs, many=True).data
        total = sum((Decimal(str(row["total_amount_kes"])) for row in txns), Decimal("0.00"))
        return Response({"total_kes": str(total), "transactions": txns})

    def post(self, request):
        cooler = _require_cooler(request)
        serializer = StoreCreditCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        farmer = get_object_or_404(
            Farmer, cooler=cooler, member_number=data["member_number"], is_active=True
        )
        txn = StoreCreditTransaction(
            cooler=cooler,
            farmer=farmer,
            item_name=data["item_name"],
            quantity=data["quantity"],
            unit_price_kes=data["unit_price_kes"],
            recorded_by=request.user,
            transaction_date=data.get("transaction_date") or timezone.localdate(),
        )
        txn.save()
        return Response(StoreCreditSerializer(txn).data, status=status.HTTP_201_CREATED)
