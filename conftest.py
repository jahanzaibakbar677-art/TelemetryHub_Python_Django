import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_user(django_user_model):
    return django_user_model.objects.create_user(
        username="admin1", password="SuperSecret123!", role="admin", is_staff=True
    )


@pytest.fixture
def regular_user(django_user_model):
    return django_user_model.objects.create_user(username="alice", password="SuperSecret123!", role="user")


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(username="bob", password="SuperSecret123!", role="user")


@pytest.fixture
def auth_client(api_client, regular_user):
    api_client.force_authenticate(user=regular_user)
    return api_client


@pytest.fixture
def admin_client(api_client, admin_user):
    api_client.force_authenticate(user=admin_user)
    return api_client


@pytest.fixture
def device(regular_user):
    from apps.devices.models import Device

    return Device.objects.create(
        name="Sensor-1",
        device_type="temperature-sensor",
        owner=regular_user,
        expected_report_interval_seconds=60,
    )


@pytest.fixture
def device_api_key(device):
    from apps.devices.models import DeviceAPIKey

    api_key, raw_key = DeviceAPIKey.issue_for(device)
    return api_key, raw_key


@pytest.fixture
def device_client(api_client, device_api_key):
    _, raw_key = device_api_key
    api_client.credentials(HTTP_X_DEVICE_KEY=raw_key)
    return api_client
