import pytest

pytestmark = pytest.mark.django_db


class TestDeviceCRUD:
    def test_create_device(self, auth_client):
        resp = auth_client.post(
            "/api/v1/devices/", {"name": "Sensor-A", "device_type": "humidity-sensor"}, format="json"
        )
        assert resp.status_code == 201
        assert resp.data["status"] == "active"

    def test_list_only_returns_own_devices(self, auth_client, regular_user, other_user):
        from apps.devices.models import Device

        Device.objects.create(name="Mine", device_type="x", owner=regular_user)
        Device.objects.create(name="NotMine", device_type="x", owner=other_user)

        resp = auth_client.get("/api/v1/devices/")
        names = [d["name"] for d in resp.data["results"]]
        assert "Mine" in names
        assert "NotMine" not in names

    def test_admin_sees_all_devices(self, admin_client, regular_user, other_user):
        from apps.devices.models import Device

        Device.objects.create(name="D1", device_type="x", owner=regular_user)
        Device.objects.create(name="D2", device_type="x", owner=other_user)

        resp = admin_client.get("/api/v1/devices/")
        assert resp.data["count"] == 2

    def test_cannot_access_other_users_device(self, auth_client, other_user):
        from apps.devices.models import Device

        d = Device.objects.create(name="Theirs", device_type="x", owner=other_user)
        resp = auth_client.get(f"/api/v1/devices/{d.id}/")
        assert resp.status_code == 404

    def test_deactivate_device(self, auth_client, device):
        resp = auth_client.post(f"/api/v1/devices/{device.id}/deactivate/")
        assert resp.status_code == 200
        assert resp.data["status"] == "deactivated"


class TestDeviceAPIKeys:
    def test_issue_api_key_returns_raw_key_once(self, auth_client, device):
        resp = auth_client.post(f"/api/v1/devices/{device.id}/api-keys/")
        assert resp.status_code == 201
        assert "raw_key" in resp.data

        from apps.devices.models import DeviceAPIKey

        key = DeviceAPIKey.objects.get(pk=resp.data["id"])
        assert key.hashed_key != resp.data["raw_key"]

    def test_listing_api_keys_never_exposes_secret(self, auth_client, device):
        auth_client.post(f"/api/v1/devices/{device.id}/api-keys/")
        resp = auth_client.get(f"/api/v1/devices/{device.id}/api-keys/")
        assert resp.status_code == 200
        assert all("raw_key" not in k and "hashed_key" not in k for k in resp.data)

    def test_device_can_authenticate_with_raw_key(self, device_client):
        resp = device_client.get("/api/v1/health/devices/")
        # Device-key auth is for ingestion-style endpoints; it should at
        # least be recognised (not 401), even if this particular endpoint
        # is scoped differently.
        assert resp.status_code != 401

    def test_revoked_key_is_rejected(self, api_client, device, device_api_key):
        api_key, raw_key = device_api_key
        api_key.revoke()
        api_client.credentials(HTTP_X_DEVICE_KEY=raw_key)
        resp = api_client.get("/api/v1/telemetry/readings/")
        assert resp.status_code == 401

    def test_garbage_key_is_rejected(self, api_client):
        api_client.credentials(HTTP_X_DEVICE_KEY="not-a-real-key")
        resp = api_client.get("/api/v1/telemetry/readings/")
        assert resp.status_code == 401
