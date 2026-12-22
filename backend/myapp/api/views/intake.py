"""Milk intake ledger: listing the day's sheet and recording deliveries."""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...models import Farmer, MilkIntake
from ..permissions import MANAGER_CLERK, HasRole
from ..serializers import IntakeCreateSerializer, MilkIntakeSerializer
from .base import _require_cooler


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
            ## Parse explicitly: handing a raw string to the ORM makes
            ## DateField.to_python raise an uncaught ValidationError, so
            ## `?date=garbage` was a 500 rather than a 400.
            try:
                parsed_date = date.fromisoformat(collection_date)
            except ValueError:
                return Response(
                    {"date": ["Use the YYYY-MM-DD format."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(collection_date=parsed_date)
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
