from rest_framework import serializers

from .models import DeviceHealthEvent


class DeviceHealthEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeviceHealthEvent
        fields = ("id", "device", "previous_state", "new_state", "detected_at", "detail")
        read_only_fields = fields
