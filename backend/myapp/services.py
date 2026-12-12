import logging
import re
import uuid
from datetime import date, datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .daraja import DarajaClient, DarajaError
from .models import (
    MPESA_ACCOUNT_REFERENCE,
    Cooler,
    DailyMilkRate,
    Farmer,
    Membership,
    MilkIntake,
    MpesaTransaction,
    MonthlyStatement,
    StoreCreditTransaction,
    normalize_msisdn,
)

ZERO = Decimal("0.00")

logger = logging.getLogger(__name__)


## Registration helpers (shared by the REST API and the allauth signup form)


def next_member_number(cooler) -> str:
    """
    Next free ``<PREFIX>-0001`` number for one cooler.

    The cooler row is locked for the duration of the caller's transaction so
    two simultaneous registrations cannot hand out the same number; the
    database's unique constraint on (cooler, member_number) is the backstop.
    """
    pattern = re.compile(rf"^{re.escape(cooler.account_prefix)}-(\d+)$")
    highest = 0
    for number in Farmer.objects.filter(cooler=cooler).values_list(
        "member_number", flat=True
    ):
        match = pattern.match(number or "")
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{cooler.account_prefix}-{highest + 1:04d}"


def attach_membership(user, cooler, role: str, phone: str = "") -> Membership:
    """
    Add ``user`` to ``cooler`` with ``role``, creating the farmer profile too.

    Raises IntegrityError when the membership already exists, so callers can
    turn it into a user-facing message.
    """
    existing = Membership.objects.filter(user=user, cooler=cooler).first()
    if existing is not None:
        return existing

    with transaction.atomic():
        ## Lock the cooler row so member numbers cannot collide.
        Cooler.objects.select_for_update().filter(pk=cooler.pk).first()
        membership = Membership.objects.create(user=user, cooler=cooler, role=role)
        if role == Membership.Role.FARMER and not Farmer.objects.filter(
            user=user
        ).exists():
            Farmer.objects.create(
                cooler=cooler,
                user=user,
                member_number=next_member_number(cooler),
                full_name=user.full_name or user.email,
                phone_number=normalize_msisdn(phone or user.phone_number or ""),
            )
        if phone:
            normalized = normalize_msisdn(phone)
            if user.phone_number != normalized:
                user.phone_number = normalized
                user.save(update_fields=["phone_number"])
    return membership


def month_bounds(year: int, month: int):
    """
    Half-open UTC datetime range [start, end) covering one local calendar month.

    Used instead of ``created_at__year`` / ``created_at__month``: those compile to
    CONVERT_TZ(..., 'UTC', 'Africa/Nairobi'), which returns NULL on MariaDB/MySQL
    servers whose ``mysql.time_zone_name`` table has never been populated.
    """
    start = timezone.make_aware(datetime(year, month, 1))
    if month == 12:
        end = timezone.make_aware(datetime(year + 1, 1, 1))
    else:
        end = timezone.make_aware(datetime(year, month + 1, 1))
    return start, end


def generate_monthly_statement(farmer: Farmer, year: int, month: int) -> MonthlyStatement:
    """Compute (or recompute) one farmer's statement for YYYY-MM."""
    accepted_litres = (
        MilkIntake.objects.filter(
            cooler=farmer.cooler,
            farmer=farmer,
            collection_date__year=year,
            collection_date__month=month,
        ).aggregate(total=Sum("accepted_litres"))["total"]
        or ZERO
    )

    rate = DailyMilkRate.rate_for(farmer.cooler, date(year, month, 1))
    gross_earnings = accepted_litres * rate

    total_credit = (
        StoreCreditTransaction.objects.filter(
            cooler=farmer.cooler,
            farmer=farmer,
            transaction_date__year=year,
            transaction_date__month=month,
        ).aggregate(total=Sum("total_amount_kes"))["total"]
        or ZERO
    )

    start, end = month_bounds(year, month)
    debt_repaid = (
        MpesaTransaction.objects.filter(
            cooler=farmer.cooler,
            farmer=farmer,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            status=MpesaTransaction.Status.SUCCESS,
            created_at__gte=start,
            created_at__lt=end,
        ).aggregate(total=Sum("amount_kes"))["total"]
        or ZERO
    )

    unpaid_credit = max(ZERO, total_credit - debt_repaid)
    net_payout = gross_earnings - unpaid_credit

    status = (
        MonthlyStatement.PayoutStatus.DEBT_CARRYOVER
        if net_payout < ZERO
        else MonthlyStatement.PayoutStatus.PENDING
    )

    statement, _ = MonthlyStatement.objects.update_or_create(
        farmer=farmer,
        year=year,
        month=month,
        defaults={
            "cooler": farmer.cooler,
            "total_accepted_litres": accepted_litres,
            "applied_rate_kes": rate,
            "gross_earnings_kes": gross_earnings,
            "store_credit_deducted_kes": unpaid_credit,
            "net_payout_kes": net_payout,
            "payout_status": status,
        },
    )
    return statement


def generate_cooler_statements(cooler, year: int, month: int) -> int:
    """Run the engine for every active farmer of one cooler (tenant-scoped)."""
    count = 0
    for farmer in Farmer.objects.filter(cooler=cooler, is_active=True):
        generate_monthly_statement(farmer, year, month)
        count += 1
    return count


def _month_totals(cooler, year: int, month: int):
    """
    Per-farmer month totals as three grouped aggregates.

    Returns (rate, accepted, credit, repaid) — the last three keyed by farmer_id.
    """
    rate = DailyMilkRate.rate_for(cooler, date(year, month, 1))

    def totals(queryset, field):
        return {
            row["farmer_id"]: row["total"] or ZERO
            for row in queryset.values("farmer_id").annotate(total=Sum(field))
        }

    accepted = totals(
        MilkIntake.objects.filter(
            cooler=cooler, collection_date__year=year, collection_date__month=month
        ),
        "accepted_litres",
    )
    credit = totals(
        StoreCreditTransaction.objects.filter(
            cooler=cooler, transaction_date__year=year, transaction_date__month=month
        ),
        "total_amount_kes",
    )
    start, end = month_bounds(year, month)
    repaid = totals(
        MpesaTransaction.objects.filter(
            cooler=cooler,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            status=MpesaTransaction.Status.SUCCESS,
            created_at__gte=start,
            created_at__lt=end,
        ),
        "amount_kes",
    )
    return rate, accepted, credit, repaid


def _summary_row(farmer, year: int, month: int, rate, accepted, credit, repaid) -> dict:
    a = accepted.get(farmer.pk, ZERO)
    c = credit.get(farmer.pk, ZERO)
    r = repaid.get(farmer.pk, ZERO)
    unpaid = max(ZERO, c - r)
    gross = a * rate
    return {
        "member_number": farmer.member_number,
        "full_name": farmer.full_name,
        "year": year,
        "month": month,
        "accepted_litres": a,
        "rate_per_litre_kes": rate,
        "gross_kes": gross,
        "store_credit_kes": c,
        "debt_repaid_kes": r,
        "unpaid_credit_kes": unpaid,
        "net_kes": gross - unpaid,
    }


def farmer_summary(farmer: Farmer, year: int, month: int) -> dict:
    """Current-month position used by the farmer portal and GET summary API."""
    totals = _month_totals(farmer.cooler, year, month)
    return _summary_row(farmer, year, month, *totals)


def farmer_summaries(cooler, year: int, month: int) -> list:
    """Current-month position for every active farmer — no per-farmer query loop."""
    rate, accepted, credit, repaid = _month_totals(cooler, year, month)
    return [
        _summary_row(farmer, year, month, rate, accepted, credit, repaid)
        for farmer in Farmer.objects.filter(cooler=cooler, is_active=True)
    ]


def cooler_dashboard_stats(cooler) -> dict:
    """Roll-up numbers for the manager home screen (all queries tenant-scoped)."""
    ## localdate, not date.today(): Render's clock is UTC, so `today` would
    ## stay on yesterday's date until 03:00 EAT.
    today = timezone.localdate()
    month_start = today.replace(day=1)

    litres_today = (
        MilkIntake.objects.filter(cooler=cooler, collection_date=today).aggregate(
            total=Sum("accepted_litres")
        )["total"]
        or ZERO
    )
    litres_month = (
        MilkIntake.objects.filter(
            cooler=cooler, collection_date__gte=month_start
        ).aggregate(total=Sum("accepted_litres"))["total"]
        or ZERO
    )
    credit_month = (
        StoreCreditTransaction.objects.filter(
            cooler=cooler, transaction_date__gte=month_start
        ).aggregate(total=Sum("total_amount_kes"))["total"]
        or ZERO
    )
    summaries = farmer_summaries(cooler, today.year, today.month)
    credit_outstanding = sum((s["unpaid_credit_kes"] for s in summaries), ZERO)

    return {
        "farmers": len(summaries),
        "litres_today": litres_today,
        "litres_month": litres_month,
        "credit_month": credit_month,
        "credit_outstanding": credit_outstanding,
        "gross_month": sum((s["gross_kes"] for s in summaries), ZERO),
        "rate": DailyMilkRate.rate_for(cooler),
        "pending_statements": MonthlyStatement.objects.filter(
            cooler=cooler, payout_status=MonthlyStatement.PayoutStatus.PENDING
        ).count(),
        "pending_payments": MpesaTransaction.objects.filter(
            cooler=cooler, status=MpesaTransaction.Status.PENDING
        ).count(),
    }


## M-Pesa (Daraja) initiation


def account_reference_for(cooler) -> str:
    """
    What the farmer sees on the M-Pesa statement line.

    The cooler's own till/paybill beats the generic brand string: a payer can
    then reconcile the debit against the co-op without opening the app.
    """
    return (cooler.till_or_paybill or cooler.slug or MPESA_ACCOUNT_REFERENCE)[:30]


def initiate_stk_push(*, cooler, farmer, phone, amount, purpose, user=None):
    """
    Persist the transaction first, then call Daraja.

    The webhook and the status poller both reconcile against the unique
    ``CheckoutRequestID``. When the row was written *after* the push, a fast
    callback found nothing and was ACKed into the void — the payment then
    stayed PENDING forever. The row now exists before the push leaves, with a
    placeholder id that is swapped for Daraja's real one on success.
    """
    account_ref = account_reference_for(cooler)
    desc = (
        "Store debt"
        if purpose == MpesaTransaction.Purpose.STORE_DEBT
        else "Subscription"
    )

    txn = MpesaTransaction.objects.create(
        cooler=cooler,
        farmer=farmer,
        purpose=purpose,
        amount_kes=amount,
        phone_number=phone,
        account_reference=account_ref,
        ## Unique + NOT NULL, so it cannot be blank while Daraja is thinking.
        checkout_request_id=f"initiating-{uuid.uuid4().hex}",
        status=MpesaTransaction.Status.PENDING,
        result_desc="Initiating STK push…",
    )

    def _fail(message: str) -> None:
        MpesaTransaction.objects.filter(pk=txn.pk).update(
            status=MpesaTransaction.Status.FAILED,
            result_desc=message[:255],
        )
        txn.refresh_from_db()

    try:
        response = DarajaClient().initiate_stk_push(
            phone=phone,
            amount=int(amount),
            account_ref=account_ref,
            desc=desc,
        )
    except DarajaError as exc:
        _fail(str(exc))
        raise

    checkout_id = response.get("CheckoutRequestID")
    if not checkout_id:
        message = f"Unexpected Daraja response: {response}"
        _fail(message)
        raise DarajaError(message)

    txn.checkout_request_id = checkout_id
    txn.merchant_request_id = response.get("MerchantRequestID") or ""
    txn.result_desc = ""
    txn.save(
        update_fields=[
            "checkout_request_id",
            "merchant_request_id",
            "result_desc",
            "updated_at",
        ]
    )
    return txn


## M-Pesa result reconciliation
##
## One state machine for both Daraja result sources: the webhook
## (``myapp.views.daraja_callback``) and the synchronous status poller
## (``api.views.PaymentStatus``). Both must agree on how a row converges to
## SUCCESS / FAILED, so the rules live here and nowhere else.


def receipt_from_callback_payload(payload) -> str | None:
    """``MpesaReceiptNumber`` out of a Daraja stkCallback payload, if present."""
    try:
        items = payload["Body"]["stkCallback"].get("CallbackMetadata", {}).get("Item", [])
    except (AttributeError, KeyError, TypeError):
        return None
    for item in items:
        if isinstance(item, dict) and item.get("Name") == "MpesaReceiptNumber":
            return item.get("Value")
    return None


def apply_daraja_result(
    txn: MpesaTransaction,
    *,
    result_code: int,
    result_desc: str = "",
    payload=None,
    receipt: str | None = None,
) -> MpesaTransaction:
    """
    Converge one transaction row on a Daraja result. Idempotent.

    * A row already SUCCESS is never downgraded — a late or replayed
      callback cannot steal a settled payment.
    * A receipt number already owned by another row fails this row instead
      of raising (the unique index would otherwise 500 the webhook) and
      records why, so the conflict is visible in the ledger.
    * ``payload`` (the raw webhook body) is stored when provided, so the
      audit trail keeps Safaricom's exact words.

    Callers hold the row lock (``select_for_update``) when racing the
    webhook; the poller calls it on a plain row.
    """
    if txn.status == MpesaTransaction.Status.SUCCESS:
        return txn

    if receipt is None and payload is not None:
        receipt = receipt_from_callback_payload(payload)

    txn.result_code = int(result_code)
    txn.result_desc = (result_desc or "")[:255]
    if payload is not None:
        txn.raw_callback_payload = payload

    if int(result_code) == 0:
        if receipt and MpesaTransaction.objects.filter(
            mpesa_receipt_number=receipt
        ).exclude(pk=txn.pk).exists():
            logger.warning(
                "Duplicate M-Pesa receipt %s reported for %s", receipt,
                txn.checkout_request_id,
            )
            txn.status = MpesaTransaction.Status.FAILED
            txn.result_desc = (
                f"Receipt {receipt} was already recorded on another transaction"
            )
        else:
            if receipt:
                txn.mpesa_receipt_number = receipt
            txn.status = MpesaTransaction.Status.SUCCESS
    else:
        txn.status = MpesaTransaction.Status.FAILED

    txn.save()
    return txn
