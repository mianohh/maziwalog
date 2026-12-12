"""M-Pesa: history, STK push initiation, and status polling."""

from django.core.cache import cache
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ... import services
from ...daraja import DarajaClient, DarajaError
from ...models import Farmer, Membership, MpesaTransaction
from ..permissions import ALL_MEMBER_ROLES, MANAGER_CLERK, HasRole, IsCoolerMember
from ..serializers import (
    PaymentListSerializer,
    PaymentStatusSerializer,
    STKPushSerializer,
)
from .base import _require_cooler


class PaymentList(APIView):
    """GET /api/v1/payments/ — M-Pesa history for the active cooler."""

    ## Co-op-wide payment history mirrors the Payments screen's staff-only
    ## route; a farmer's own payment status stays reachable via
    ## PaymentStatus (used by the portal's STK polling).
    permission_classes = [HasRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        qs = MpesaTransaction.objects.filter(cooler=cooler).select_related("farmer")[:100]
        return Response(PaymentListSerializer(qs, many=True).data)


class StkPush(APIView):
    """
    POST /api/v1/payments/stk-push/ - initiate Daraja STK Push.

    Open to every workspace member: the Payments screen (staff) prompts on
    a farmer's behalf, and the farmer portal prompts for one's own store
    debt — both call this endpoint.
    """

    permission_classes = [HasRole]
    allowed_roles = ALL_MEMBER_ROLES

    def post(self, request):
        cooler = _require_cooler(request)
        serializer = STKPushSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        farmer = None
        member_number = data.get("member_number") or ""
        if member_number:
            farmer = get_object_or_404(
                Farmer, cooler=cooler, member_number=member_number, is_active=True
            )
        elif request.role == Membership.Role.FARMER:
            farmer = getattr(request.user, "farmer_profile", None)

        if request.role == Membership.Role.FARMER and farmer is None:
            return Response(
                {"detail": "Your account is not linked to a farmer profile."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            txn = services.initiate_stk_push(
                cooler=cooler,
                farmer=farmer,
                phone=data["phone"],
                amount=data["amount"],
                purpose=MpesaTransaction.Purpose.STORE_DEBT,
                user=request.user,
            )
        except DarajaError as exc:
            return Response(
                {"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY
            )
        return Response(
            {
                "checkout_request_id": txn.checkout_request_id,
                "merchant_request_id": txn.merchant_request_id,
                "status": txn.status,
                "amount_kes": str(txn.amount_kes),
                "account_reference": txn.account_reference,
            },
            status=status.HTTP_201_CREATED,
        )


class PaymentStatus(APIView):
    """GET /api/v1/payments/status/<checkout_id>/ - poll until the callback lands."""

    permission_classes = [IsCoolerMember]

    def get(self, request, checkout_id):
        cooler = _require_cooler(request)
        txn = get_object_or_404(
            MpesaTransaction, checkout_request_id=checkout_id, cooler=cooler
        )

        if txn.status == MpesaTransaction.Status.PENDING:
            ## 15s cooldown: each poll costs a synchronous Daraja round trip,
            ## which is rate-limited and would otherwise pin a worker.
            cooldown_key = f"stk-poll:{txn.checkout_request_id}"
            if not cache.get(cooldown_key):
                try:
                    result = DarajaClient().query_stk_status(txn.checkout_request_id)
                    cache.set(cooldown_key, True, 15)
                except DarajaError:
                    result = None
                    cache.set(cooldown_key, True, 5)
            else:
                result = None
            if result and result.get("ResultCode") is not None:
                ## Same convergence rules as the webhook (idempotent, dup-safe).
                services.apply_daraja_result(
                    txn,
                    result_code=int(result["ResultCode"]),
                    result_desc=result.get("ResultDesc", ""),
                )

        return Response(PaymentStatusSerializer(txn).data)
