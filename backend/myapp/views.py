"""Service views: health, SPA redirect, and M-Pesa webhook.

The product UI is the React SPA. This Django app exposes the REST API
(`/api/v1/`), admin, Google OAuth (allauth), and operational endpoints only.
"""

import json

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from .daraja import DarajaClient, DarajaError
from .models import MPESA_ACCOUNT_REFERENCE, MpesaTransaction


def _require_cooler(request):
    """Return the active tenant or raise 404."""
    from django.http import Http404

    if getattr(request, "cooler", None) is None:
        raise Http404("No cooler workspace is active for this account.")
    return request.cooler


@require_http_methods(["GET", "HEAD"])
def health(request):
    """Liveness probe: no database, no session, no template."""
    return JsonResponse({"status": "ok"})


@require_http_methods(["GET", "HEAD"])
def home(request):
    """Point browsers at the React SPA."""
    frontend = getattr(settings, "FRONTEND_ORIGIN", "") or "http://localhost:5173"
    return redirect(frontend)


def _initiate_stk(*, cooler, farmer, phone, amount, purpose, user):
    """Call Daraja then persist the transaction (CheckoutRequestID is unique)."""
    account_ref = MPESA_ACCOUNT_REFERENCE
    client = DarajaClient()
    response = client.initiate_stk_push(
        phone=phone,
        amount=int(amount),
        account_ref=account_ref,
        desc="Store debt" if purpose == MpesaTransaction.Purpose.STORE_DEBT else "Subscription",
    )
    checkout_id = response.get("CheckoutRequestID")
    merchant_id = response.get("MerchantRequestID")
    if not checkout_id:
        raise DarajaError(f"Unexpected Daraja response: {response}")
    txn, _ = MpesaTransaction.objects.update_or_create(
        checkout_request_id=checkout_id,
        defaults={
            "cooler": cooler,
            "farmer": farmer,
            "purpose": purpose,
            "amount_kes": amount,
            "phone_number": phone,
            "account_reference": account_ref,
            "merchant_request_id": merchant_id or "",
            "status": MpesaTransaction.Status.PENDING,
        },
    )
    return txn


@csrf_exempt
@require_POST
def daraja_callback(request):
    """Idempotent webhook. Always ACK so Safaricom stops retrying."""
    try:
        payload = json.loads(request.body.decode("utf-8"))
        stk_callback = payload["Body"]["stkCallback"]
        checkout_id = stk_callback["CheckoutRequestID"]
        result_code = int(stk_callback["ResultCode"])
        result_desc = stk_callback.get("ResultDesc", "")
    except (KeyError, ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({"ResultCode": 1, "ResultDesc": "Invalid payload"}, status=400)

    with transaction.atomic():
        txn = (
            MpesaTransaction.objects.select_for_update()
            .filter(checkout_request_id=checkout_id)
            .first()
        )
        if not txn:
            return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})

        if txn.status == MpesaTransaction.Status.SUCCESS:
            return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})

        txn.result_code = result_code
        txn.result_desc = result_desc
        txn.raw_callback_payload = payload

        if result_code == 0:
            items = stk_callback.get("CallbackMetadata", {}).get("Item", [])
            meta = {item["Name"]: item.get("Value") for item in items}
            receipt = meta.get("MpesaReceiptNumber")
            if receipt and MpesaTransaction.objects.filter(
                mpesa_receipt_number=receipt
            ).exists():
                return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
            txn.mpesa_receipt_number = receipt
            txn.status = MpesaTransaction.Status.SUCCESS
        else:
            txn.status = MpesaTransaction.Status.FAILED
        txn.save()

    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
