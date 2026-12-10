"""Service views: health, SPA redirect, and M-Pesa webhook.

The product UI is the React SPA. This Django app exposes the REST API
(`/api/v1/`), admin, Google OAuth (allauth), and operational endpoints only.
"""

import json
import logging
import time

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from .models import MpesaTransaction

logger = logging.getLogger(__name__)

## A callback can beat our own UPDATE of the CheckoutRequestID by a few
## hundred milliseconds; re-read briefly rather than ACKing a payment we
## never recorded.
CALLBACK_LOOKUP_ATTEMPTS = 3
CALLBACK_LOOKUP_DELAY_SECONDS = 0.5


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
        txn = None
        for attempt in range(CALLBACK_LOOKUP_ATTEMPTS):
            txn = (
                MpesaTransaction.objects.select_for_update()
                .filter(checkout_request_id=checkout_id)
                .first()
            )
            if txn is not None:
                break
            if attempt < CALLBACK_LOOKUP_ATTEMPTS - 1:
                time.sleep(CALLBACK_LOOKUP_DELAY_SECONDS)

        if txn is None:
            logger.warning(
                "Daraja callback for unknown CheckoutRequestID %s", checkout_id
            )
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
            ).exclude(pk=txn.pk).exists():
                ## Another row already owns this receipt. Record the conflict
                ## and fail this row: returning early here used to leave the
                ## transaction PENDING forever.
                logger.warning(
                    "Duplicate M-Pesa receipt %s reported for %s", receipt, checkout_id
                )
                txn.status = MpesaTransaction.Status.FAILED
                txn.result_desc = (
                    f"Receipt {receipt} was already recorded on another transaction"
                )
                txn.save()
                return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
            txn.mpesa_receipt_number = receipt
            txn.status = MpesaTransaction.Status.SUCCESS
        else:
            txn.status = MpesaTransaction.Status.FAILED
        txn.save()

    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
