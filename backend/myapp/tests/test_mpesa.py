"""M-Pesa: the shared result state machine and the Daraja webhook."""

import json
from decimal import Decimal
from unittest.mock import patch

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

    def test_amount_mismatch_fails_instead_of_settling(self):
        ## The callback must echo the amount we asked for. A different
        ## figure means the payload is not describing this transaction, so
        ## it is never turned into money.
        txn = _pending_txn(cooler=self.cooler, amount_kes=Decimal("250.00"))
        services.apply_daraja_result(
            txn, result_code=0, result_desc="ok", payload=_callback_payload()
        )
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.FAILED)
        self.assertIn("Amount mismatch", txn.result_desc)
        self.assertIsNone(txn.mpesa_receipt_number)

    def test_amount_is_compared_numerically(self):
        ## Safaricom sends 100 where we asked for 100.00; that is the same
        ## money, not a mismatch.
        txn = _pending_txn(cooler=self.cooler, amount_kes=Decimal("100.00"))
        services.apply_daraja_result(
            txn, result_code=0, result_desc="ok", payload=_callback_payload()
        )
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)

    def test_status_query_payload_is_read_like_a_callback(self):
        ## The synchronous status query returns CallbackMetadata at the top
        ## level rather than under Body.stkCallback. One reader must serve
        ## both sources, or a poller-confirmed payment would record no
        ## receipt and verify no amount.
        payload = {
            "ResultCode": 0,
            "ResultDesc": "ok",
            "CallbackMetadata": {
                "Item": [
                    {"Name": "Amount", "Value": 100.0},
                    {"Name": "MpesaReceiptNumber", "Value": "SFH555"},
                ]
            },
        }
        self.assertEqual(services.receipt_from_callback_payload(payload), "SFH555")
        self.assertEqual(services.amount_from_callback_payload(payload), 100.0)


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

    def test_unknown_checkout_id_is_nacked(self):
        ## A 200 here would retire the callback while our own UPDATE of the
        ## CheckoutRequestID is still in flight, and a successful payment
        ## would be recorded nowhere. 503 asks Safaricom to retry, and the
        ## result is stashed so the row can settle itself when it lands.
        response = self._post(_callback_payload(), query=f"?secret={SECRET}")
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(response["Retry-After"], "5")
        self.assertEqual(response.json()["ResultCode"], 1)
        stashed = services.take_orphaned_result("ws-co-test-1")
        self.assertIsNotNone(stashed)
        self.assertEqual(stashed["result_code"], 0)
        self.assertEqual(stashed["payload"], _callback_payload())

    def test_invalid_payload_is_400(self):
        response = self.client.post(
            "/payments/daraja/callback/",
            data=json.dumps({"nonsense": True}),
            content_type="application/json",
            HTTP_X_CALLBACK_SECRET=SECRET,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class OrphanedResultTests(ApiTestCase):
    """Results that arrive before the CheckoutRequestID has been written."""

    def test_stash_is_written_once_and_consumed_once(self):
        services.remember_orphaned_result(
            checkout_id="ws-stash", result_code=0, result_desc="ok", payload={"a": 1}
        )
        taken = services.take_orphaned_result("ws-stash")
        self.assertEqual(taken["result_code"], 0)
        self.assertEqual(taken["payload"], {"a": 1})
        self.assertIsNone(services.take_orphaned_result("ws-stash"))

    @patch("myapp.services.DarajaClient")
    def test_push_settles_a_result_that_arrived_early(self, daraja):
        ## The callback beat our UPDATE of the placeholder id and was
        ## stashed. The swap must pick it up, or the payment waits for a
        ## retry that Safaricom may never send.
        daraja.return_value.initiate_stk_push.return_value = {
            "CheckoutRequestID": "ws-late-push",
            "MerchantRequestID": "m-late",
        }
        services.remember_orphaned_result(
            checkout_id="ws-late-push",
            result_code=0,
            result_desc="ok",
            payload=_callback_payload(checkout_id="ws-late-push"),
        )
        txn = services.initiate_stk_push(
            cooler=self.cooler,
            farmer=self.farmer,
            phone="254712345678",
            amount=Decimal("100.00"),
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
        )
        txn.refresh_from_db()
        self.assertEqual(txn.status, MpesaTransaction.Status.SUCCESS)
        self.assertEqual(txn.mpesa_receipt_number, "SFH999888777")
        ## Consumed, so a later push cannot replay it.
        self.assertIsNone(services.take_orphaned_result("ws-late-push"))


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
        ), self.assertRaises(DarajaError) as ctx:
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
        ), self.assertRaises(DarajaError):
            DarajaClient()
