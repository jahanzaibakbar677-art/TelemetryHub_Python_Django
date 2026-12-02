from django.urls import path

from .views import (
    DeviceHealthEventListView,
    DeviceHealthSummaryListView,
    DeviceHealthView,
    DeviceMissingIntervalsView,
)

urlpatterns = [
    path("devices/", DeviceHealthSummaryListView.as_view(), name="health-summary-list"),
    path("devices/<int:device_id>/", DeviceHealthView.as_view(), name="device-health"),
    path(
        "devices/<int:device_id>/missing-intervals/",
        DeviceMissingIntervalsView.as_view(),
        name="device-missing-intervals",
    ),
    path("events/", DeviceHealthEventListView.as_view(), name="health-events"),
]
