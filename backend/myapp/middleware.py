"""Resolves the active cooler workspace for every request.

Attaches ``request.cooler``, ``request.membership`` and ``request.role``.
Every domain query filters on ``request.cooler``; cross-tenant lookups 404.
"""

from django.http import JsonResponse

from .models import Membership

ANONYMOUS = "ANONYMOUS"
STAFF = "STAFF"
SESSION_KEY = "active_cooler_id"
COOLER_HEADER = "HTTP_X_COOLER_ID"  ## Sent by the SPA.
HEALTH_PATH = "/health/"


class ActiveCoolerMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == HEALTH_PATH:
            ## /health/ must stay database-free.
            return self.get_response(request)
        self._attach(request)
        response = self.get_response(request)
        return response

    def _attach(self, request):
        request.cooler = None
        request.membership = None
        request.role = ANONYMOUS

        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            ## DRF tokens are not sessions, so resolve the caller here —
            ## otherwise every REST endpoint would answer 403.
            user = self._token_user(request)
        if user is None or not user.is_authenticated:
            return

        memberships = Membership.objects.select_related("cooler").filter(
            user=user, is_active=True
        )

        if user.is_superuser or user.is_staff:
            request.role = STAFF
            cooler = self._requested_cooler(request)
            if cooler is None and memberships:
                cooler = memberships.first().cooler
            if cooler is None:
                from .models import Cooler

                cooler = Cooler.objects.order_by("id").first()
            request.cooler = cooler
            request.membership = memberships.filter(cooler=cooler).first()
            return

        if not memberships.exists():
            request.role = ANONYMOUS
            return

        membership = None
        requested = self._requested_cooler(request)
        if requested is not None:
            membership = memberships.filter(cooler=requested).first()

        if membership is None:
            ## Farmers get their own cooler when they belong to several.
            membership = memberships.filter(role=Membership.Role.FARMER).first()
        if membership is None:
            membership = memberships.first()

        request.membership = membership
        request.cooler = membership.cooler
        request.role = membership.role

    @staticmethod
    def _token_user(request):
        """Return the user behind an ``Authorization: Token <key>`` header."""
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.lower().startswith("token "):
            return None
        key = header.split(None, 1)[1].strip()
        if not key:
            return None
        from rest_framework.authtoken.models import Token

        token = Token.objects.select_related("user").filter(key=key).first()
        return token.user if token else None

    @staticmethod
    def _requested_cooler(request):
        """Cooler from the X-Cooler-ID header or the session key."""
        from .models import Cooler

        raw = request.META.get(COOLER_HEADER) or request.session.get(SESSION_KEY)
        if raw is None or raw == "":
            return None
        try:
            cooler_id = int(raw)
        except (TypeError, ValueError):
            return None
        return Cooler.objects.filter(pk=cooler_id).first()

    @staticmethod
    def permission_denied(request, message=None):
        """404 used for cross-tenant access attempts."""
        return JsonResponse(
            {"detail": message or "That record does not exist in this cooler workspace."},
            status=404,
        )
