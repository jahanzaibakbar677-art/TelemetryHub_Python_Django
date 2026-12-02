from django.urls import path

from .views import TelemetryBatchIngestView, TelemetryIngestView, TelemetryReadingListView

urlpatterns = [
    path("ingest/", TelemetryIngestView.as_view(), name="telemetry-ingest"),
    path("ingest/batch/", TelemetryBatchIngestView.as_view(), name="telemetry-ingest-batch"),
    path("readings/", TelemetryReadingListView.as_view(), name="telemetry-readings"),
]
