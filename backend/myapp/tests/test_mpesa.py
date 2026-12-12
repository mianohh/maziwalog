"""M-Pesa: the shared result state machine and the Daraja webhook."""

import json
from decimal import Decimal

from django.test import override_settings
from rest_framework import status

from .. import services
from ..daraja import DarajaClient, DarajaError
from ..models import MpesaTransaction
from .base import ApiTestCase

SECRET = "test-callback-secret"


def _pending_txn(cooler, **overrides) -> MpesaTransaction:
    defaults = dict(
        cooler=cooler,
        purpose=MpesaTransaction.Purpose.STORE_DEBT,
        amount_kes=Decimal("100.00"),
        phone_number="254712345678",
        account_reference="RF",
        checkout_request_id="ws-co-test-1",
        status=MpesaTransaction.Status.PENDING,
    )
    defaults.update(overrides)
    return MpesaTransaction.objects.create(**defaults)


def _callback_payload(result_code=0, receipt="SFH999888777", checkout_id="ws-co-test-1"):
    return {
        "Body": {
            "stkCallback": {
                "MerchantRequestID": "m-1",
                "CheckoutRequestID": checkout_id,
                "ResultCode": result_code,
                "ResultDesc": "ok",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 100},
                        {"Name": "MpesaReceiptNumber", "Value": receipt},
                    ]
                },
            }
        }
    }


class ApplyDarajaResultTests(ApiTestCase):
    """The one state machine shared by the webhook and the poller."""

    def test_success_stores_receipt(self):
        txn = _pending_txn(cooler=self.cooler)
        services.apply_daraja_result(
            txn, result_code=0, result_desc="ok", receipt="SFH111"
        )
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)
        self.assertEqual(txn.mpesa_receipt_number, "SFH111")

    def test_success_extracts_receipt_from_payload(self):
        txn = _pending_txn(cooler=self.cooler)
        services.apply_daraja_result(
            txn, result_code=0, result_desc="ok", payload=_callback_payload()
        )
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)
        self.assertEqual(txn.mpesa_receipt_number, "SFH999888777")

    def test_failure_marks_failed(self):
        txn = _pending_txn(cooler=self.cooler)
        services.apply_daraja_result(txn, result_code=1032, result_desc="Cancelled")
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.FAILED)
        self.assertEqual(txn.result_code, 1032)

    def test_settled_payment_is_never_downgraded(self):
        txn = _pending_txn(
            cooler=self.cooler, status=MpesaTransaction.Status.SUCCESS,
            mpesa_receipt_number="SFH222",
        )
        services.apply_daraja_result(txn, result_code=1032, result_desc="late cancel")
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)
        self.assertEqual(txn.mpesa_receipt_number, "SFH222")

    def test_duplicate_receipt_fails_instead_of_raising(self):
        _pending_txn(
            cooler=self.cooler, checkout_request_id="ws-co-other",
            status=MpesaTransaction.Status.SUCCESS, mpesa_receipt_number="SFH333",
        )
        txn = _pending_txn(cooler=self.cooler, checkout_request_id="ws-co-test-2")
        services.apply_daraja_result(txn, result_code=0, receipt="SFH333")
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.FAILED)
        self.assertIn("already recorded", txn.result_desc)


@override_settings(DARAJA_CALLBACK_SECRET=SECRET)
class DarajaCallbackTests(ApiTestCase):
    def _post(self, payload, query=""):
        return self.client.post(
            f"/payments/daraja/callback/{query}",
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_rejects_wrong_secret(self):
        response = self._post(_callback_payload(), query="?secret=nope")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_rejects_missing_secret(self):
        response = self._post(_callback_payload())
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @override_settings(DARAJA_CALLBACK_SECRET="")
    def test_fails_closed_when_no_secret_is_configured(self):
        response = self._post(_callback_payload(), query="?secret=")
        ## Misconfiguration must reject every post, not accept them all.
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    def test_header_secret_is_accepted(self):
        txn = _pending_txn(cooler=self.cooler)
        response = self.client.post(
            "/payments/daraja/callback/",
            data=json.dumps(_callback_payload(checkout_id=txn.checkout_request_id)),
            content_type="application/json",
            HTTP_X_CALLBACK_SECRET=SECRET,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)

    def test_success_callback_settles_transaction(self):
        txn = _pending_txn(cooler=self.cooler)
        response = self._post(
            _callback_payload(checkout_id=txn.checkout_request_id), query=f"?secret={SECRET}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)
        self.assertEqual(txn.mpesa_receipt_number, "SFH999888777")

    def test_replayed_callback_is_idempotent(self):
        txn = _pending_txn(cooler=self.cooler)
        query = f"?secret={SECRET}"
        self._post(_callback_payload(checkout_id=txn.checkout_request_id), query=query)
        second = self._post(
            _callback_payload(
                result_code=1032, checkout_id=txn.checkout_request_id
            ),
            query=query,
        )
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        txn.refresh_from_db()
        ## The late "cancelled" replay must not steal a settled payment.
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)

    def test_unknown_checkout_id_is_acked(self):
        response = self._post(_callback_payload(), query=f"?secret={SECRET}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["ResultCode"], 0)

    def test_invalid_payload_is_400(self):
        response = self.client.post(
            "/payments/daraja/callback/",
            data=json.dumps({"nonsense": True}),
            content_type="application/json",
            HTTP_X_CALLBACK_SECRET=SECRET,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class DarajaClientConfigTests(ApiTestCase):
    def test_missing_callback_secret_fails_at_construction(self):
        with override_settings(
            DARAJA_CONSUMER_KEY="k",
            DARAJA_CONSUMER_SECRET="s",
            DARAJA_SHORTCODE="174379",
            DARAJA_PASSKEY="p",
            DARAJA_CALLBACK_URL="https://example.com/cb/",
            DARAJA_CALLBACK_SECRET="",
            DARAJA_ENV="sandbox",
        ):
            with self.assertRaises(DarajaError) as ctx:
                DarajaClient()
        self.assertIn("DARAJA_CALLBACK_SECRET", str(ctx.exception))

    def test_callback_url_carries_the_secret(self):
        with override_settings(
            DARAJA_CONSUMER_KEY="k",
            DARAJA_CONSUMER_SECRET="s",
            DARAJA_SHORTCODE="174379",
            DARAJA_PASSKEY="p",
            DARAJA_CALLBACK_URL="https://example.com/cb/",
            DARAJA_CALLBACK_SECRET="s3cr3t",
            DARAJA_ENV="sandbox",
        ):
            client = DarajaClient()
        self.assertEqual(
            client._callback_with_secret(), "https://example.com/cb/?secret=s3cr3t"
        )

    def test_production_refuses_test_shortcode(self):
        with override_settings(
            DARAJA_CONSUMER_KEY="k",
            DARAJA_CONSUMER_SECRET="s",
            DARAJA_SHORTCODE="174379",
            DARAJA_PASSKEY="p",
            DARAJA_CALLBACK_URL="https://example.com/cb/",
            DARAJA_CALLBACK_SECRET="s3cr3t",
            DARAJA_ENV="production",
        ):
            with self.assertRaises(DarajaError):
                DarajaClient()
