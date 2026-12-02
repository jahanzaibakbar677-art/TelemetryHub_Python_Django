from django.db import models

from apps.devices.models import Device
from apps.telemetry.models import MetricType


class ComparisonOperator(models.TextChoices):
    GREATER_THAN = "gt", ">"
    LESS_THAN = "lt", "<"
    GREATER_OR_EQUAL = "gte", ">="
    LESS_OR_EQUAL = "lte", "<="


class AlertRule(models.Model):
    """A threshold rule: fire an alert when a device's metric crosses a value."""

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="alert_rules")
    metric_type = models.CharField(max_length=20, choices=MetricType.choices)
    operator = models.CharField(max_length=4, choices=ComparisonOperator.choices)
    threshold = models.FloatField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["device", "metric_type", "is_active"])]

    def is_owned_by(self, user) -> bool:
        return self.device.owner_id == user.id

    def breached_by(self, value: float) -> bool:
        ops = {
            ComparisonOperator.GREATER_THAN: value > self.threshold,
            ComparisonOperator.LESS_THAN: value < self.threshold,
            ComparisonOperator.GREATER_OR_EQUAL: value >= self.threshold,
            ComparisonOperator.LESS_OR_EQUAL: value <= self.threshold,
        }
        return ops[self.operator]

    def __str__(self) -> str:
        return f"{self.device} {self.metric_type} {self.operator} {self.threshold}"


class Alert(models.Model):
    """A fired alert instance, created when a reading breaches an AlertRule."""

    rule = models.ForeignKey(AlertRule, on_delete=models.CASCADE, related_name="alerts")
    reading_value = models.FloatField()
    recorded_at = models.DateTimeField()
    triggered_at = models.DateTimeField(auto_now_add=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["rule", "triggered_at"])]
        ordering = ["-triggered_at"]

    def is_owned_by(self, user) -> bool:
        return self.rule.device.owner_id == user.id

    def acknowledge(self):
        from django.utils import timezone

        self.acknowledged_at = timezone.now()
        self.save(update_fields=["acknowledged_at"])
