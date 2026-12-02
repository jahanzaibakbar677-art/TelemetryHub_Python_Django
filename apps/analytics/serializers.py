from rest_framework import serializers

from .models import Alert, AlertRule


class AlertRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlertRule
        fields = ("id", "device", "metric_type", "operator", "threshold", "is_active", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_device(self, device):
        request = self.context["request"]
        if not (request.user.is_admin_role or device.owner_id == request.user.id):
            raise serializers.ValidationError("You do not own this device.")
        return device


class AlertSerializer(serializers.ModelSerializer):
    device_id = serializers.IntegerField(source="rule.device_id", read_only=True)
    metric_type = serializers.CharField(source="rule.metric_type", read_only=True)

    class Meta:
        model = Alert
        fields = (
            "id",
            "rule",
            "device_id",
            "metric_type",
            "reading_value",
            "recorded_at",
            "triggered_at",
            "acknowledged_at",
        )
        read_only_fields = fields
