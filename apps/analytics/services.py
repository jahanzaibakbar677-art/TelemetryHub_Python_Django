"""Aggregation queries, all expressed as Django ORM annotate()/aggregate()
calls so they compile to a single SQL query executed in the database rather
than pulling raw rows into Python.
"""

from django.db.models import Avg, Count, Max, Min
from django.db.models.functions import TruncDay, TruncHour

from apps.telemetry.models import TelemetryReading


def device_summary(device_id: int, metric_type: str | None = None, start=None, end=None) -> dict:
    qs = TelemetryReading.objects.filter(device_id=device_id)
    if metric_type:
        qs = qs.filter(metric_type=metric_type)
    if start:
        qs = qs.filter(recorded_at__gte=start)
    if end:
        qs = qs.filter(recorded_at__lte=end)
    return qs.aggregate(
        count=Count("id"),
        avg_value=Avg("value"),
        min_value=Min("value"),
        max_value=Max("value"),
    )


_TRUNC_FUNCS = {"hour": TruncHour, "day": TruncDay}


def aggregate_by_bucket(device_id: int, bucket: str = "hour", metric_type: str | None = None, start=None, end=None):
    """Groups readings into hour/day buckets with avg/min/max/count per bucket."""
    if bucket not in _TRUNC_FUNCS:
        raise ValueError(f"Unsupported bucket '{bucket}'; expected one of {list(_TRUNC_FUNCS)}.")

    qs = TelemetryReading.objects.filter(device_id=device_id)
    if metric_type:
        qs = qs.filter(metric_type=metric_type)
    if start:
        qs = qs.filter(recorded_at__gte=start)
    if end:
        qs = qs.filter(recorded_at__lte=end)

    trunc_func = _TRUNC_FUNCS[bucket]
    return (
        qs.annotate(bucket_start=trunc_func("recorded_at"))
        .values("bucket_start", "metric_type")
        .annotate(count=Count("id"), avg_value=Avg("value"), min_value=Min("value"), max_value=Max("value"))
        .order_by("bucket_start")
    )


def compare_devices(device_ids: list[int], metric_type: str, start=None, end=None):
    """Per-device aggregates for the same metric/time-window, for side-by-side comparison."""
    qs = TelemetryReading.objects.filter(device_id__in=device_ids, metric_type=metric_type)
    if start:
        qs = qs.filter(recorded_at__gte=start)
    if end:
        qs = qs.filter(recorded_at__lte=end)
    return (
        qs.values("device_id")
        .annotate(count=Count("id"), avg_value=Avg("value"), min_value=Min("value"), max_value=Max("value"))
        .order_by("device_id")
    )
