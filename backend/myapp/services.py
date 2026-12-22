import logging
import re
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.core.cache import cache
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .daraja import DarajaClient, DarajaError
from .models import (
    MPESA_ACCOUNT_REFERENCE,
    Cooler,
    DailyMilkRate,
    Farmer,
    Membership,
    MilkIntake,
    MonthlyStatement,
    MpesaTransaction,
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


def _statements_before(year: int, month: int) -> Q:
    """Q() matching statement rows of every month strictly before YYYY-MM."""
    return Q(year__lt=year) | Q(year=year, month__lt=month)


def carry_forward(cooler, year: int, month: int, *, farmer=None) -> dict:
    """
    The store-credit balance each farmer brings into YYYY-MM, per farmer.

    A balance does not reset when the calendar does. Credit issued in an
    earlier month stays owed until it is either repaid over M-Pesa
    (purpose STORE_DEBT) or withheld by an earlier month's statement, so
    the opening balance is derived from those three ledgers:

        carry = credit issued before this month
              - STORE_DEBT repayments before this month
              - deducted by statements of months before this month

    Deriving it from the raw rows instead of a stored running total means it
    stays correct when an old month is regenerated or a back-dated credit
    lands after its own statement was produced: the debt reappears in the
    next statement instead of vanishing.

    A negative result is a credit balance in the farmer's favour (repaid
    more than was owed), which offsets future credit rather than being
    discarded.

    Returns a dict keyed by farmer_id with the three inputs.
    """
    start, _ = month_bounds(year, month)
    month_start = date(year, month, 1)

    credit_qs = StoreCreditTransaction.objects.filter(
        cooler=cooler, transaction_date__lt=month_start
    )
    repaid_qs = MpesaTransaction.objects.filter(
        cooler=cooler,
        purpose=MpesaTransaction.Purpose.STORE_DEBT,
        status=MpesaTransaction.Status.SUCCESS,
        created_at__lt=start,
    )
    deducted_qs = MonthlyStatement.objects.filter(cooler=cooler).filter(
        _statements_before(year, month)
    )
    if farmer is not None:
        credit_qs = credit_qs.filter(farmer=farmer)
        repaid_qs = repaid_qs.filter(farmer=farmer)
        deducted_qs = deducted_qs.filter(farmer=farmer)

    def grouped(queryset, field):
        return {
            row["farmer_id"]: row["total"] or ZERO
            for row in queryset.values("farmer_id").annotate(total=Sum(field))
        }

    credit = grouped(credit_qs, "total_amount_kes")
    repaid = grouped(repaid_qs, "amount_kes")
    deducted = grouped(deducted_qs, "store_credit_deducted_kes")
    return {"credit": credit, "repaid": repaid, "deducted": deducted}


def _carry_for(farmer_id, totals: dict) -> Decimal:
    """Opening balance of one farmer out of :func:`carry_forward` output."""
    return (
        totals["credit"].get(farmer_id, ZERO)
        - totals["repaid"].get(farmer_id, ZERO)
        - totals["deducted"].get(farmer_id, ZERO)
    )


def generate_monthly_statement(farmer: Farmer, year: int, month: int) -> MonthlyStatement:
    """
    Compute (or recompute) one farmer's statement for YYYY-MM.

    Money rules, in order:

    1. ``carry`` is what last month (and every month before it) left unpaid.
    2. ``outstanding`` adds this month's credit and subtracts this month's
       M-Pesa repayments.
    3. The co-op can only withhold what this month's milk is worth, so the
       deduction is capped at the gross payout. Whatever is left over is
       carried into the next statement by :func:`carry_forward`.
    4. The payout therefore never goes negative: DEBT_CARRYOVER means "the
       shop book still has a balance after this milk", not "we owe you less
       than nothing".
    """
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

    carry = _carry_for(
        farmer.pk, carry_forward(farmer.cooler, year, month, farmer=farmer)
    )
    outstanding = carry + total_credit - debt_repaid
    deducted = min(max(outstanding, ZERO), gross_earnings)
    net_payout = gross_earnings - deducted

    status = (
        MonthlyStatement.PayoutStatus.DEBT_CARRYOVER
        if outstanding > gross_earnings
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
            "carried_forward_kes": carry,
            "store_credit_deducted_kes": deducted,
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


def _month_totals(cooler, year: int, month: int) -> dict:
    """
    Per-farmer position for one month, as grouped aggregates.

    Everything is keyed by farmer_id except the rate, so one cooler-wide
    pass feeds every row: month intake, month credit, month repayments,
    the balance carried into the month, and what this month's statement
    has already withheld from the payout.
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
    carry = carry_forward(cooler, year, month)
    ## What this month's own statement has withheld. Subtracting it keeps the
    ## portal and the dashboard from prompting a farmer to repay a balance the
    ## co-op already kept out of their payout.
    withheld = totals(
        MonthlyStatement.objects.filter(cooler=cooler, year=year, month=month),
        "store_credit_deducted_kes",
    )
    return {
        "rate": rate,
        "accepted": accepted,
        "credit": credit,
        "repaid": repaid,
        "carry": carry,
        "withheld": withheld,
    }


def _summary_row(farmer, year: int, month: int, totals: dict) -> dict:
    """
    One farmer's live position, used by the portal and the dashboard roll-up.

    ``unpaid_credit_kes`` is the balance still on the shop book *now*: what
    was carried in, plus this month's credit, minus this month's repayments
    and minus anything this month's statement has already withheld.
    """
    a = totals["accepted"].get(farmer.pk, ZERO)
    c = totals["credit"].get(farmer.pk, ZERO)
    r = totals["repaid"].get(farmer.pk, ZERO)
    withheld = totals["withheld"].get(farmer.pk, ZERO)
    carry = _carry_for(farmer.pk, totals["carry"])
    outstanding = carry + c - r
    unpaid = max(ZERO, outstanding - withheld)
    gross = a * totals["rate"]
    return {
        "member_number": farmer.member_number,
        "full_name": farmer.full_name,
        "year": year,
        "month": month,
        "accepted_litres": a,
        "rate_per_litre_kes": totals["rate"],
        "gross_kes": gross,
        "store_credit_kes": c,
        "debt_repaid_kes": r,
        "carried_forward_kes": carry,
        "unpaid_credit_kes": unpaid,
        "net_kes": gross - unpaid,
    }


def farmer_summary(farmer: Farmer, year: int, month: int) -> dict:
    """Current-month position used by the farmer portal and GET summary API."""
    totals = _month_totals(farmer.cooler, year, month)
    return _summary_row(farmer, year, month, totals)


def farmer_summaries(cooler, year: int, month: int) -> list:
    """Current-month position for every active farmer, from one query pass."""
    totals = _month_totals(cooler, year, month)
    return [
        _summary_row(farmer, year, month, totals)
        for farmer in Farmer.objects.filter(cooler=cooler, is_active=True)
    ]


def statement_closing_balance(statement: MonthlyStatement) -> Decimal:
    """
    What is still on the shop book once this statement has been applied.

    Recomputed from the ledger rather than read off the row, so a credit or
    repayment recorded after generation is reflected immediately: the
    printed "still on the shop book" figure can never disagree with the
    numbers the farmer can see elsewhere.
    """
    credits = (
        StoreCreditTransaction.objects.filter(
            cooler=statement.cooler,
            farmer=statement.farmer,
            transaction_date__year=statement.year,
            transaction_date__month=statement.month,
        ).aggregate(total=Sum("total_amount_kes"))["total"]
        or ZERO
    )
    start, end = month_bounds(statement.year, statement.month)
    repaid = (
        MpesaTransaction.objects.filter(
            cooler=statement.cooler,
            farmer=statement.farmer,
            purpose=MpesaTransaction.Purpose.STORE_DEBT,
            status=MpesaTransaction.Status.SUCCESS,
            created_at__gte=start,
            created_at__lt=end,
        ).aggregate(total=Sum("amount_kes"))["total"]
        or ZERO
    )
    outstanding = statement.carried_forward_kes + credits - repaid
    return max(ZERO, outstanding - statement.store_credit_deducted_kes)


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
    callback found nothing and was ACKed into the void, so the payment stayed
    PENDING forever. The row now exists before the push leaves, with a
    placeholder id that is swapped for Daraja's real one on success; any
    result that arrived during that swap is applied immediately.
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

    ## A callback that beat this UPDATE was stashed rather than discarded:
    ## settle the row with it now, so the payment does not wait for a retry
    ## that Safaricom may never send.
    orphaned = take_orphaned_result(checkout_id)
    if orphaned:
        logger.info("Applying a callback that predated %s", checkout_id)
        apply_daraja_result(txn, **orphaned)
        txn.refresh_from_db()
    return txn


## M-Pesa result reconciliation
##
## One state machine for both Daraja result sources: the webhook
## (``myapp.views.daraja_callback``) and the synchronous status poller
## (``api.views.PaymentStatus``). Both must agree on how a row converges to
## SUCCESS / FAILED, so the rules live here and nowhere else.


def _callback_items(payload) -> list:
    """
    The CallbackMetadata items of either Daraja result shape.

    The webhook nests them under ``Body.stkCallback``; the synchronous
    status query returns them at the top level. Both carry Amount and
    MpesaReceiptNumber, so one reader serves both result sources.
    """
    if not isinstance(payload, dict):
        return []
    node = payload.get("Body")
    if isinstance(node, dict):
        node = node.get("stkCallback")
    if not isinstance(node, dict):
        node = payload
    metadata = node.get("CallbackMetadata") or {}
    if not isinstance(metadata, dict):
        return []
    items = metadata.get("Item") or []
    return [item for item in items if isinstance(item, dict)]


def _payload_value(payload, name: str):
    for item in _callback_items(payload):
        if item.get("Name") == name:
            return item.get("Value")
    return None


def receipt_from_callback_payload(payload) -> str | None:
    """``MpesaReceiptNumber`` out of a Daraja result payload, if present."""
    try:
        return _payload_value(payload, "MpesaReceiptNumber")
    except (AttributeError, KeyError, TypeError):
        return None


def amount_from_callback_payload(payload):
    """``Amount`` out of a Daraja result payload, if present."""
    try:
        return _payload_value(payload, "Amount")
    except (AttributeError, KeyError, TypeError):
        return None


def _amount_matches(reported, expected) -> bool:
    """
    True when Safaricom's echoed amount is the amount we asked for.

    Compared numerically so ``100``, ``100.0`` and ``Decimal("100.00")``
    are the same figure. Anything unparseable counts as a mismatch: a
    payment we cannot verify is a payment we do not settle.
    """
    try:
        return Decimal(str(reported)) == Decimal(str(expected))
    except (InvalidOperation, ValueError, TypeError):
        return False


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

    * A row already SUCCESS is never downgraded: a late or replayed
      callback cannot steal a settled payment.
    * The echoed Amount must match the amount we asked for. A callback
      describing a different figure is not describing this transaction
      (replayed body, tampered webhook, shortcode mix-up), so it fails
      the row instead of settling it.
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
        reported = amount_from_callback_payload(payload) if payload is not None else None
        if reported is not None and not _amount_matches(reported, txn.amount_kes):
            logger.error(
                "M-Pesa amount mismatch for %s: asked KES %s, callback reported KES %s",
                txn.checkout_request_id,
                txn.amount_kes,
                reported,
            )
            txn.status = MpesaTransaction.Status.FAILED
            txn.result_desc = (
                f"Amount mismatch: asked for KES {txn.amount_kes}, "
                f"callback reported KES {reported}"
            )[:255]
        elif receipt and MpesaTransaction.objects.filter(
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


## Results that arrive before the CheckoutRequestID lands
##
## ``initiate_stk_push`` writes the row with a placeholder id, calls Daraja,
## then swaps in the real CheckoutRequestID. A callback that arrives inside
## that window finds nothing to update: ACKing it would retire the callback
## and leave the payment PENDING forever. The webhook therefore stashes the
## result here (and answers 503 so Safaricom retries), and the swap picks the
## stash up. Either path settles the row.
ORPHANED_RESULT_TTL_SECONDS = 3600


def _orphaned_key(checkout_id: str) -> str:
    return f"daraja:orphaned:{checkout_id}"


def remember_orphaned_result(
    *, checkout_id: str, result_code: int, result_desc: str = "", payload=None
) -> None:
    """Stash a Daraja result whose CheckoutRequestID has not been written yet."""
    cache.set(
        _orphaned_key(checkout_id),
        {
            "result_code": int(result_code),
            "result_desc": result_desc or "",
            "payload": payload,
        },
        timeout=ORPHANED_RESULT_TTL_SECONDS,
    )


def take_orphaned_result(checkout_id: str):
    """Pop the stashed result for ``checkout_id``, or None when there is none."""
    key = _orphaned_key(checkout_id)
    stored = cache.get(key)
    if stored is None:
        return None
    cache.delete(key)
    return stored
