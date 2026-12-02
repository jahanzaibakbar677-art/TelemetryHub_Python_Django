from django.contrib import admin

from .models import DeviceHourlySummary, TelemetryReading


@admin.register(TelemetryReading)
class TelemetryReadingAdmin(admin.ModelAdmin):
    list_display = ("device", "metric_type", "value", "recorded_at")
    list_filter = ("metric_type",)
    date_hierarchy = "recorded_at"


@admin.register(DeviceHourlySummary)
class DeviceHourlySummaryAdmin(admin.ModelAdmin):
    list_display = ("device", "metric_type", "bucket_start", "avg_value", "min_value", "max_value", "count")
