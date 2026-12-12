"""Shared helpers every REST view builds on."""

from django.http import Http404
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response

from ..serializers import identity_payload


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
