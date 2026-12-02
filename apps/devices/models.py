import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


class DeviceStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"
    DEACTIVATED = "deactivated", "Deactivated"


def _generate_raw_key() -> str:
    return secrets.token_urlsafe(32)


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class Project(models.Model):
    """A logical grouping of devices, e.g. 'Warehouse A' or 'Fleet 12'."""

    name = models.CharField(max_length=120)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="projects")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("name", "owner")

    def __str__(self) -> str:
        return self.name


class Device(models.Model):
    """An IoT device registered to a user, optionally grouped into a project."""

    name = models.CharField(max_length=120)
    device_type = models.CharField(max_length=60, help_text="e.g. 'temperature-sensor', 'gateway'")
    location = models.CharField(max_length=200, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="devices")
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="devices")

    status = models.CharField(max_length=16, choices=DeviceStatus.choices, default=DeviceStatus.ACTIVE)
    expected_report_interval_seconds = models.PositiveIntegerField(
        default=300, help_text="Expected gap between telemetry readings, used for missing-interval detection."
    )

    last_seen_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["owner", "status"]),
            models.Index(fields=["last_seen_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.device_type})"

    def is_owned_by(self, user) -> bool:
        return self.owner_id == user.id

    def deactivate(self):
        self.status = DeviceStatus.DEACTIVATED
        self.deactivated_at = timezone.now()
        self.save(update_fields=["status", "deactivated_at"])

    def touch_last_seen(self, when=None):
        self.last_seen_at = when or timezone.now()
        if self.status == DeviceStatus.INACTIVE:
            self.status = DeviceStatus.ACTIVE
        self.save(update_fields=["last_seen_at", "status"])


class DeviceAPIKey(models.Model):
    """A hashed API key used by a device to authenticate ingestion requests.

    The raw key is only ever returned once, at creation time, exactly like a
    password: only its SHA-256 hash is persisted.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="api_keys")
    key_prefix = models.CharField(max_length=12, db_index=True)
    hashed_key = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["key_prefix"])]

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def revoke(self):
        self.revoked_at = timezone.now()
        self.save(update_fields=["revoked_at"])

    @classmethod
    def issue_for(cls, device: Device) -> tuple["DeviceAPIKey", str]:
        prefix = secrets.token_hex(4)
        secret = _generate_raw_key()
        instance = cls.objects.create(
            device=device,
            key_prefix=prefix,
            hashed_key=_hash_key(secret),
        )
        full_raw_key = f"{prefix}.{secret}"
        return instance, full_raw_key

    @classmethod
    def authenticate(cls, raw_key: str):
        """Looks up an active key by its hash. Returns the DeviceAPIKey or None."""
        if "." not in raw_key:
            return None
        prefix, _, secret = raw_key.partition(".")
        hashed = _hash_key(secret)
        try:
            api_key = cls.objects.select_related("device", "device__owner").get(key_prefix=prefix, hashed_key=hashed)
        except cls.DoesNotExist:
            return None
        if not api_key.is_active:
            return None
        return api_key
