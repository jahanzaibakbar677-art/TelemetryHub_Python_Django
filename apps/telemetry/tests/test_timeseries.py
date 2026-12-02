from datetime import timedelta

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db


@pytest.fixture
def readings(device):
    from apps.telemetry.models import TelemetryReading

    now = timezone.now()
    objs = [
        TelemetryReading(
            device=device,
            metric_type="temperature",
            value=20.0 + i,
            recorded_at=now - timedelta(hours=i),
            idempotency_key=f"ts-{i}",
        )
        for i in range(10)
    ]
    TelemetryReading.objects.bulk_create(objs)
    return objs


class TestDateRangeQuery:
    def test_filters_by_date_range(self, auth_client, device, readings):
        now = timezone.now()
        start = (now - timedelta(hours=3)).isoformat()
        end = now.isoformat()
        resp = auth_client.get(f"/api/v1/telemetry/readings/?device_id={device.id}&start={start}&end={end}")
        assert resp.status_code == 200
        assert resp.data["count"] == 4  # hours 0,1,2,3 ago

    def test_pagination_envelope(self, auth_client, device, readings):
        resp = auth_client.get(f"/api/v1/telemetry/readings/?device_id={device.id}")
        assert resp.status_code == 200
        for key in ("count", "num_pages", "current_page", "results"):
            assert key in resp.data

    def test_invalid_datetime_rejected(self, auth_client, device):
        resp = auth_client.get(f"/api/v1/telemetry/readings/?device_id={device.id}&start=not-a-date")
        assert resp.status_code == 400

    def test_non_owner_sees_nothing(self, api_client, other_user, device, readings):
        api_client.force_authenticate(user=other_user)
        resp = api_client.get(f"/api/v1/telemetry/readings/?device_id={device.id}")
        assert resp.data["count"] == 0
