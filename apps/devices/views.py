from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.permissions import IsOwnerOrAdmin

from .models import Device, DeviceAPIKey, Project
from .serializers import (
    DeviceAPIKeyIssuedSerializer,
    DeviceAPIKeySerializer,
    DeviceSerializer,
    ProjectSerializer,
)


class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    permission_classes = (permissions.IsAuthenticated, IsOwnerOrAdmin)

    def get_queryset(self):
        user = self.request.user
        if user.is_admin_role:
            return Project.objects.all().order_by("-created_at")
        return Project.objects.filter(owner=user).order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class DeviceViewSet(viewsets.ModelViewSet):
    """Register, update, list and deactivate devices.

    Deletion is deliberately not exposed: devices are deactivated (soft
    delete) so historical telemetry remains attributable.
    """

    serializer_class = DeviceSerializer
    permission_classes = (permissions.IsAuthenticated, IsOwnerOrAdmin)
    http_method_names = ["get", "post", "patch", "put", "head", "options"]
    filterset_fields = ["status", "device_type", "project"]

    def get_queryset(self):
        user = self.request.user
        qs = Device.objects.select_related("project", "owner")
        if user.is_admin_role:
            return qs.order_by("-created_at")
        return qs.filter(owner=user).order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        device = self.get_object()
        device.deactivate()
        return Response(DeviceSerializer(device).data)

    @action(detail=True, methods=["post"], url_path="api-keys")
    def issue_api_key(self, request, pk=None):
        device = self.get_object()
        api_key, raw_key = DeviceAPIKey.issue_for(device)
        data = DeviceAPIKeyIssuedSerializer(api_key).data
        data["raw_key"] = raw_key
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="api-keys")
    def list_api_keys(self, request, pk=None):
        device = self.get_object()
        keys = device.api_keys.order_by("-created_at")
        return Response(DeviceAPIKeySerializer(keys, many=True).data)

    @action(detail=True, methods=["post"], url_path="api-keys/(?P<key_id>[^/.]+)/revoke")
    def revoke_api_key(self, request, pk=None, key_id=None):
        device = self.get_object()
        api_key = device.api_keys.filter(id=key_id).first()
        if api_key is None:
            return Response({"detail": "API key not found."}, status=status.HTTP_404_NOT_FOUND)
        api_key.revoke()
        return Response(DeviceAPIKeySerializer(api_key).data)
