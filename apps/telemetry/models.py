from django.db import models

from apps.devices.models import Device


class MetricType(models.TextChoices):
    TEMPERATURE = "temperature", "Temperature"
    HUMIDITY = "humidity", "Humidity"
    PRESSURE = "pressure", "Pressure"
    CUSTOM = "custom", "Custom"


class TelemetryReading(models.Model):
    """A single sensor reading.

    This table is converted into a TimescaleDB hypertable (see migration
    0002) partitioned on `recorded_at`. TimescaleDB requires the
    partitioning column to be part of every unique constraint on a
    hypertable, which is why the idempotency constraint below includes
    `recorded_at` alongside `device` and `idempotency_key` rather than
    being a bare two-column key.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="readings")
    metric_type = models.CharField(max_length=20, choices=MetricType.choices)
    custom_metric_name = models.CharField(
        max_length=60, blank=True, default="", help_text="Required when metric_type='custom'."
    )
    value = models.FloatField()
    unit = models.CharField(max_length=20, blank=True, default="")

    recorded_at = models.DateTimeField(help_text="Timestamp the device reported for this reading.")
    received_at = models.DateTimeField(auto_now_add=True)

    idempotency_key = models.CharField(
        max_length=128,
        help_text="Client-supplied key; resubmitting the same key for the same device+timestamp is a no-op.",
    )
    raw_payload = models.JSONField(blank=True, default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["device", "recorded_at", "idempotency_key"],
                name="uniq_device_time_idempotency",
            )
        ]
        indexes = [
            models.Index(fields=["device", "recorded_at"], name="telem_device_time_idx"),
            models.Index(fields=["metric_type", "recorded_at"], name="telem_metric_time_idx"),
        ]
        ordering = ["-recorded_at"]

    def __str__(self) -> str:
        return f"{self.device_id}:{self.metric_type}={self.value}@{self.recorded_at.isoformat()}"

    def is_owned_by(self, user) -> bool:
        return self.device.owner_id == user.id


class DeviceHourlySummary(models.Model):
    """Pre-computed per-device, per-hour, per-metric aggregates.

    Populated by the `calculate_periodic_summaries` Celery task so that
    historical/dashboard reads don't have to re-aggregate raw readings
    every time.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="hourly_summaries")
    metric_type = models.CharField(max_length=20, choices=MetricType.choices)
    bucket_start = models.DateTimeField(help_text="Start of the hour this summary covers (UTC).")

    count = models.PositiveIntegerField()
    avg_value = models.FloatField()
    min_value = models.FloatField()
    max_value = models.FloatField()

    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["device", "metric_type", "bucket_start"], name="uniq_device_metric_bucket")
        ]
        indexes = [models.Index(fields=["device", "bucket_start"])]
        ordering = ["-bucket_start"]
