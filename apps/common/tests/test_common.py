import json

import pytest

pytestmark = pytest.mark.django_db


class TestErrorEnvelope:
    def test_404_uses_consistent_error_shape(self, auth_client):
        resp = auth_client.get("/api/v1/devices/999999/")
        assert resp.status_code == 404
        assert "error" in resp.data
        assert resp.data["error"]["code"] == "not_found"

    def test_validation_error_shape(self, auth_client):
        resp = auth_client.post("/api/v1/devices/", {}, format="json")
        assert resp.status_code == 400
        assert resp.data["error"]["code"] == "validation_error"

    def test_unauthenticated_shape(self, api_client):
        resp = api_client.get("/api/v1/devices/")
        assert resp.status_code == 401
        assert resp.data["error"]["code"] == "not_authenticated"


class TestRequestSizeLimitMiddleware:
    def test_oversized_request_rejected(self, auth_client, settings):
        settings.MAX_REQUEST_BODY_BYTES = 10
        big_payload = json.dumps({"name": "x" * 1000})
        resp = auth_client.post("/api/v1/devices/", data=big_payload, content_type="application/json")
        assert resp.status_code == 413

    def test_normal_sized_request_passes(self, auth_client, settings):
        settings.MAX_REQUEST_BODY_BYTES = 2 * 1024 * 1024
        resp = auth_client.post("/api/v1/devices/", {"name": "Small", "device_type": "x"}, format="json")
        assert resp.status_code == 201


class TestPagination:
    def test_pagination_envelope_keys(self, auth_client):
        resp = auth_client.get("/api/v1/devices/")
        for key in ("count", "num_pages", "current_page", "next", "previous", "results"):
            assert key in resp.data
