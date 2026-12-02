from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_datetime
from rest_framework import permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.devices.authentication import AuthenticatedDevice
from apps.devices.models import Device

from .models import TelemetryReading
from .serializers import (
    TelemetryBatchIngestSerializer,
    TelemetryReadingInputSerializer,
    TelemetryReadingSerializer,
)
from .services import ingest_readings


def _resolve_device_from_request(request) -> Device:
    """Ingestion may be called either by the device itself (X-Device-Key) or
    by its owner/admin acting on its behalf (JWT + device id in the body)."""
    if isinstance(request.user, AuthenticatedDevice):
        return request.user.device

    device_id = request.data.get("device_id") if hasattr(request.data, "get") else None
    if device_id is None:
        raise ValidationError({"device_id": "Required when authenticating as a user rather than a device."})
    device = get_object_or_404(Device, pk=device_id)
    if not (request.user.is_admin_role or device.owner_id == request.user.id):
        raise PermissionDenied("You do not own this device.")
    return device


class TelemetryIngestView(APIView):
    """Single-reading ingestion. Accepts either device-key or user auth."""

    permission_classes = (permissions.IsAuthenticated,)
    throttle_scope = "ingest"

    def post(self, request):
        device = _resolve_device_from_request(request)
        if device.status == "deactivated":
            raise ValidationError({"device": "Device is deactivated and cannot submit telemetry."})

        serializer = TelemetryReadingInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = ingest_readings(device, [serializer.validated_data])
        return Response(
            {"accepted": result.accepted, "duplicates": result.duplicates},
            status=status.HTTP_201_CREATED if result.accepted else status.HTTP_200_OK,
        )


class TelemetryBatchIngestView(APIView):
    """Batch ingestion (up to settings.MAX_BATCH_INGEST_SIZE readings per request)."""

    permission_classes = (permissions.IsAuthenticated,)
    throttle_scope = "ingest-batch"

    def post(self, request):
        device = _resolve_device_from_request(request)
        if device.status == "deactivated":
            raise ValidationError({"device": "Device is deactivated and cannot submit telemetry."})

        serializer = TelemetryBatchIngestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = ingest_readings(device, serializer.validated_data["readings"])
        return Response(
            {
                "total_submitted": result.total_submitted,
                "accepted": result.accepted,
                "duplicates": result.duplicates,
            },
            status=status.HTTP_201_CREATED,
        )


class TelemetryReadingListView(ListAPIView):
    """Date-range queries over a device's readings, paginated."""

    serializer_class = TelemetryReadingSerializer
    permission_classes = (permissions.IsAuthenticated,)
    throttle_scope = "analytics"

    def get_queryset(self):
        user = self.request.user
        qs = TelemetryReading.objects.select_related("device")
        if not user.is_admin_role:
            qs = qs.filter(device__owner=user)

        device_id = self.request.query_params.get("device_id")
        if device_id:
            qs = qs.filter(device_id=device_id)

        metric_type = self.request.query_params.get("metric_type")
        if metric_type:
            qs = qs.filter(metric_type=metric_type)

        start = self.request.query_params.get("start")
        end = self.request.query_params.get("end")
        if start:
            parsed = parse_datetime(start)
            if parsed is None:
                raise ValidationError({"start": "Must be an ISO-8601 datetime."})
            qs = qs.filter(recorded_at__gte=parsed)
        if end:
            parsed = parse_datetime(end)
            if parsed is None:
                raise ValidationError({"end": "Must be an ISO-8601 datetime."})
            qs = qs.filter(recorded_at__lte=parsed)

        return qs
