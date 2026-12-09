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

from .models import MpesaTransaction


@require_http_methods(["GET", "HEAD"])
def health(request):
    """Liveness probe: no database, no session, no template."""
    return JsonResponse({"status": "ok"})


@require_http_methods(["GET", "HEAD"])
def home(request):
    """Point browsers at the React SPA."""
    frontend = getattr(settings, "FRONTEND_ORIGIN", "") or "http://localhost:5173"
    return redirect(frontend)


@csrf_exempt
@require_POST
def daraja_callback(request):
    """Idempotent webhook. Always ACK so Safaricom stops retrying."""
    secret = getattr(settings, "DARAJA_CALLBACK_SECRET", "")
    if secret and request.GET.get("secret") != secret:
        return JsonResponse(
            {"ResultCode": 1, "ResultDesc": "Unauthorized"}, status=403
        )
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
