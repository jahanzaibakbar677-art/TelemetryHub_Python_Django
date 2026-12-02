import logging

from celery import shared_task

from apps.devices.models import Device, DeviceStatus

from .models import DeviceHealthEvent
from .services import compute_health_state

logger = logging.getLogger("telemetryhub")

# In-memory-per-worker last-known-state cache is not safe across multiple
# workers, so state transitions are detected by comparing against the most
# recent DeviceHealthEvent row (or the device's own `status` field as a
# fallback for devices with no event history yet).


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=5, acks_late=True)
def detect_inactive_devices(self):
    """Recomputes health state for every active (non-deactivated) device and
    logs a DeviceHealthEvent whenever the state changed since the last check.
    Also flips Device.status to 'inactive' when appropriate, so other parts
    of the system (device list, dashboards) reflect it immediately.
    """
    transitions = 0
    devices = Device.objects.exclude(status=DeviceStatus.DEACTIVATED)

    for device in devices.iterator():
        new_state = compute_health_state(device)
        last_event = device.health_events.first()
        previous_state = last_event.new_state if last_event else "unknown"

        if new_state != previous_state:
            DeviceHealthEvent.objects.create(
                device=device,
                previous_state=previous_state,
                new_state=new_state,
                detail=f"Recomputed by detect_inactive_devices (last_seen_at={device.last_seen_at}).",
            )
            transitions += 1

            if new_state == "inactive" and device.status == DeviceStatus.ACTIVE:
                device.status = DeviceStatus.INACTIVE
                device.save(update_fields=["status"])
            elif new_state in ("healthy", "degraded") and device.status == DeviceStatus.INACTIVE:
                device.status = DeviceStatus.ACTIVE
                device.save(update_fields=["status"])

    logger.info("device_health_scan_complete", extra={"transitions": transitions})
    return {"transitions": transitions}
