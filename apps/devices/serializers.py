from rest_framework import serializers

from .models import Device, DeviceAPIKey, Project


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ("id", "name", "created_at")
        read_only_fields = ("id", "created_at")


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = (
            "id",
            "name",
            "device_type",
            "location",
            "metadata",
            "project",
            "status",
            "expected_report_interval_seconds",
            "last_seen_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "status", "last_seen_at", "created_at", "updated_at")

    def validate_project(self, project):
        request = self.context["request"]
        if project is not None and project.owner_id != request.user.id:
            raise serializers.ValidationError("You do not own this project.")
        return project


class DeviceAPIKeyIssuedSerializer(serializers.ModelSerializer):
    """Shown exactly once, at issuance, including the raw (unhashed) key."""

    raw_key = serializers.CharField(read_only=True)

    class Meta:
        model = DeviceAPIKey
        fields = ("id", "key_prefix", "raw_key", "created_at")
        read_only_fields = fields


class DeviceAPIKeySerializer(serializers.ModelSerializer):
    """Used for listing existing keys — never exposes the raw or hashed secret."""

    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = DeviceAPIKey
        fields = ("id", "key_prefix", "is_active", "created_at", "revoked_at")
        read_only_fields = fields
