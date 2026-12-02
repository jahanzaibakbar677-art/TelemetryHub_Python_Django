import math

from django.conf import settings
from rest_framework import serializers

from .models import MetricType, TelemetryReading


class TelemetryReadingInputSerializer(serializers.Serializer):
    """Validates one reading inside an ingestion request (single or batch)."""

    metric_type = serializers.ChoiceField(choices=MetricType.choices)
    custom_metric_name = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    value = serializers.FloatField()
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    recorded_at = serializers.DateTimeField()
    idempotency_key = serializers.CharField(max_length=128)
    raw_payload = serializers.JSONField(required=False, default=dict)

    def validate(self, attrs):
        if attrs["metric_type"] == MetricType.CUSTOM and not attrs.get("custom_metric_name"):
            raise serializers.ValidationError("custom_metric_name is required when metric_type is 'custom'.")
        if math.isnan(attrs["value"]) or math.isinf(attrs["value"]):
            raise serializers.ValidationError("value must be a finite number.")
        return attrs


class TelemetryBatchIngestSerializer(serializers.Serializer):
    readings = TelemetryReadingInputSerializer(many=True)

    def validate_readings(self, value):
        if not value:
            raise serializers.ValidationError("readings must contain at least one item.")
        max_size = getattr(settings, "MAX_BATCH_INGEST_SIZE", 1000)
        if len(value) > max_size:
            raise serializers.ValidationError(f"A batch may contain at most {max_size} readings.")
        return value


class TelemetryReadingSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelemetryReading
        fields = (
            "id",
            "device",
            "metric_type",
            "custom_metric_name",
            "value",
            "unit",
            "recorded_at",
            "received_at",
            "idempotency_key",
            "raw_payload",
        )
        read_only_fields = fields
