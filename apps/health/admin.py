from django.contrib import admin

from .models import DeviceHealthEvent


@admin.register(DeviceHealthEvent)
class DeviceHealthEventAdmin(admin.ModelAdmin):
    list_display = ("device", "previous_state", "new_state", "detected_at")
