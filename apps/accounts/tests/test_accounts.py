import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


class TestRegistration:
    def test_register_creates_user_with_hashed_password(self, api_client):
        url = reverse("register")
        resp = api_client.post(
            url, {"username": "newuser", "email": "n@example.com", "password": "StrongPass123!"}, format="json"
        )
        assert resp.status_code == 201

        from apps.accounts.models import User

        user = User.objects.get(username="newuser")
        assert user.password != "StrongPass123!"
        assert user.check_password("StrongPass123!")

    def test_register_ignores_client_supplied_admin_role(self, api_client):
        url = reverse("register")
        resp = api_client.post(
            url,
            {"username": "sneaky", "email": "s@example.com", "password": "StrongPass123!", "role": "admin"},
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["role"] == "user"

    def test_register_rejects_weak_password(self, api_client):
        url = reverse("register")
        resp = api_client.post(url, {"username": "weak", "email": "w@example.com", "password": "123"}, format="json")
        assert resp.status_code == 400


class TestLogin:
    def test_login_returns_jwt_with_role_claim(self, api_client, regular_user):
        import jwt as pyjwt

        url = reverse("login")
        resp = api_client.post(url, {"username": "alice", "password": "SuperSecret123!"}, format="json")
        assert resp.status_code == 200
        assert "access" in resp.data and "refresh" in resp.data

        decoded = pyjwt.decode(resp.data["access"], options={"verify_signature": False})
        assert decoded["role"] == "user"
        assert decoded["username"] == "alice"

    def test_login_rejects_bad_credentials(self, api_client, regular_user):
        url = reverse("login")
        resp = api_client.post(url, {"username": "alice", "password": "wrong"}, format="json")
        assert resp.status_code == 401


class TestMe:
    def test_me_requires_authentication(self, api_client):
        resp = api_client.get(reverse("me"))
        assert resp.status_code == 401

    def test_me_returns_current_user(self, auth_client, regular_user):
        resp = auth_client.get(reverse("me"))
        assert resp.status_code == 200
        assert resp.data["username"] == regular_user.username
