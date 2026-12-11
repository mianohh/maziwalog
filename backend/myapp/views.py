"""Service views: health, the built SPA, and the M-Pesa webhook.

One origin serves everything in production: the React build (``frontend/dist``),
the REST API (``/api/v1/``), Django admin, Google OAuth (allauth), and the
Daraja callback. See ``spa`` below and the catch-all in ``maziwalog/urls.py``.
"""

import json
import logging
import mimetypes
import time
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from .models import MpesaTransaction

logger = logging.getLogger(__name__)

## The Vite build served by this service (render.yaml builds it into place).
SPA_DIST = Path(settings.BASE_DIR).parent / "frontend" / "dist"

## A callback can beat our own UPDATE of the CheckoutRequestID by a few
## hundred milliseconds; re-read briefly rather than ACKing a payment we
## never recorded.
CALLBACK_LOOKUP_ATTEMPTS = 3
CALLBACK_LOOKUP_DELAY_SECONDS = 0.5


@require_http_methods(["GET", "HEAD"])
def health(request):
    """Liveness probe: no database, no session, no template."""
    return JsonResponse({"status": "ok"})


def _serve_file(path: Path, *, immutable: bool = False) -> FileResponse:
    response = FileResponse(
        path.open("rb"),
        content_type=mimetypes.guess_type(str(path))[0] or "application/octet-stream",
    )
    ## Vite fingerprints everything under /assets/, so those may be cached
    ## forever; index.html must always revalidate or a deploy never shows.
    response["Cache-Control"] = (
        "public, max-age=31536000, immutable" if immutable else "no-cache"
    )
    return response


@require_http_methods(["GET", "HEAD"])
def spa(request, path: str = ""):
    """
    Serve the built React SPA.

    Real files (``/assets/*.js``, ``/logo-mark.png``, …) are served from disk;
    every other extension-less route falls through to ``index.html`` so a
    browser refresh on ``/app/…`` never 404s. A *missing* file with an
    extension 404s instead of returning HTML.
    """
    dist = SPA_DIST
    index = dist / "index.html"
    if not index.is_file():
        return JsonResponse(
            {"detail": "Frontend build missing: run `npm --prefix frontend run build`."},
            status=503,
        )

    if path:
        candidate = (dist / path).resolve()
        ## ``resolve()`` neutralises ``..``; stay inside the build dir.
        if candidate.is_relative_to(dist.resolve()) and candidate.is_file():
            return _serve_file(candidate, immutable="/assets/" in f"/{path}")
        if Path(path).suffix:
            raise Http404

    return _serve_file(index)


@require_http_methods(["GET", "HEAD"])
def home(request):
    """
    The site root: same-origin build, or a separate dev server.

    When ``FRONTEND_ORIGIN`` names a *different* host (the local Vite server
    at localhost:5173), redirect there — that keeps local development on the
    hot-reloading dev server. On maziwalog.tech the host matches, so the
    request falls through to the built SPA instead of looping a redirect.
    """
    frontend = (settings.FRONTEND_ORIGIN or "").rstrip("/")
    frontend_host = urlparse(frontend).netloc.lower() if frontend else ""
    if frontend_host and frontend_host != request.get_host().lower():
        return redirect(frontend)
    return spa(request)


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
