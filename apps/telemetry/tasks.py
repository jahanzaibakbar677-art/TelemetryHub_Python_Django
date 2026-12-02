import logging

from celery import shared_task
from django.core.cache import cache

from apps.devices.models import Device

from .services import ingest_readings

logger = logging.getLogger("telemetryhub")


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=120,
    max_retries=5,
    acks_late=True,
)
def process_telemetry_batch(self, device_id: int, readings: list[dict], dedup_token: str | None = None):
    """Asynchronously ingests a large telemetry batch.

    `dedup_token` (typically a hash of the request body) is used with a
    short-lived cache lock so that a task retried after a transient failure,
    or redelivered after a worker crash (acks_late=True), never double-processes
    the same batch -- the actual row-level idempotency in `ingest_readings`
    already protects against duplicate rows, but this avoids redundant work
    and log noise on retry.
    """
    if dedup_token:
        lock_key = f"telemetry:batch-lock:{dedup_token}"
        if not cache.add(lock_key, "1", timeout=600):
            logger.info("telemetry_batch_skipped_duplicate", extra={"dedup_token": dedup_token})
            return {"skipped": True, "reason": "duplicate_task"}

    try:
        device = Device.objects.get(pk=device_id)
    except Device.DoesNotExist:
        logger.error("telemetry_batch_device_missing", extra={"device_id": device_id})
        return {"skipped": True, "reason": "device_not_found"}

    # Deserialize datetimes which arrive as ISO strings over the Celery
    # (JSON) transport.
    from django.utils.dateparse import parse_datetime

    normalized = []
    for reading in readings:
        reading = dict(reading)
        if isinstance(reading.get("recorded_at"), str):
            reading["recorded_at"] = parse_datetime(reading["recorded_at"])
        normalized.append(reading)

    result = ingest_readings(device, normalized)
    return {
        "accepted": result.accepted,
        "duplicates": result.duplicates,
        "total_submitted": result.total_submitted,
    }
