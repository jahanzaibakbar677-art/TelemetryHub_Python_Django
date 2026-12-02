import logging
from dataclasses import dataclass

from django.db import transaction

from apps.devices.models import Device

from .models import TelemetryReading

logger = logging.getLogger("telemetryhub")


@dataclass
class IngestResult:
    accepted: int
    duplicates: int
    total_submitted: int


def ingest_readings(device: Device, readings: list[dict]) -> IngestResult:
    """Bulk-inserts validated reading dicts for a device, skipping duplicates.

    Duplicates (same device + recorded_at + idempotency_key) are detected via
    the database's unique constraint rather than a pre-check query, using
    `ignore_conflicts=True` inside a transaction. This is both race-safe
    (two concurrent submissions of the same reading can't both "win" a
    pre-check and then both insert) and a single round trip for the whole
    batch.
    """
    objects = [
        TelemetryReading(
            device=device,
            metric_type=r["metric_type"],
            custom_metric_name=r.get("custom_metric_name", ""),
            value=r["value"],
            unit=r.get("unit", ""),
            recorded_at=r["recorded_at"],
            idempotency_key=r["idempotency_key"],
            raw_payload=r.get("raw_payload") or {},
        )
        for r in readings
    ]

    with transaction.atomic():
        created = TelemetryReading.objects.bulk_create(objects, ignore_conflicts=True, batch_size=500)
        device.touch_last_seen()

    # bulk_create(ignore_conflicts=True) returns the objects it attempted to
    # insert, including ones the database silently skipped as duplicates (on
    # PostgreSQL those come back without a populated pk), so we count actual
    # inserts by pk presence rather than list length.
    inserted = sum(1 for obj in created if obj.pk is not None)
    duplicates = max(0, len(readings) - inserted)

    logger.info(
        "telemetry_ingested",
        extra={
            "device_id": device.id,
            "submitted": len(readings),
            "accepted": inserted,
            "duplicates": duplicates,
        },
    )
    return IngestResult(accepted=inserted, duplicates=duplicates, total_submitted=len(readings))
