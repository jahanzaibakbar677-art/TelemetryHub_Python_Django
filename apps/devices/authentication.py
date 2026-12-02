from rest_framework import authentication, exceptions

from .models import DeviceAPIKey


class AuthenticatedDevice:
    """A lightweight stand-in for `request.user` when a device (not a human) calls the API."""

    is_authenticated = True
    is_admin_role = False

    def __init__(self, api_key: DeviceAPIKey):
        self.api_key = api_key
        self.device = api_key.device
        self.id = f"device:{self.device_id}"

    @property
    def device_id(self):
        return self.device.id


class DeviceAPIKeyAuthentication(authentication.BaseAuthentication):
    """Authenticates telemetry-ingestion requests via the `X-Device-Key` header.

    Keeping this separate from human JWT auth means a leaked device key can
    only ever submit telemetry for that one device - it is never treated as
    a logged-in user and cannot reach account or device-management endpoints.
    """

    keyword_header = "HTTP_X_DEVICE_KEY"

    def authenticate(self, request):
        raw_key = request.META.get(self.keyword_header)
        if not raw_key:
            return None
        api_key = DeviceAPIKey.authenticate(raw_key)
        if api_key is None:
            raise exceptions.AuthenticationFailed("Invalid or revoked device API key.")
        if api_key.device.status == "deactivated":
            raise exceptions.AuthenticationFailed("Device has been deactivated.")
        return (AuthenticatedDevice(api_key), api_key)
