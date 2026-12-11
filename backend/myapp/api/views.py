"""
REST API views mounted at /api/v1/.

Auth
    POST   /api/v1/auth/token/                      Email + password -> identity + token
    GET    /api/v1/auth/me/                         Current identity
    GET    /api/v1/auth/session-token/              Session cookie -> API token
    POST   /api/v1/auth/register/                   Self-service signup
    GET    /api/v1/auth/registration-options/       Coolers open for signup
    POST   /api/v1/auth/workspace-setup/            Join a cooler workspace
    POST   /api/v1/auth/approve-clerk/              Manager promotes a member
    POST   /api/v1/auth/password-reset/             Request reset email
    POST   /api/v1/auth/password-reset/confirm/…/   Confirm new password
    POST   /api/v1/auth/logout/                     Revoke API token

Superuser only (a genuine is_superuser — staff does not qualify)
    GET    /api/v1/admin/cooler-admins/             Every cooler super admin
    POST   /api/v1/admin/cooler-admins/             Grant COOLER_ADMIN in one cooler
    DELETE /api/v1/admin/cooler-admins/<id>/        Revoke the grant

Business (cooler-scoped via X-Cooler-ID)
    GET/POST /dashboard/, /farmers/, /intake/, /store-credit/,
    /statements/ (+ detail, mark-paid, pdf), /cooler/rates/,
    /farmer/portal/, /payments/ (+ stk-push, status)
"""

import calendar
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .. import services
from ..daraja import DarajaClient, DarajaError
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
)
from .permissions import (
    FARMER_CLERK,
    MANAGER_CLERK,
    HasRole,
    IsCoolerMember,
    IsSuperUser,
    IsWriteRole,
)
from .serializers import (
    CoolerAdminCreateSerializer,
    CoolerSerializer,
    DailyMilkRateSerializer,
    FarmerCreateSerializer,
    FarmerSerializer,
    FarmerSummarySerializer,
    IntakeCreateSerializer,
    MilkIntakeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
    PaymentListSerializer,
    PaymentStatusSerializer,
    RegisterSerializer,
    STKPushSerializer,
    StatementDetailSerializer,
    StatementListSerializer,
    StoreCreditCreateSerializer,
    StoreCreditSerializer,
    WorkspaceSetupSerializer,
    identity_payload,
)


def _issue_token(user) -> str:
    token, _ = Token.objects.get_or_create(user=user)
    return token.key


def _require_cooler(request):
    """Return the active tenant workspace or raise 404."""
    cooler = getattr(request, "cooler", None)
    if cooler is None:
        raise Http404("No cooler workspace is active for this account.")
    return cooler


def _identity_response(user, request, token_key=None, http_status=status.HTTP_200_OK):
    ## Plain dicts so nested coolers serialize cleanly.
    return Response(identity_payload(user, token_key=token_key, request=request), status=http_status)


def _next_member_number(cooler) -> str:
    """Allocation lives in services so the API and allauth signup agree."""
    return services.next_member_number(cooler)


def _attach_membership(user, cooler, role, phone=""):
    """Create membership and, for farmers, the linked profile."""
    return services.attach_membership(user, cooler, role, phone=phone)


## Auth


class ObtainToken(APIView):
    """POST {email, password} -> identity + API token."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        email = (request.data.get("email") or "").strip()
        password = request.data.get("password") or ""
        user = authenticate(request, username=email, password=password)
        if user is None:
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return _identity_response(user, request, token_key=_issue_token(user))


class CurrentUser(APIView):
    """GET /api/v1/auth/me/ — identity for the bearer token."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return _identity_response(request.user, request, token_key=_issue_token(request.user))


class SessionToken(APIView):
    """
    GET /api/v1/auth/session-token/
    Exchange an authenticated Django session (e.g. Google allauth) for an API token.
    Anonymous callers get 401 so the SPA can show the login screen.
    """

    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]

    def get(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return Response(
                {"detail": "Not signed in."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return _identity_response(user, request, token_key=_issue_token(user))


class RegistrationOptions(APIView):
    """GET /api/v1/auth/registration-options/ — coolers open for signup."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        coolers = Cooler.objects.filter(is_subscription_active=True).order_by("name")
        return Response(
            {
                "coolers": [
                    {"id": c.id, "name": c.name, "county": c.county}
                    for c in coolers
                ]
            }
        )


class Register(APIView):
    """POST /api/v1/auth/register/ — create account + membership."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            ## One transaction: a duplicate email must not leave an orphaned
            ## account behind that has no workspace.
            with transaction.atomic():
                user = User.objects.create_user(
                    email=data["email"],
                    password=data["password"],
                    full_name=data["full_name"],
                    phone_number=data.get("phone_number") or "",
                )
                _attach_membership(
                    user,
                    data["cooler"],
                    data["account_type"],
                    phone=data.get("phone_number") or "",
                )
        except IntegrityError:
            return Response(
                {"email": ["An account with this email already exists."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        ## The middleware expects a cooler already attached to this request.
        request.cooler = data["cooler"]
        request.membership = Membership.objects.filter(
            user=user, cooler=data["cooler"]
        ).first()
        request.role = data["account_type"]
        return _identity_response(
            user, request, token_key=_issue_token(user), http_status=status.HTTP_201_CREATED
        )


class WorkspaceSetup(APIView):
    """POST /api/v1/auth/workspace-setup/ — join a cooler (post Google signup)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = WorkspaceSetupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        cooler = get_object_or_404(Cooler, pk=data["cooler_id"], is_subscription_active=True)
        role = data.get("account_type") or Membership.Role.FARMER
        try:
            membership = _attach_membership(
                request.user, cooler, role, phone=data.get("phone_number") or ""
            )
        except IntegrityError:
            return Response(
                {"detail": "This registration could not be completed. Choose a different cooler."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.cooler = cooler
        request.membership = membership
        request.role = membership.role
        return _identity_response(request.user, request, token_key=_issue_token(request.user))


class ApproveClerk(APIView):
    """POST /api/v1/auth/approve-clerk/ {email} — manager grants CLERK role."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not (request.user.is_staff or request.user.is_superuser):
            if request.role not in (
                Membership.Role.MANAGER,
                Membership.Role.COOLER_ADMIN,
            ):
                return Response(
                    {"detail": "Only a manager can approve clerk access."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        cooler = _require_cooler(request)
        email = (request.data.get("email") or "").strip().lower()
        if not email:
            return Response(
                {"email": ["Enter the account email."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            return Response(
                {"email": ["No account uses that email. Ask them to register first."]},
                status=status.HTTP_404_NOT_FOUND,
            )
        membership = Membership.objects.filter(user=user, cooler=cooler, is_active=True).first()
        if membership is None:
            return Response(
                {"email": ["That account is not a member of this cooperative."]},
                status=status.HTTP_404_NOT_FOUND,
            )
        membership.role = Membership.Role.CLERK
        membership.save(update_fields=["role"])
        return Response(
            {"detail": f"{user.email} can now record intakes for this workspace."}
        )


## Superuser administration (coolers + cooler super admins)


class CoolerAdminList(APIView):
    """
    GET  /api/v1/admin/cooler-admins/      All cooler super admins (cross-cooler).
    POST /api/v1/admin/cooler-admins/      Grant COOLER_ADMIN in exactly one cooler.

    Restricted to a genuine Django superuser — ``is_staff`` is not enough —
    so a cooler super admin can never mint another one, nor reach a second
    cooler through this endpoint.
    """

    permission_classes = [IsAuthenticated, IsSuperUser]

    def get(self, request):
        rows = (
            Membership.objects.filter(
                role=Membership.Role.COOLER_ADMIN, is_active=True
            )
            .select_related("user", "cooler")
            .order_by("cooler__name", "user__email")
        )
        return Response(
            [
                {
                    "id": m.id,
                    "email": m.user.email,
                    "full_name": m.user.full_name or "",
                    "is_active_user": m.user.is_active,
                    "created_at": m.created_at,
                    "cooler": CoolerSerializer(m.cooler).data,
                }
                for m in rows
            ]
        )

    def post(self, request):
        serializer = CoolerAdminCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        cooler = get_object_or_404(Cooler, pk=data["cooler_id"])

        with transaction.atomic():
            user = User.objects.filter(email__iexact=data["email"]).first()
            created = user is None
            if created:
                user = User.objects.create_user(
                    email=data["email"],
                    full_name=data.get("full_name") or "",
                    phone_number=data.get("phone_number") or "",
                )
                if data.get("password"):
                    user.set_password(data["password"])
                    user.save(update_fields=["password"])
            else:
                ## Never silently reset an existing account's password.
                changed = []
                if not user.is_active:
                    user.is_active = True
                    changed.append("is_active")
                if not user.full_name and data.get("full_name"):
                    user.full_name = data["full_name"]
                    changed.append("full_name")
                if data.get("password") and not user.has_usable_password():
                    user.set_password(data["password"])
                    changed.append("password")
                if changed:
                    user.save(update_fields=changed)

            membership, membership_created = Membership.objects.get_or_create(
                user=user,
                cooler=cooler,
                defaults={
                    "role": Membership.Role.COOLER_ADMIN,
                    "is_active": True,
                },
            )
            if not membership_created and (
                membership.role != Membership.Role.COOLER_ADMIN
                or not membership.is_active
            ):
                membership.role = Membership.Role.COOLER_ADMIN
                membership.is_active = True
                membership.save(update_fields=["role", "is_active"])

        return Response(
            {
                "id": membership.id,
                "email": user.email,
                "full_name": user.full_name or "",
                "role": membership.role,
                "cooler": CoolerSerializer(cooler).data,
                "created": created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class CoolerAdminDetail(APIView):
    """DELETE /api/v1/admin/cooler-admins/<id>/ — revoke (deactivate) the grant."""

    permission_classes = [IsAuthenticated, IsSuperUser]

    def delete(self, request, pk):
        membership = get_object_or_404(
            Membership, pk=pk, role=Membership.Role.COOLER_ADMIN
        )
        membership.is_active = False
        membership.save(update_fields=["is_active"])
        return Response(
            {"detail": f"{membership.user.email} no longer administers "
                       f"{membership.cooler.name}."}
        )


class PasswordReset(APIView):
    """POST /api/v1/auth/password-reset/ {email} — always 200 (no enumeration)."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth-strict"

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is not None:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            frontend = getattr(settings, "FRONTEND_ORIGIN", "") or "http://localhost:5173"
            link = f"{frontend}/password-reset/confirm/{uid}/{token}/"
            send_mail(
                "Reset your MaziwaLog password",
                f"Use this link to choose a new password:\n\n{link}\n\n"
                "If you did not request this, you can ignore this email.",
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=True,
            )
        return Response(
            {"detail": "If that email has an account, a reset link has been sent."}
        )


class PasswordResetConfirm(APIView):
    """POST /api/v1/auth/password-reset/confirm/<uid>/<token>/ {password}."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request, uid, token):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=user_id, is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response(
                {"detail": "This reset link is invalid or has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not default_token_generator.check_token(user, token):
            return Response(
                {"detail": "This reset link is invalid or has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        ## Resetting a password revokes every token, so an attacker holding an
        ## old one is evicted too.
        Token.objects.filter(user=user).delete()
        return Response({"detail": "Password updated. You can sign in now."})


class Logout(APIView):
    """POST /api/v1/auth/logout/ — revoke the presented API token."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


## Dashboard


class Dashboard(APIView):
    """GET /api/v1/dashboard/ — manager home stats + today's sheet."""

    permission_classes = [IsCoolerMember]

    def get(self, request):
        from django.db.models import Sum

        cooler = _require_cooler(request)
        today = timezone.localdate()
        stats = services.cooler_dashboard_stats(cooler)
        rejected_today = (
            MilkIntake.objects.filter(cooler=cooler, collection_date=today).aggregate(
                total=Sum("rejected_litres")
            )["total"]
            or Decimal("0.00")
        )
        recent = MilkIntake.objects.filter(cooler=cooler).select_related("farmer")[:12]
        return Response(
            {
                "today": today.isoformat(),
                "stats": {
                    "litres_today": stats["litres_today"],
                    "rejected_today": rejected_today,
                    "gross_month": stats["gross_month"],
                    "litres_month": stats["litres_month"],
                    "shop_balance": stats["credit_outstanding"],
                    "farmers": stats["farmers"],
                    "rate": stats["rate"],
                    "credit_month": stats["credit_month"],
                },
                "recent_intakes": MilkIntakeSerializer(recent, many=True).data,
            }
        )


## Farmers


class FarmerListCreate(APIView):
    """
    GET /api/v1/farmers/
      - no ``page``: plain array (dropdown pickers)
      - ``page``/``search``: {total, active_total, count, page, next, previous, results}
    POST /api/v1/farmers/
    """

    permission_classes = [IsWriteRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        qs = Farmer.objects.filter(cooler=cooler).order_by("full_name")
        search = (request.query_params.get("search") or "").strip()
        if search:
            from django.db.models import Q

            qs = qs.filter(
                Q(full_name__icontains=search)
                | Q(member_number__icontains=search)
                | Q(phone_number__icontains=search)
            )

        if "page" not in request.query_params:
            return Response(FarmerSerializer(qs, many=True).data)

        from rest_framework.pagination import PageNumberPagination

        paginator = PageNumberPagination()
        paginator.page_size = 25
        page = paginator.paginate_queryset(qs, request)
        return Response(
            {
                "total": Farmer.objects.filter(cooler=cooler).count(),
                "active_total": Farmer.objects.filter(cooler=cooler, is_active=True).count(),
                "count": qs.count(),
                "page": paginator.page.number if paginator.page else 1,
                "next": paginator.get_next_link(),
                "previous": paginator.get_previous_link(),
                "results": FarmerSerializer(page, many=True).data,
            }
        )

    def post(self, request):
        cooler = _require_cooler(request)
        serializer = FarmerCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        member_number = (data.get("member_number") or "").strip()
        if not member_number:
            member_number = _next_member_number(cooler)
        if Farmer.objects.filter(cooler=cooler, member_number=member_number).exists():
            return Response(
                {"member_number": ["This member number is already registered in this cooler."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        farmer = Farmer.objects.create(
            cooler=cooler,
            member_number=member_number,
            full_name=data["full_name"],
            phone_number=data["phone_number"],
            national_id=data.get("national_id") or "",
            is_active=data.get("is_active", True),
        )
        return Response(FarmerSerializer(farmer).data, status=status.HTTP_201_CREATED)


## Intake


class IntakeListCreate(APIView):
    """GET lists the workspace ledger, POST records a delivery (Clerk, Manager)."""

    permission_classes = [HasRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        qs = MilkIntake.objects.filter(cooler=cooler).select_related(
            "farmer", "recorded_by"
        )
        collection_date = request.query_params.get("date")
        if collection_date:
            qs = qs.filter(collection_date=collection_date)
        session = request.query_params.get("session")
        if session:
            qs = qs.filter(session=session)
        serializer = MilkIntakeSerializer(qs[:200], many=True)
        return Response(serializer.data)

    def post(self, request):
        cooler = _require_cooler(request)
        serializer = IntakeCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        farmer = get_object_or_404(
            Farmer, cooler=cooler, member_number=data["member_number"], is_active=True
        )
        intake = MilkIntake(
            cooler=cooler,
            farmer=farmer,
            collection_date=data.get("collection_date") or timezone.localdate(),
            session=data["session"],
            accepted_litres=data["accepted_litres"],
            rejected_litres=data.get("rejected_litres") or Decimal("0.00"),
            rejection_reason=(data.get("rejection_reason") or "").strip(),
            recorded_by=request.user,
        )
        try:
            intake.full_clean()
            intake.save()
        except IntegrityError:
            return Response(
                {"detail": ["An entry already exists for this farmer, date and session."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            MilkIntakeSerializer(intake).data, status=status.HTTP_201_CREATED
        )


## Store credit


class StoreCreditListCreate(APIView):
    """GET/POST /api/v1/store-credit/ — agrovet credit ledger."""

    permission_classes = [IsWriteRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        qs = StoreCreditTransaction.objects.filter(cooler=cooler).select_related("farmer")[:200]
        txns = StoreCreditSerializer(qs, many=True).data
        total = sum((Decimal(str(row["total_amount_kes"])) for row in txns), Decimal("0.00"))
        return Response({"total_kes": str(total), "transactions": txns})

    def post(self, request):
        cooler = _require_cooler(request)
        serializer = StoreCreditCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        farmer = get_object_or_404(
            Farmer, cooler=cooler, member_number=data["member_number"], is_active=True
        )
        txn = StoreCreditTransaction(
            cooler=cooler,
            farmer=farmer,
            item_name=data["item_name"],
            quantity=data["quantity"],
            unit_price_kes=data["unit_price_kes"],
            recorded_by=request.user,
            transaction_date=data.get("transaction_date") or timezone.localdate(),
        )
        txn.save()
        return Response(StoreCreditSerializer(txn).data, status=status.HTTP_201_CREATED)


## Statements


class StatementListCreate(APIView):
    """GET month ledger + totals; POST generates statements for the month."""

    permission_classes = [IsWriteRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        today = timezone.localdate()
        try:
            year = int(request.query_params.get("year", today.year))
            month = int(request.query_params.get("month", today.month))
        except (TypeError, ValueError):
            return Response(
                {"detail": "Choose a valid year and month."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qs = MonthlyStatement.objects.filter(
            cooler=cooler, year=year, month=month
        ).select_related("farmer").order_by("farmer__full_name")
        rows = StatementListSerializer(qs, many=True).data
        totals = {
            "litres": sum(Decimal(str(r["total_accepted_litres"])) for r in rows),
            "gross": sum(Decimal(str(r["gross_earnings_kes"])) for r in rows),
            "credit": sum(Decimal(str(r["store_credit_deducted_kes"])) for r in rows),
            "net": sum(Decimal(str(r["net_payout_kes"])) for r in rows),
        }
        prior_open = False
        if month == 1:
            prior_year, prior_month = year - 1, 12
        else:
            prior_year, prior_month = year, month - 1
        prior_open = (
            MonthlyStatement.objects.filter(
                cooler=cooler,
                year=prior_year,
                month=prior_month,
                payout_status=MonthlyStatement.PayoutStatus.PENDING,
            ).exists()
            and (prior_year, prior_month) < (today.year, today.month)
        )
        return Response(
            {
                ## The preview prints this as the statement masthead.
                "cooler": CoolerSerializer(cooler).data,
                "totals": {
                    "litres": str(totals["litres"]),
                    "gross": str(totals["gross"]),
                    "credit": str(totals["credit"]),
                    "net": str(totals["net"]),
                },
                "prior_month_open": prior_open,
                "statements": rows,
                "year": year,
                "month": month,
                "month_name": calendar.month_name[month],
            }
        )

    def post(self, request):
        cooler = _require_cooler(request)
        today = timezone.localdate()
        try:
            year = int(request.data.get("year", today.year))
            month = int(request.data.get("month", today.month))
        except (TypeError, ValueError):
            return Response(
                {"detail": "Choose a valid year and month."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        count = services.generate_cooler_statements(cooler, year, month)
        qs = MonthlyStatement.objects.filter(
            cooler=cooler, year=year, month=month
        ).select_related("farmer").order_by("farmer__full_name")
        rows = StatementListSerializer(qs, many=True).data
        totals = {
            "litres": sum(Decimal(str(r["total_accepted_litres"])) for r in rows),
            "gross": sum(Decimal(str(r["gross_earnings_kes"])) for r in rows),
            "credit": sum(Decimal(str(r["store_credit_deducted_kes"])) for r in rows),
            "net": sum(Decimal(str(r["net_payout_kes"])) for r in rows),
        }
        return Response(
            {
                "generated": count,
                "totals": {
                    "litres": str(totals["litres"]),
                    "gross": str(totals["gross"]),
                    "credit": str(totals["credit"]),
                    "net": str(totals["net"]),
                },
                "prior_month_open": False,
                "statements": rows,
                "year": year,
                "month": month,
                "month_name": calendar.month_name[month],
            }
        )


class StatementDetail(APIView):
    """GET /api/v1/statements/<id>/detail/ — print preview payload."""

    permission_classes = [IsCoolerMember]

    def get(self, request, pk):
        cooler = _require_cooler(request)
        statement = get_object_or_404(
            MonthlyStatement.objects.select_related("farmer", "cooler"),
            pk=pk,
            cooler=cooler,
        )
        return Response(StatementDetailSerializer(statement).data)


class StatementMarkPaid(APIView):
    """POST /api/v1/statements/<id>/mark-paid/ {receipt}."""

    permission_classes = [HasRole]
    allowed_roles = MANAGER_CLERK

    def post(self, request, pk):
        cooler = _require_cooler(request)
        statement = get_object_or_404(MonthlyStatement, pk=pk, cooler=cooler)
        receipt = (request.data.get("receipt") or "").strip()
        if not receipt:
            return Response(
                {"receipt": ["Enter the M-Pesa receipt code from the co-op till."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if (
            MonthlyStatement.objects.filter(coop_mpesa_payout_receipt=receipt)
            .exclude(pk=statement.pk)
            .exists()
        ):
            return Response(
                {"receipt": ["That M-Pesa receipt code is already recorded."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        statement.coop_mpesa_payout_receipt = receipt
        statement.payout_status = MonthlyStatement.PayoutStatus.PAID
        statement.save(
            update_fields=["coop_mpesa_payout_receipt", "payout_status", "generated_at"]
        )
        return Response(StatementListSerializer(statement).data)


class StatementPdf(APIView):
    """GET /api/v1/statements/<id>/pdf/ — downloadable PDF."""

    permission_classes = [IsCoolerMember]

    def get(self, request, pk):
        from ..pdf import render_statement_pdf

        cooler = _require_cooler(request)
        statement = get_object_or_404(
            MonthlyStatement.objects.select_related("farmer", "cooler"),
            pk=pk,
            cooler=cooler,
        )
        payload = render_statement_pdf(statement)
        filename = (
            f"statement-{statement.farmer.member_number}-"
            f"{statement.year}-{statement.month:02d}.pdf"
        )
        response = HttpResponse(payload, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class FarmerSummary(APIView):
    """GET /api/v1/farmers/<member_no>/summary/ - litres, debt & net balance."""

    permission_classes = [IsCoolerMember]

    def get(self, request, member_no):
        cooler = _require_cooler(request)
        farmer = get_object_or_404(
            Farmer, cooler=cooler, member_number=member_no, is_active=True
        )
        today = timezone.localdate()
        summary = services.farmer_summary(farmer, today.year, today.month)
        return Response(FarmerSummarySerializer(summary).data)


## Cooler rates


class CoolerRates(APIView):
    """GET/POST /api/v1/cooler/rates/ — milk price schedule."""

    permission_classes = [IsWriteRole]
    allowed_roles = MANAGER_CLERK

    def get(self, request):
        cooler = _require_cooler(request)
        rates = DailyMilkRate.objects.filter(cooler=cooler).order_by("-effective_date")[:24]
        return Response(
            {
                "cooler": {
                    "id": cooler.id,
                    "name": cooler.name,
                    "county": cooler.county,
                    "till_or_paybill": cooler.till_or_paybill,
                    "account_prefix": cooler.account_prefix,
                },
                "current_rate": str(DailyMilkRate.rate_for(cooler)),
                "rates": DailyMilkRateSerializer(rates, many=True).data,
            }
        )

    def post(self, request):
        cooler = _require_cooler(request)
        effective_date = request.data.get("effective_date")
        rate = request.data.get("rate_per_litre_kes")
        if rate is None:
            return Response(
                {"rate_per_litre_kes": ["This field is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            rate_value = Decimal(str(rate))
            effective = (
                date.fromisoformat(effective_date) if effective_date else timezone.localdate()
            )
        except Exception:
            return Response(
                {"detail": "Provide a valid rate and effective date."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj, _ = DailyMilkRate.objects.update_or_create(
            cooler=cooler,
            effective_date=effective,
            defaults={"rate_per_litre_kes": rate_value},
        )
        return Response(
            DailyMilkRateSerializer(obj).data, status=status.HTTP_201_CREATED
        )


## Farmer portal


class FarmerPortal(APIView):
    """GET /api/v1/farmer/portal/ — self-service milk / credit / statements."""

    permission_classes = [IsCoolerMember]

    def get(self, request):
        cooler = _require_cooler(request)
        farmer = getattr(request.user, "farmer_profile", None)
        if farmer is None or farmer.cooler_id != cooler.id:
            if request.user.is_staff or request.user.is_superuser:
                return Response(
                    {
                        "farmer": {
                            "member_number": "",
                            "phone_number": "",
                            "cooler_name": cooler.name if cooler else "",
                        },
                        "summary": {},
                        "intakes": [],
                        "statements": [],
                        "credits": [],
                    }
                )
            return Response(
                {"detail": "Your account is not linked to a farmer profile."},
                status=status.HTTP_403_FORBIDDEN,
            )
        today = timezone.localdate()
        summary = services.farmer_summary(farmer, today.year, today.month)
        intakes = MilkIntake.objects.filter(farmer=farmer)[:15]
        credits = StoreCreditTransaction.objects.filter(farmer=farmer)[:15]
        statements = MonthlyStatement.objects.filter(farmer=farmer)[:12]
        return Response(
            {
                "farmer": {
                    "member_number": farmer.member_number,
                    "phone_number": farmer.phone_number,
                    "full_name": farmer.full_name,
                    "cooler_name": cooler.name if cooler else "",
                },
                "summary": FarmerSummarySerializer(summary).data,
                "intakes": MilkIntakeSerializer(intakes, many=True).data,
                "statements": StatementListSerializer(statements, many=True).data,
                "credits": StoreCreditSerializer(credits, many=True).data,
            }
        )


## Payments


class PaymentList(APIView):
    """GET /api/v1/payments/ — M-Pesa history for the active cooler."""

    permission_classes = [IsCoolerMember]

    def get(self, request):
        cooler = _require_cooler(request)
        qs = MpesaTransaction.objects.filter(cooler=cooler).select_related("farmer")[:100]
        return Response(PaymentListSerializer(qs, many=True).data)


class StkPush(APIView):
    """POST /api/v1/payments/stk-push/ - initiate Daraja STK Push (Farmer, Clerk)."""

    permission_classes = [HasRole]
    allowed_roles = FARMER_CLERK

    def post(self, request):
        cooler = _require_cooler(request)
        serializer = STKPushSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        farmer = None
        member_number = data.get("member_number") or ""
        if member_number:
            farmer = get_object_or_404(
                Farmer, cooler=cooler, member_number=member_number, is_active=True
            )
        elif request.role == Membership.Role.FARMER:
            farmer = getattr(request.user, "farmer_profile", None)

        if request.role == Membership.Role.FARMER and farmer is None:
            return Response(
                {"detail": "Your account is not linked to a farmer profile."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            txn = services.initiate_stk_push(
                cooler=cooler,
                farmer=farmer,
                phone=data["phone"],
                amount=data["amount"],
                purpose=MpesaTransaction.Purpose.STORE_DEBT,
                user=request.user,
            )
        except DarajaError as exc:
            return Response(
                {"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY
            )
        return Response(
            {
                "checkout_request_id": txn.checkout_request_id,
                "merchant_request_id": txn.merchant_request_id,
                "status": txn.status,
                "amount_kes": str(txn.amount_kes),
                "account_reference": txn.account_reference,
            },
            status=status.HTTP_201_CREATED,
        )


class PaymentStatus(APIView):
    """GET /api/v1/payments/status/<checkout_id>/ - poll until the callback lands."""

    permission_classes = [IsCoolerMember]

    def get(self, request, checkout_id):
        cooler = _require_cooler(request)
        txn = get_object_or_404(
            MpesaTransaction, checkout_request_id=checkout_id, cooler=cooler
        )

        if txn.status == MpesaTransaction.Status.PENDING:
            ## 15s cooldown: each poll costs a synchronous Daraja round trip,
            ## which is rate-limited and would otherwise pin a worker.
            cooldown_key = f"stk-poll:{txn.checkout_request_id}"
            if not cache.get(cooldown_key):
                try:
                    result = DarajaClient().query_stk_status(txn.checkout_request_id)
                    cache.set(cooldown_key, True, 15)
                except DarajaError:
                    result = None
                    cache.set(cooldown_key, True, 5)
            else:
                result = None
            if result and result.get("ResultCode") is not None:
                code = int(result["ResultCode"])
                txn.result_code = code
                txn.result_desc = result.get("ResultDesc", "")
                txn.status = (
                    MpesaTransaction.Status.SUCCESS
                    if code == 0
                    else MpesaTransaction.Status.FAILED
                )
                txn.save(
                    update_fields=["result_code", "result_desc", "status", "updated_at"]
                )

        return Response(PaymentStatusSerializer(txn).data)
