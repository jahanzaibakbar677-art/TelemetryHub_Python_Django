import logging

from celery import shared_task
from django.db.models import Avg, Count, Max, Min
from django.utils import timezone

from apps.telemetry.models import DeviceHourlySummary, TelemetryReading

from .models import Alert, AlertRule

logger = logging.getLogger("telemetryhub")


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=5, acks_late=True)
def calculate_periodic_summaries(self):
    """Rolls up the previous hour's readings per (device, metric) into
    DeviceHourlySummary rows. Idempotent: re-running for the same hour
    upserts rather than duplicating, via update_or_create.
    """
    now = timezone.now()
    bucket_start = now.replace(minute=0, second=0, microsecond=0) - timezone.timedelta(hours=1)
    bucket_end = bucket_start + timezone.timedelta(hours=1)

    rows = (
        TelemetryReading.objects.filter(recorded_at__gte=bucket_start, recorded_at__lt=bucket_end)
        .values("device_id", "metric_type")
        .annotate(count=Count("id"), avg_value=Avg("value"), min_value=Min("value"), max_value=Max("value"))
    )

    written = 0
    for row in rows:
        DeviceHourlySummary.objects.update_or_create(
            device_id=row["device_id"],
            metric_type=row["metric_type"],
            bucket_start=bucket_start,
            defaults={
                "count": row["count"],
                "avg_value": row["avg_value"],
                "min_value": row["min_value"],
                "max_value": row["max_value"],
            },
        )
        written += 1

    logger.info("hourly_summaries_calculated", extra={"bucket_start": bucket_start.isoformat(), "rows": written})
    return {"bucket_start": bucket_start.isoformat(), "rows_written": written}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=5, acks_late=True)
def generate_alert_notifications(self, since_minutes: int = 5):
    """Checks recent readings against active AlertRules and creates Alert
    rows for breaches that don't already have an alert for that exact
    reading (dedup via (rule, recorded_at, reading_value)).
    """
    cutoff = timezone.now() - timezone.timedelta(minutes=since_minutes)
    active_rules = AlertRule.objects.filter(is_active=True).select_related("device")

    created = 0
    for rule in active_rules:
        recent_readings = TelemetryReading.objects.filter(
            device_id=rule.device_id, metric_type=rule.metric_type, recorded_at__gte=cutoff
        )
        for reading in recent_readings.iterator():
            if not rule.breached_by(reading.value):
                continue
            _, was_created = Alert.objects.get_or_create(
                rule=rule,
                recorded_at=reading.recorded_at,
                reading_value=reading.value,
            )
            if was_created:
                created += 1
                logger.warning(
                    "alert_triggered",
                    extra={
                        "device_id": rule.device_id,
                        "metric_type": rule.metric_type,
                        "value": reading.value,
                        "threshold": rule.threshold,
                    },
                )

    return {"alerts_created": created}
