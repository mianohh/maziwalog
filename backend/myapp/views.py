"""Service views: health, the built SPA, and the M-Pesa webhook.

One origin serves everything in production: the React build (``backend/spa``),
the REST API (``/api/v1/``), Django admin, Google OAuth (allauth), and the
Daraja callback. See ``spa`` below and the catch-all in ``maziwalog/urls.py``.
"""

import json
import logging
import mimetypes
import secrets
import time
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from . import services
from .models import MpesaTransaction

logger = logging.getLogger(__name__)

## The Vite build served by this service (render.yaml builds it into place).
## Inside backend/ on purpose: Render uploads only the rootDir subtree to the
## runtime instance, so a build outside backend/ would never arrive.
SPA_DIST = Path(settings.BASE_DIR) / "spa"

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
    at localhost:5173), redirect there - that keeps local development on the
    hot-reloading dev server. On maziwalog.tech the host matches, so the
    request falls through to the built SPA instead of looping a redirect.
    """
    frontend = (settings.FRONTEND_ORIGIN or "").rstrip("/")
    frontend_host = urlparse(frontend).netloc.lower() if frontend else ""
    if frontend_host and frontend_host != request.get_host().lower():
        return redirect(frontend)
    return spa(request)


def _callback_secret_ok(request) -> bool:
    """
    Shared-secret check for the Daraja webhook.

    Daraja only lets us place the secret in the callback *query string*
    (``DARAJA_CALLBACK_URL`` carries it; see ``DarajaClient``), so that is
    the primary channel - an ``X-Callback-Secret`` header is accepted too
    for internal callers. Fail closed: with no secret configured the
    endpoint rejects everything rather than accepting forged payments.
    """
    configured = getattr(settings, "DARAJA_CALLBACK_SECRET", "")
    if not configured:
        return False
    provided = request.headers.get("X-Callback-Secret") or request.GET.get("secret") or ""
    ## Bytes so a non-ASCII probe cannot raise inside compare_digest.
    return secrets.compare_digest(
        provided.encode("utf-8"), configured.encode("utf-8")
    )


def _await_recorded_transaction(checkout_id: str):
    """
    Find the row for ``checkout_id``, retrying briefly.

    A callback can beat our own UPDATE of the CheckoutRequestID by a few
    hundred milliseconds; re-read rather than ACKing a payment we never
    recorded. The retry loop deliberately runs *before* any row lock is
    taken - sleeping while holding ``select_for_update`` would block the
    very UPDATE we are waiting for.
    """
    for attempt in range(CALLBACK_LOOKUP_ATTEMPTS):
        txn = MpesaTransaction.objects.filter(checkout_request_id=checkout_id).first()
        if txn is not None:
            return txn
        if attempt < CALLBACK_LOOKUP_ATTEMPTS - 1:
            time.sleep(CALLBACK_LOOKUP_DELAY_SECONDS)
    return None


@csrf_exempt
@require_POST
def daraja_callback(request):
    """
    Idempotent webhook: settle the row when we can, ask for a retry when we
    cannot.

    A 200 is only returned once the result is durably recorded. Answering
    200 for a CheckoutRequestID we have not written yet would retire the
    callback while the row is still PENDING, and a successful payment would
    be lost with nothing left to correct it.
    """
    secret = getattr(settings, "DARAJA_CALLBACK_SECRET", "")
    if not secret:
        ## Fail closed: an unauthenticated POST must never mark a payment paid.
        logger.error(
            "DARAJA_CALLBACK_SECRET is not configured; rejecting the M-Pesa "
            "callback. Set it in the environment (and keep it out of git)."
        )
        return JsonResponse(
            {"ResultCode": 1, "ResultDesc": "Callback secret not configured"},
            status=503,
        )
    if not _callback_secret_ok(request):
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

    txn = _await_recorded_transaction(checkout_id)
    if txn is None:
        ## The row is not written yet: our UPDATE swapping in Daraja's real
        ## CheckoutRequestID may still be in flight, or this is a callback we
        ## never asked for. Stash it so the swap can apply it, and answer 503
        ## so Safaricom retries and finds the row on the next attempt.
        services.remember_orphaned_result(
            checkout_id=checkout_id,
            result_code=result_code,
            result_desc=result_desc,
            payload=payload,
        )
        logger.warning(
            "Daraja callback for unknown CheckoutRequestID %s; stashed and "
            "asking Safaricom to retry",
            checkout_id,
        )
        return JsonResponse(
            {"ResultCode": 1, "ResultDesc": "Not recorded yet, retry"},
            status=503,
            headers={"Retry-After": "5"},
        )

    try:
        with transaction.atomic():
            ## Re-read under the row lock: the poller may have settled it
            ## between the lookup above and here.
            locked = MpesaTransaction.objects.select_for_update().get(pk=txn.pk)
            services.apply_daraja_result(
                locked,
                result_code=result_code,
                result_desc=result_desc,
                payload=payload,
            )
    except MpesaTransaction.DoesNotExist:
        logger.warning(
            "Daraja callback raced a deleted transaction for %s", checkout_id
        )

    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
