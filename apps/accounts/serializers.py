from django.contrib.auth import password_validation
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Role, User


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ("id", "username", "email", "password", "role")
        read_only_fields = ("id",)

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    def validate_role(self, value):
        # Self-registration can never grant the admin role; only an existing
        # admin (via the admin site or a management command) can promote a
        # user. This prevents privilege escalation through the public API.
        return Role.USER

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "role", "created_at")
        read_only_fields = fields


class TelemetryHubTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Adds role/username claims to the JWT so clients don't need an extra call."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        return token
