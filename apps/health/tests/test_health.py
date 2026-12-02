from datetime import timedelta

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db


class TestHealthState:
    def test_unknown_when_never_reported(self, device):
        from apps.health.services import compute_health_state

        assert compute_health_state(device) == "unknown"

    def test_healthy_when_recently_seen(self, device):
        from apps.health.services import compute_health_state

        device.touch_last_seen(timezone.now())
        assert compute_health_state(device) == "healthy"

    def test_degraded_when_overdue_but_within_threshold(self, device, settings):
        from apps.health.services import compute_health_state

        settings.DEVICE_INACTIVITY_THRESHOLD_MINUTES = 60
        device.expected_report_interval_seconds = 60
        device.last_seen_at = timezone.now() - timedelta(seconds=150)
        device.save()
        assert compute_health_state(device) == "degraded"

    def test_inactive_after_threshold(self, device, settings):
        from apps.health.services import compute_health_state

        settings.DEVICE_INACTIVITY_THRESHOLD_MINUTES = 15
        device.last_seen_at = timezone.now() - timedelta(minutes=30)
        device.save()
        assert compute_health_state(device) == "inactive"

    def test_deactivated_device_is_always_inactive(self, device):
        from apps.health.services import compute_health_state

        device.touch_last_seen(timezone.now())
        device.deactivate()
        assert compute_health_state(device) == "inactive"


class TestMissingIntervals:
    def test_detects_gap_larger_than_expected(self, device):
        from apps.health.services import find_missing_intervals
        from apps.telemetry.models import TelemetryReading

        device.expected_report_interval_seconds = 60
        device.save()
        now = timezone.now()
        TelemetryReading.objects.create(
            device=device, metric_type="temperature", value=1, recorded_at=now, idempotency_key="g1"
        )
        TelemetryReading.objects.create(
            device=device,
            metric_type="temperature",
            value=2,
            recorded_at=now + timedelta(minutes=10),
            idempotency_key="g2",
        )
        gaps = find_missing_intervals(device, now - timedelta(minutes=1), now + timedelta(minutes=20))
        assert len(gaps) == 1
        assert gaps[0]["gap_seconds"] == pytest.approx(600, abs=1)

    def test_no_gap_when_readings_are_frequent(self, device):
        from apps.health.services import find_missing_intervals
        from apps.telemetry.models import TelemetryReading

        device.expected_report_interval_seconds = 300
        device.save()
        now = timezone.now()
        for i in range(5):
            TelemetryReading.objects.create(
                device=device,
                metric_type="temperature",
                value=i,
                recorded_at=now + timedelta(seconds=i * 60),
                idempotency_key=f"freq-{i}",
            )
        gaps = find_missing_intervals(device, now, now + timedelta(minutes=10))
        assert gaps == []


class TestDetectInactiveDevicesTask:
    def test_marks_overdue_device_inactive_and_logs_event(self, device, settings):
        from apps.devices.models import DeviceStatus
        from apps.health.models import DeviceHealthEvent
        from apps.health.tasks import detect_inactive_devices

        settings.DEVICE_INACTIVITY_THRESHOLD_MINUTES = 15
        device.touch_last_seen(timezone.now() - timedelta(minutes=30))

        result = detect_inactive_devices()
        assert result["transitions"] >= 1

        device.refresh_from_db()
        assert device.status == DeviceStatus.INACTIVE
        assert DeviceHealthEvent.objects.filter(device=device, new_state="inactive").exists()

    def test_no_transition_logged_when_state_unchanged(self, device):
        from apps.health.models import DeviceHealthEvent
        from apps.health.tasks import detect_inactive_devices

        device.touch_last_seen(timezone.now())
        detect_inactive_devices()
        count_after_first = DeviceHealthEvent.objects.count()
        detect_inactive_devices()
        assert DeviceHealthEvent.objects.count() == count_after_first


class TestHealthEndpoints:
    def test_device_health_endpoint(self, auth_client, device):
        resp = auth_client.get(f"/api/v1/health/devices/{device.id}/")
        assert resp.status_code == 200
        assert resp.data["health_state"] == "unknown"

    def test_cannot_view_unowned_device_health(self, auth_client, other_user):
        from apps.devices.models import Device

        foreign = Device.objects.create(name="Foreign", device_type="x", owner=other_user)
        resp = auth_client.get(f"/api/v1/health/devices/{foreign.id}/")
        assert resp.status_code == 403
