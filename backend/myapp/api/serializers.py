"""API serializers."""

from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .. import services
from ..models import (
    Cooler,
    DailyMilkRate,
    Farmer,
    Membership,
    MilkIntake,
    MonthlyStatement,
    MpesaTransaction,
    StoreCreditTransaction,
    User,
    normalize_msisdn,
)
from .permissions import SELF_SERVE_ROLES


def _check_password_pair(attrs) -> None:
    """Signup and reset-confirm both confirm the pair the same way."""
    if attrs["password"] != attrs["password_confirmation"]:
        raise serializers.ValidationError(
            {"password_confirmation": "Passwords do not match."}
        )


## Identity (login / me / session-token / register / workspace-setup)


class CoolerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cooler
        fields = ["id", "name", "county", "till_or_paybill", "account_prefix"]


def identity_payload(user: User, token_key: str | None = None, request=None) -> dict:
    """Build the identity dict shared by every auth endpoint."""
    memberships = list(
        Membership.objects.select_related("cooler")
        .filter(user=user, is_active=True)
        .order_by("id")
    )
    is_staff = bool(user.is_staff or user.is_superuser)
    if is_staff:
        coolers = list(Cooler.objects.order_by("id"))
    else:
        coolers = [m.cooler for m in memberships]

    active_cooler_id = None
    role = None
    if request is not None:
        cooler = getattr(request, "cooler", None)
        active_cooler_id = cooler.id if cooler else None
        role = getattr(request, "role", None)
        if role == "ANONYMOUS":
            role = None
    if active_cooler_id is None:
        if memberships:
            active_cooler_id = memberships[0].cooler_id
            role = memberships[0].role
        elif coolers:
            active_cooler_id = coolers[0].id

    return {
        "token": token_key,
        "email": user.email,
        "full_name": user.full_name or "",
        "phone_number": user.phone_number or "",
        "is_staff": is_staff,
        "is_superuser": bool(user.is_superuser),
        "role": role,
        "active_cooler_id": active_cooler_id,
        "memberships": [
            {"role": m.role, "is_active": m.is_active, "cooler": CoolerSerializer(m.cooler).data}
            for m in memberships
        ],
        "coolers": CoolerSerializer(coolers, many=True).data,
    }


## Domain


class FarmerSerializer(serializers.ModelSerializer):
    cooler_name = serializers.CharField(source="cooler.name", read_only=True)

    class Meta:
        model = Farmer
        fields = [
            "id",
            "member_number",
            "full_name",
            "phone_number",
            "national_id",
            "is_active",
            "cooler_name",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class FarmerCreateSerializer(serializers.Serializer):
    member_number = serializers.CharField(max_length=30, required=False, allow_blank=True)
    full_name = serializers.CharField(max_length=150)
    phone_number = serializers.CharField(max_length=15)
    national_id = serializers.CharField(max_length=20, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False, default=True)

    def validate_phone_number(self, value):
        msisdn = normalize_msisdn(value)
        if not msisdn:
            raise serializers.ValidationError("A phone number is required.")
        return msisdn


class MilkIntakeSerializer(serializers.ModelSerializer):
    member_number = serializers.CharField(source="farmer.member_number", read_only=True)
    farmer_name = serializers.CharField(source="farmer.full_name", read_only=True)
    recorded_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = MilkIntake
        fields = [
            "id",
            "member_number",
            "farmer_name",
            "collection_date",
            "session",
            "accepted_litres",
            "rejected_litres",
            "rejection_reason",
            "recorded_by",
            "created_at",
        ]
        read_only_fields = ["id", "created_at", "recorded_by"]


class IntakeCreateSerializer(serializers.Serializer):
    """
    POST /api/v1/intake/ payload:

        member_number, session, accepted_litres, rejected_litres
    """

    member_number = serializers.CharField(max_length=30)
    collection_date = serializers.DateField(required=False)
    session = serializers.ChoiceField(choices=MilkIntake.Session.choices)
    ## Non-negative at the API boundary: the database CheckConstraints say
    ## the same thing, but TiDB (MySQL wire protocol) does not create them,
    ## so this is where the rule actually holds.
    accepted_litres = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.00")
    )
    rejected_litres = serializers.DecimalField(
        max_digits=8, decimal_places=2, required=False, default=Decimal("0.00"),
        min_value=Decimal("0.00"),
    )
    rejection_reason = serializers.CharField(max_length=150, required=False, allow_blank=True)


class FarmerSummarySerializer(serializers.Serializer):
    """Response of GET /api/v1/farmers/<member_no>/summary/."""

    member_number = serializers.CharField()
    full_name = serializers.CharField()
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    accepted_litres = serializers.DecimalField(max_digits=10, decimal_places=2)
    rate_per_litre_kes = serializers.DecimalField(max_digits=10, decimal_places=2)
    gross_kes = serializers.DecimalField(max_digits=12, decimal_places=2)
    store_credit_kes = serializers.DecimalField(max_digits=12, decimal_places=2)
    debt_repaid_kes = serializers.DecimalField(max_digits=12, decimal_places=2)
    ## Balance owed when this month opened; negative means the farmer had
    ## overpaid and the surplus offsets this month's credit.
    carried_forward_kes = serializers.DecimalField(max_digits=12, decimal_places=2)
    unpaid_credit_kes = serializers.DecimalField(max_digits=12, decimal_places=2)
    net_kes = serializers.DecimalField(max_digits=12, decimal_places=2)


class StoreCreditSerializer(serializers.ModelSerializer):
    member_number = serializers.CharField(source="farmer.member_number", read_only=True)
    farmer_name = serializers.CharField(source="farmer.full_name", read_only=True)
    recorded_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = StoreCreditTransaction
        fields = [
            "id",
            "member_number",
            "farmer_name",
            "item_name",
            "quantity",
            "unit_price_kes",
            "total_amount_kes",
            "transaction_date",
            "recorded_by",
        ]


class StoreCreditCreateSerializer(serializers.Serializer):
    member_number = serializers.CharField(max_length=30)
    item_name = serializers.CharField(max_length=120)
    quantity = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=Decimal("0.01"))
    unit_price_kes = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    transaction_date = serializers.DateField(required=False)


class StatementListSerializer(serializers.ModelSerializer):
    member_number = serializers.CharField(source="farmer.member_number", read_only=True)
    farmer_name = serializers.CharField(source="farmer.full_name", read_only=True)
    month_name = serializers.CharField(read_only=True)

    class Meta:
        model = MonthlyStatement
        fields = [
            "id",
            "member_number",
            "farmer_name",
            "year",
            "month",
            "month_name",
            "total_accepted_litres",
            "applied_rate_kes",
            "gross_earnings_kes",
            "carried_forward_kes",
            "store_credit_deducted_kes",
            "net_payout_kes",
            "payout_status",
            "coop_mpesa_payout_receipt",
            "generated_at",
        ]


class StatementDetailSerializer(serializers.ModelSerializer):
    member_number = serializers.CharField(source="farmer.member_number", read_only=True)
    farmer_name = serializers.CharField(source="farmer.full_name", read_only=True)
    phone_number = serializers.CharField(source="farmer.phone_number", read_only=True)
    month_name = serializers.CharField(read_only=True)
    cooler = CoolerSerializer(read_only=True)
    intakes = serializers.SerializerMethodField()
    credits = serializers.SerializerMethodField()
    shop_balance_after_kes = serializers.SerializerMethodField()

    class Meta:
        model = MonthlyStatement
        fields = [
            "id",
            "member_number",
            "farmer_name",
            "phone_number",
            "year",
            "month",
            "month_name",
            "total_accepted_litres",
            "applied_rate_kes",
            "gross_earnings_kes",
            "carried_forward_kes",
            "store_credit_deducted_kes",
            "net_payout_kes",
            "payout_status",
            "coop_mpesa_payout_receipt",
            "generated_at",
            "cooler",
            "intakes",
            "credits",
            "shop_balance_after_kes",
        ]

    def get_intakes(self, obj):
        qs = MilkIntake.objects.filter(
            farmer=obj.farmer,
            collection_date__year=obj.year,
            collection_date__month=obj.month,
        ).order_by("collection_date", "session")
        return MilkIntakeSerializer(qs, many=True).data

    def get_credits(self, obj):
        qs = StoreCreditTransaction.objects.filter(
            farmer=obj.farmer,
            transaction_date__year=obj.year,
            transaction_date__month=obj.month,
        ).order_by("transaction_date", "id")
        return StoreCreditSerializer(qs, many=True).data

    def get_shop_balance_after_kes(self, obj):
        ## Printed as "still on the shop book after this milk", so it must be
        ## what is left over, not what was withheld: normally zero, and the
        ## part of the debt this month's payout could not cover when the shop
        ## book is bigger than the milk.
        return services.statement_closing_balance(obj)


class DailyMilkRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyMilkRate
        fields = ["id", "effective_date", "rate_per_litre_kes"]


class PaymentListSerializer(serializers.ModelSerializer):
    member_number = serializers.SerializerMethodField()
    farmer_name = serializers.SerializerMethodField()

    class Meta:
        model = MpesaTransaction
        fields = [
            "checkout_request_id",
            "merchant_request_id",
            "member_number",
            "farmer_name",
            "account_reference",
            "phone_number",
            "amount_kes",
            "status",
            "mpesa_receipt_number",
            "result_code",
            "result_desc",
            "created_at",
            "updated_at",
        ]

    def get_member_number(self, obj):
        return obj.farmer.member_number if obj.farmer else None

    def get_farmer_name(self, obj):
        return obj.farmer.full_name if obj.farmer else None


class STKPushSerializer(serializers.Serializer):
    """POST /api/v1/payments/stk-push/ payload."""

    member_number = serializers.CharField(max_length=30, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=15)
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=1)

    def validate_phone(self, value):
        msisdn = normalize_msisdn(value)
        if len(msisdn) != 12 or not msisdn.startswith("254"):
            raise serializers.ValidationError("Enter a valid Kenyan number, e.g. 0712345678.")
        return msisdn

    def validate_amount(self, value):
        if value != value.to_integral_value():
            raise serializers.ValidationError("Daraja requires a whole-shilling amount.")
        return value


class PaymentStatusSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = MpesaTransaction
        fields = [
            "checkout_request_id",
            "status",
            "status_display",
            "amount_kes",
            "mpesa_receipt_number",
            "result_code",
            "result_desc",
            "account_reference",
            "updated_at",
        ]


## Auth request bodies


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    ## Self-service signup may only claim the farmer role: a clerk is granted
    ## by a manager through ApproveClerk below, never claimed at signup.
    account_type = serializers.ChoiceField(choices=SELF_SERVE_ROLES)
    cooler_id = serializers.IntegerField()
    phone_number = serializers.CharField(max_length=15, required=False, allow_blank=True)
    password = serializers.CharField(
        write_only=True, min_length=8, validators=[validate_password]
    )
    password_confirmation = serializers.CharField(write_only=True, min_length=8)

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        _check_password_pair(attrs)
        if attrs["account_type"] == Membership.Role.FARMER and not attrs.get("phone_number"):
            raise serializers.ValidationError(
                {"phone_number": "A phone number is required for farmers."}
            )
        cooler = Cooler.objects.filter(pk=attrs["cooler_id"], is_subscription_active=True).first()
        if cooler is None:
            raise serializers.ValidationError({"cooler_id": "Choose a valid cooler workspace."})
        attrs["cooler"] = cooler
        if attrs.get("phone_number"):
            attrs["phone_number"] = normalize_msisdn(attrs["phone_number"])
        return attrs


class WorkspaceSetupSerializer(serializers.Serializer):
    cooler_id = serializers.IntegerField()
    phone_number = serializers.CharField(max_length=15, required=False, allow_blank=True)
    account_type = serializers.ChoiceField(
        choices=SELF_SERVE_ROLES, required=False, default=Membership.Role.FARMER
    )


class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()


class CoolerAdminCreateSerializer(serializers.Serializer):
    """Body for the superuser-only cooler super admin endpoint."""

    email = serializers.EmailField()
    cooler_id = serializers.IntegerField()
    full_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    phone_number = serializers.CharField(
        max_length=15, required=False, allow_blank=True, default=""
    )
    password = serializers.CharField(
        write_only=True, min_length=8, required=False, allow_blank=True
    )

    def validate_email(self, value):
        return value.strip().lower()

    def validate_password(self, value):
        ## Optional (only set for fresh accounts), but never weak.
        if value:
            validate_password(value)
        return value

    def validate_cooler_id(self, value):
        if not Cooler.objects.filter(pk=value).exists():
            raise serializers.ValidationError("No cooler uses that id.")
        return value


class PasswordResetConfirmSerializer(serializers.Serializer):
    password = serializers.CharField(
        write_only=True, min_length=8, validators=[validate_password]
    )
    password_confirmation = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        _check_password_pair(attrs)
        return attrs
