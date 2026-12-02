from datetime import timedelta

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db


def _reading(**overrides):
    base = {
        "metric_type": "temperature",
        "value": 21.5,
        "unit": "C",
        "recorded_at": timezone.now().isoformat(),
        "idempotency_key": "reading-1",
    }
    base.update(overrides)
    return base


class TestSingleIngest:
    def test_device_can_ingest_its_own_reading(self, device_client):
        resp = device_client.post("/api/v1/telemetry/ingest/", _reading(), format="json")
        assert resp.status_code == 201
        assert resp.data["accepted"] == 1

    def test_owner_can_ingest_on_behalf_of_device(self, auth_client, device):
        resp = auth_client.post("/api/v1/telemetry/ingest/", _reading(device_id=device.id), format="json")
        assert resp.status_code == 201

    def test_non_owner_cannot_ingest_on_behalf_of_device(self, api_client, other_user, device):
        api_client.force_authenticate(user=other_user)
        resp = api_client.post("/api/v1/telemetry/ingest/", _reading(device_id=device.id), format="json")
        assert resp.status_code == 403

    def test_duplicate_idempotency_key_is_a_no_op(self, device_client):
        payload = _reading()
        first = device_client.post("/api/v1/telemetry/ingest/", payload, format="json")
        second = device_client.post("/api/v1/telemetry/ingest/", payload, format="json")
        assert first.data["accepted"] == 1
        assert second.data["accepted"] == 0
        assert second.data["duplicates"] == 1

        from apps.telemetry.models import TelemetryReading

        assert TelemetryReading.objects.count() == 1

    def test_custom_metric_requires_name(self, device_client):
        resp = device_client.post("/api/v1/telemetry/ingest/", _reading(metric_type="custom"), format="json")
        assert resp.status_code == 400

    def test_nan_value_rejected(self, device_client):
        resp = device_client.post("/api/v1/telemetry/ingest/", _reading(value=float("nan")), format="json")
        assert resp.status_code == 400

    def test_deactivated_device_cannot_ingest(self, device_client, device):
        device.deactivate()
        resp = device_client.post("/api/v1/telemetry/ingest/", _reading(), format="json")
        assert resp.status_code == 401  # key auth itself now rejects a deactivated device


class TestBatchIngest:
    def test_batch_ingest_accepts_multiple_readings(self, device_client):
        now = timezone.now()
        readings = [
            _reading(idempotency_key=f"batch-{i}", recorded_at=(now + timedelta(seconds=i)).isoformat())
            for i in range(5)
        ]
        resp = device_client.post("/api/v1/telemetry/ingest/batch/", {"readings": readings}, format="json")
        assert resp.status_code == 201
        assert resp.data["accepted"] == 5
        assert resp.data["duplicates"] == 0

    def test_batch_ingest_dedupes_within_the_same_batch(self, device_client):
        now = timezone.now().isoformat()
        readings = [_reading(recorded_at=now), _reading(recorded_at=now)]  # identical idempotency_key + time
        resp = device_client.post("/api/v1/telemetry/ingest/batch/", {"readings": readings}, format="json")
        assert resp.status_code == 201
        assert resp.data["accepted"] == 1
        assert resp.data["duplicates"] == 1

    def test_batch_ingest_rejects_empty_list(self, device_client):
        resp = device_client.post("/api/v1/telemetry/ingest/batch/", {"readings": []}, format="json")
        assert resp.status_code == 400

    def test_batch_ingest_rejects_oversized_batch(self, device_client, settings):
        settings.MAX_BATCH_INGEST_SIZE = 3
        now = timezone.now()
        readings = [
            _reading(idempotency_key=f"too-many-{i}", recorded_at=(now + timedelta(seconds=i)).isoformat())
            for i in range(4)
        ]
        resp = device_client.post("/api/v1/telemetry/ingest/batch/", {"readings": readings}, format="json")
        assert resp.status_code == 400

    def test_ingestion_updates_device_last_seen(self, device_client, device):
        assert device.last_seen_at is None
        device_client.post("/api/v1/telemetry/ingest/", _reading(), format="json")
        device.refresh_from_db()
        assert device.last_seen_at is not None
