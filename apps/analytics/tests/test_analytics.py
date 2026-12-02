from datetime import timedelta

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db


@pytest.fixture
def two_devices_with_readings(regular_user):
    from apps.devices.models import Device
    from apps.telemetry.models import TelemetryReading

    now = timezone.now()
    d1 = Device.objects.create(name="D1", device_type="temp", owner=regular_user)
    d2 = Device.objects.create(name="D2", device_type="temp", owner=regular_user)

    for i, value in enumerate([10, 20, 30]):
        TelemetryReading.objects.create(
            device=d1,
            metric_type="temperature",
            value=value,
            recorded_at=now - timedelta(hours=i),
            idempotency_key=f"d1-{i}",
        )
    for i, value in enumerate([100, 200]):
        TelemetryReading.objects.create(
            device=d2,
            metric_type="temperature",
            value=value,
            recorded_at=now - timedelta(hours=i),
            idempotency_key=f"d2-{i}",
        )
    return d1, d2


class TestSummaryAndAggregation:
    def test_device_summary_computes_avg_min_max(self, auth_client, two_devices_with_readings):
        d1, _ = two_devices_with_readings
        resp = auth_client.get(f"/api/v1/analytics/devices/{d1.id}/summary/")
        assert resp.status_code == 200
        assert resp.data["count"] == 3
        assert resp.data["min_value"] == 10
        assert resp.data["max_value"] == 30
        assert resp.data["avg_value"] == 20

    def test_aggregate_by_hour_groups_correctly(self, auth_client, two_devices_with_readings):
        d1, _ = two_devices_with_readings
        resp = auth_client.get(f"/api/v1/analytics/devices/{d1.id}/aggregate/?bucket=hour")
        assert resp.status_code == 200
        results = resp.data["results"]
        assert len(results) == 3  # one bucket per distinct hour

    def test_compare_devices(self, auth_client, two_devices_with_readings):
        d1, d2 = two_devices_with_readings
        resp = auth_client.get(f"/api/v1/analytics/compare/?device_ids={d1.id},{d2.id}&metric_type=temperature")
        assert resp.status_code == 200
        by_device = {row["device_id"]: row for row in resp.data}
        assert by_device[d1.id]["avg_value"] == 20
        assert by_device[d2.id]["avg_value"] == 150

    def test_compare_devices_rejects_unowned_device(self, auth_client, other_user, two_devices_with_readings):
        from apps.devices.models import Device

        d1, _ = two_devices_with_readings
        foreign = Device.objects.create(name="Foreign", device_type="x", owner=other_user)
        resp = auth_client.get(f"/api/v1/analytics/compare/?device_ids={d1.id},{foreign.id}&metric_type=temperature")
        assert resp.status_code == 403


class TestAlertRulesAndThresholds:
    def test_create_alert_rule(self, auth_client, device):
        resp = auth_client.post(
            "/api/v1/analytics/alert-rules/",
            {"device": device.id, "metric_type": "temperature", "operator": "gt", "threshold": 30},
            format="json",
        )
        assert resp.status_code == 201

    def test_cannot_create_rule_for_unowned_device(self, auth_client, other_user):
        from apps.devices.models import Device

        foreign = Device.objects.create(name="Foreign", device_type="x", owner=other_user)
        resp = auth_client.post(
            "/api/v1/analytics/alert-rules/",
            {"device": foreign.id, "metric_type": "temperature", "operator": "gt", "threshold": 30},
            format="json",
        )
        assert resp.status_code == 400

    def test_breached_by_logic(self, device):
        from apps.analytics.models import AlertRule

        rule = AlertRule.objects.create(device=device, metric_type="temperature", operator="gt", threshold=30)
        assert rule.breached_by(31) is True
        assert rule.breached_by(29) is False
        assert rule.breached_by(30) is False

    def test_generate_alert_notifications_creates_alert_for_breach(self, device):
        from apps.analytics.models import Alert, AlertRule
        from apps.analytics.tasks import generate_alert_notifications
        from apps.telemetry.models import TelemetryReading

        AlertRule.objects.create(device=device, metric_type="temperature", operator="gt", threshold=25)
        TelemetryReading.objects.create(
            device=device,
            metric_type="temperature",
            value=40,
            recorded_at=timezone.now(),
            idempotency_key="alert-test",
        )

        result = generate_alert_notifications(since_minutes=60)
        assert result["alerts_created"] == 1
        assert Alert.objects.count() == 1

    def test_generate_alert_notifications_is_idempotent(self, device):
        from apps.analytics.models import Alert, AlertRule
        from apps.analytics.tasks import generate_alert_notifications
        from apps.telemetry.models import TelemetryReading

        AlertRule.objects.create(device=device, metric_type="temperature", operator="gt", threshold=25)
        TelemetryReading.objects.create(
            device=device,
            metric_type="temperature",
            value=40,
            recorded_at=timezone.now(),
            idempotency_key="alert-test-2",
        )

        generate_alert_notifications(since_minutes=60)
        generate_alert_notifications(since_minutes=60)
        assert Alert.objects.count() == 1


class TestPeriodicSummary:
    def test_calculate_periodic_summaries_upserts(self, device):
        from apps.analytics.tasks import calculate_periodic_summaries
        from apps.telemetry.models import DeviceHourlySummary, TelemetryReading

        bucket_start = timezone.now().replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
        TelemetryReading.objects.create(
            device=device,
            metric_type="temperature",
            value=10,
            recorded_at=bucket_start + timedelta(minutes=5),
            idempotency_key="sum-1",
        )
        TelemetryReading.objects.create(
            device=device,
            metric_type="temperature",
            value=20,
            recorded_at=bucket_start + timedelta(minutes=35),
            idempotency_key="sum-2",
        )

        calculate_periodic_summaries()
        summary = DeviceHourlySummary.objects.get(device=device, metric_type="temperature")
        assert summary.count == 2
        assert summary.avg_value == 15
        assert summary.min_value == 10
        assert summary.max_value == 20

        # Re-running must upsert, not duplicate.
        calculate_periodic_summaries()
        assert DeviceHourlySummary.objects.count() == 1
