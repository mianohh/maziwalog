"""Auth endpoints: tokens, signup, workspace join, clerk approval, reset."""

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ... import services
from ...models import Cooler, Membership, User
from ..permissions import MANAGER_LEVEL, HasRole
from ..serializers import (
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
    RegisterSerializer,
    WorkspaceSetupSerializer,
)
from .base import _identity_response, _issue_token, _require_cooler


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
    """GET /api/v1/auth/me/ - identity for the bearer token."""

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
    """GET /api/v1/auth/registration-options/ - coolers open for signup."""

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
    """POST /api/v1/auth/register/ - create account + membership."""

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
                services.attach_membership(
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
    """POST /api/v1/auth/workspace-setup/ - join a cooler (post Google signup)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = WorkspaceSetupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        cooler = get_object_or_404(Cooler, pk=data["cooler_id"], is_subscription_active=True)
        role = data.get("account_type") or Membership.Role.FARMER
        try:
            membership = services.attach_membership(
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
    """POST /api/v1/auth/approve-clerk/ {email} - manager grants CLERK role."""

    permission_classes = [HasRole]
    allowed_roles = MANAGER_LEVEL

    def post(self, request):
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
        if membership.role == Membership.Role.CLERK:
            return Response(
                {"detail": f"{user.email} already records intakes for this workspace."}
            )
        if membership.role != Membership.Role.FARMER:
            ## Promotion only ever goes farmer -> clerk. Without this guard a
            ## single manager account could rewrite a COOLER_ADMIN or MANAGER
            ## down to clerk, stripping the cooperative of its own
            ## administration in one request.
            return Response(
                {
                    "email": [
                        f"{user.email} holds the {membership.get_role_display()} role; "
                        "only farmers can be promoted to clerk."
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        membership.role = Membership.Role.CLERK
        membership.save(update_fields=["role"])
        return Response(
            {"detail": f"{user.email} can now record intakes for this workspace."}
        )


class PasswordReset(APIView):
    """POST /api/v1/auth/password-reset/ {email} - always 200 (no enumeration)."""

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
        ## Confirm the change to the account owner, so a reset they did not
        ## request cannot go unnoticed.
        send_mail(
            "Your MaziwaLog password was changed",
            "Your password was changed successfully. If this was you, you can "
            "ignore this email. If not, reset your password again from the "
            "sign-in page and secure your account.",
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=True,
        )
        return Response({"detail": "Password updated. You can sign in now."})


class Logout(APIView):
    """POST /api/v1/auth/logout/ - revoke the presented API token."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        ## Flush the Django session as well. The SPA restores identity by
        ## exchanging a *live session cookie* for a fresh token
        ## (``/auth/session-token/``), so deleting only the token would sign
        ## the user straight back in on the next page load - on a shared
        ## collection-yard phone that is a real privacy failure.
        request.session.flush()
        return Response(status=status.HTTP_204_NO_CONTENT)
