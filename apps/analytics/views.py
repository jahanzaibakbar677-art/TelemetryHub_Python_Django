from django.utils.dateparse import parse_datetime
from rest_framework import permissions, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsOwnerOrAdmin
from apps.devices.models import Device

from .models import Alert, AlertRule
from .serializers import AlertRuleSerializer, AlertSerializer
from .services import aggregate_by_bucket, compare_devices, device_summary


def _parse_dt(request, key):
    raw = request.query_params.get(key)
    if not raw:
        return None
    parsed = parse_datetime(raw)
    if parsed is None:
        raise ValidationError({key: "Must be an ISO-8601 datetime."})
    return parsed


def _assert_device_access(request, device: Device):
    if not (request.user.is_admin_role or device.owner_id == request.user.id):
        raise PermissionDenied("You do not own this device.")


class DeviceSummaryView(APIView):
    permission_classes = (permissions.IsAuthenticated,)
    throttle_scope = "analytics"

    def get(self, request, device_id: int):
        device = Device.objects.filter(pk=device_id).first()
        if device is None:
            raise ValidationError({"device_id": "Device not found."})
        _assert_device_access(request, device)
        data = device_summary(
            device_id,
            metric_type=request.query_params.get("metric_type"),
            start=_parse_dt(request, "start"),
            end=_parse_dt(request, "end"),
        )
        return Response(data)


class DeviceAggregateView(ListAPIView):
    """Aggregation by hour/day/device: ?bucket=hour|day"""

    permission_classes = (permissions.IsAuthenticated,)
    throttle_scope = "analytics"
    pagination_class = PageNumberPagination

    def get(self, request, device_id: int):
        device = Device.objects.filter(pk=device_id).first()
        if device is None:
            raise ValidationError({"device_id": "Device not found."})
        _assert_device_access(request, device)

        bucket = request.query_params.get("bucket", "hour")
        rows = list(
            aggregate_by_bucket(
                device_id,
                bucket=bucket,
                metric_type=request.query_params.get("metric_type"),
                start=_parse_dt(request, "start"),
                end=_parse_dt(request, "end"),
            )
        )
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(page if page is not None else rows)

    def get_queryset(self):  # pragma: no cover - required by ListAPIView, unused
        return []


class DeviceCompareView(APIView):
    """Compares aggregates for several devices over the same metric/window.

    `device_ids` is a comma-separated list of device IDs.
    """

    permission_classes = (permissions.IsAuthenticated,)
    throttle_scope = "analytics"

    def get(self, request):
        raw_ids = request.query_params.get("device_ids", "")
        try:
            device_ids = [int(i) for i in raw_ids.split(",") if i.strip()]
        except ValueError:
            raise ValidationError({"device_ids": "Must be a comma-separated list of integers."})
        if not device_ids:
            raise ValidationError({"device_ids": "Required."})

        metric_type = request.query_params.get("metric_type")
        if not metric_type:
            raise ValidationError({"metric_type": "Required."})

        devices = Device.objects.filter(pk__in=device_ids)
        for device in devices:
            _assert_device_access(request, device)
        if devices.count() != len(set(device_ids)):
            raise ValidationError({"device_ids": "One or more devices were not found."})

        rows = list(
            compare_devices(
                device_ids,
                metric_type,
                start=_parse_dt(request, "start"),
                end=_parse_dt(request, "end"),
            )
        )
        return Response(rows)


class AlertRuleViewSet(viewsets.ModelViewSet):
    serializer_class = AlertRuleSerializer
    permission_classes = (permissions.IsAuthenticated, IsOwnerOrAdmin)

    def get_queryset(self):
        user = self.request.user
        qs = AlertRule.objects.select_related("device")
        if user.is_admin_role:
            return qs.order_by("-created_at")
        return qs.filter(device__owner=user).order_by("-created_at")


class AlertListView(ListAPIView):
    serializer_class = AlertSerializer
    permission_classes = (permissions.IsAuthenticated,)
    throttle_scope = "analytics"

    def get_queryset(self):
        user = self.request.user
        qs = Alert.objects.select_related("rule", "rule__device")
        if not user.is_admin_role:
            qs = qs.filter(rule__device__owner=user)
        device_id = self.request.query_params.get("device_id")
        if device_id:
            qs = qs.filter(rule__device_id=device_id)
        return qs
