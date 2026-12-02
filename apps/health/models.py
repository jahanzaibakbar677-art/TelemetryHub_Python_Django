from django.db import models

from apps.devices.models import Device


class HealthState(models.TextChoices):
    HEALTHY = "healthy", "Healthy"
    DEGRADED = "degraded", "Degraded"  # reporting, but missing expected intervals
    INACTIVE = "inactive", "Inactive"  # no telemetry for longer than the inactivity threshold
    UNKNOWN = "unknown", "Unknown"  # never reported


class DeviceHealthEvent(models.Model):
    """An append-only log of device health-state transitions.

    Written by the `detect_inactive_devices` Celery task whenever a
    device's computed health state changes, so a device's health history
    can be reconstructed without re-scanning raw telemetry.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="health_events")
    previous_state = models.CharField(max_length=16, choices=HealthState.choices)
    new_state = models.CharField(max_length=16, choices=HealthState.choices)
    detected_at = models.DateTimeField(auto_now_add=True)
    detail = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["device", "detected_at"])]
        ordering = ["-detected_at"]

    def __str__(self) -> str:
        return f"{self.device} {self.previous_state} -> {self.new_state}"
