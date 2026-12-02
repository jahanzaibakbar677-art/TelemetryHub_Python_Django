from itertools import pairwise

from django.conf import settings
from django.utils import timezone

from apps.devices.models import Device, DeviceStatus
from apps.telemetry.models import TelemetryReading

from .models import HealthState


def compute_health_state(device: Device, now=None) -> str:
    now = now or timezone.now()
    if device.status == DeviceStatus.DEACTIVATED:
        return HealthState.INACTIVE
    if device.last_seen_at is None:
        return HealthState.UNKNOWN

    threshold_minutes = getattr(settings, "DEVICE_INACTIVITY_THRESHOLD_MINUTES", 15)
    inactive_cutoff = now - timezone.timedelta(minutes=threshold_minutes)
    if device.last_seen_at < inactive_cutoff:
        return HealthState.INACTIVE

    # "Degraded" = reporting, but slower than its own expected interval
    # allows (missed at least one expected reading window).
    degraded_cutoff = now - timezone.timedelta(seconds=device.expected_report_interval_seconds * 2)
    if device.last_seen_at < degraded_cutoff:
        return HealthState.DEGRADED

    return HealthState.HEALTHY


def find_missing_intervals(device: Device, start, end) -> list[dict]:
    """Returns gaps in `device`'s readings between start/end that are larger
    than twice its expected_report_interval_seconds (a reasonable signal
    that at least one expected reading was missed, allowing for jitter).
    """
    timestamps = list(
        TelemetryReading.objects.filter(device=device, recorded_at__gte=start, recorded_at__lte=end)
        .order_by("recorded_at")
        .values_list("recorded_at", flat=True)
        .distinct()
    )
    if len(timestamps) < 2:
        return []

    max_gap = timezone.timedelta(seconds=device.expected_report_interval_seconds * 2)
    gaps = []
    for previous, current in pairwise(timestamps):
        gap = current - previous
        if gap > max_gap:
            gaps.append({"from": previous, "to": current, "gap_seconds": gap.total_seconds()})
    return gaps


def device_health_summary(device: Device) -> dict:
    state = compute_health_state(device)
    return {
        "device_id": device.id,
        "device_name": device.name,
        "status": device.status,
        "health_state": state,
        "last_seen_at": device.last_seen_at,
        "expected_report_interval_seconds": device.expected_report_interval_seconds,
    }
