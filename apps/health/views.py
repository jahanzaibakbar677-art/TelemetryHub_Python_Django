from django.utils.dateparse import parse_datetime
from rest_framework import permissions
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.devices.models import Device

from .models import DeviceHealthEvent
from .serializers import DeviceHealthEventSerializer
from .services import device_health_summary, find_missing_intervals


def _get_accessible_device(request, device_id: int) -> Device:
    device = Device.objects.filter(pk=device_id).first()
    if device is None:
        raise ValidationError({"device_id": "Device not found."})
    if not (request.user.is_admin_role or device.owner_id == request.user.id):
        raise PermissionDenied("You do not own this device.")
    return device


class DeviceHealthView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, device_id: int):
        device = _get_accessible_device(request, device_id)
        return Response(device_health_summary(device))


class DeviceHealthSummaryListView(APIView):
    """Health summary across every device the caller can see."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        user = request.user
        qs = Device.objects.all() if user.is_admin_role else Device.objects.filter(owner=user)
        return Response([device_health_summary(d) for d in qs])


class DeviceMissingIntervalsView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, device_id: int):
        device = _get_accessible_device(request, device_id)
        start = parse_datetime(request.query_params.get("start", ""))
        end = parse_datetime(request.query_params.get("end", ""))
        if start is None or end is None:
            raise ValidationError({"start/end": "Both must be provided as ISO-8601 datetimes."})
        return Response(find_missing_intervals(device, start, end))


class DeviceHealthEventListView(ListAPIView):
    serializer_class = DeviceHealthEventSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        user = self.request.user
        qs = DeviceHealthEvent.objects.select_related("device")
        if not user.is_admin_role:
            qs = qs.filter(device__owner=user)
        device_id = self.request.query_params.get("device_id")
        if device_id:
            qs = qs.filter(device_id=device_id)
        return qs
