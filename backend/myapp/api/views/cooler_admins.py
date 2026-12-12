"""Superuser-only administration: minting and revoking cooler super admins."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ...models import Cooler, Membership, User
from ..permissions import IsSuperUser
from ..serializers import CoolerAdminCreateSerializer, CoolerSerializer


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
