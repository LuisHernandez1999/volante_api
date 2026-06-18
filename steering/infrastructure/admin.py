"""Django admin dos modelos — camada de infraestrutura."""
from django.contrib import admin

from steering.infrastructure.models import FatigueEvent, SteeringDeviceState


@admin.register(FatigueEvent)
class FatigueEventAdmin(admin.ModelAdmin):
    list_display = (
        "id", "event_type", "severity", "intensity", "vibration_pattern",
        "consecutive_frames", "frame_index", "received_at",
    )
    list_filter = ("event_type", "severity", "vibration_pattern")
    search_fields = ("frame_index",)
    readonly_fields = ("received_at",)


@admin.register(SteeringDeviceState)
class SteeringDeviceStateAdmin(admin.ModelAdmin):
    list_display = (
        "severity", "intensity", "frequency_hz", "pattern", "vibrating",
        "total_alerts", "updated_at",
    )
