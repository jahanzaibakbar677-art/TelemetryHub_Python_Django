from django.contrib import admin

from .models import Device, DeviceAPIKey, Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "created_at")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "device_type", "owner", "status", "last_seen_at")
    list_filter = ("status", "device_type")
    search_fields = ("name",)


@admin.register(DeviceAPIKey)
class DeviceAPIKeyAdmin(admin.ModelAdmin):
    list_display = ("device", "key_prefix", "created_at", "revoked_at")
