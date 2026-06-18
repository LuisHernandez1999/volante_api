"""Serializers (DRF) — fronteira de entrada/saída da API."""
from __future__ import annotations

from rest_framework import serializers

from steering.infrastructure.models import (
    SEVERITY_CHOICES,
    FatigueEvent,
    Severity,
    SteeringDeviceState,
)


class IncomingEventSerializer(serializers.Serializer):
    """Valida o payload do webhook do detector de fadiga.

    Tolerante de propósito: o detector envia um conjunto fixo de campos
    (event/timestamp/frame_index/ear/mar/severity/consecutive_frames), mas
    todos têm default para não rejeitar variações de versão. Tipos inválidos,
    porém, são rejeitados (400).
    """

    event = serializers.CharField(required=False, allow_blank=True, default="fatigue_alert")
    severity = serializers.CharField(required=False, allow_blank=True, default="normal")
    ear = serializers.FloatField(required=False, default=0.0)
    mar = serializers.FloatField(required=False, default=0.0)
    consecutive_frames = serializers.IntegerField(required=False, default=0)
    frame_index = serializers.IntegerField(required=False, default=0)
    timestamp = serializers.FloatField(required=False, default=0.0)

    def to_internal_value(self, data):
        # Preserva o payload cru completo para auditoria (campos extras
        # como 'calibrating', 'quality_ok', 'simulated' etc).
        validated = super().to_internal_value(data)
        if isinstance(data, dict):
            merged = dict(data)
            merged.update(validated)
            return merged
        return validated


class FatigueEventSerializer(serializers.ModelSerializer):
    """Saída do histórico de eventos."""

    event_type_display = serializers.CharField(source="get_event_type_display", read_only=True)
    severity_display = serializers.CharField(source="get_severity_display", read_only=True)

    class Meta:
        model = FatigueEvent
        fields = [
            "id", "event_type", "event_type_display", "severity", "severity_display",
            "ear", "mar", "consecutive_frames", "frame_index",
            "intensity", "vibration_pattern", "received_at",
        ]


class SteeringDeviceStateSerializer(serializers.ModelSerializer):
    """Estado do volante exposto ao frontend.

    Expõe os valores *efetivos* (já aplicado o TTL/decaimento) como campos
    principais — é o que a animação deve consumir — e mantém os valores
    crus para depuração.
    """

    # Valores efetivos (pós-TTL) — o frontend usa estes.
    severity = serializers.CharField(source="effective_severity", read_only=True)
    intensity = serializers.FloatField(source="effective_intensity", read_only=True)
    vibrating = serializers.BooleanField(source="effective_vibrating", read_only=True)
    pattern = serializers.CharField(source="effective_pattern", read_only=True)
    # Diagnóstico
    is_stale = serializers.BooleanField(read_only=True)
    seconds_since_event = serializers.FloatField(read_only=True)
    # Rótulo coerente com a severidade *efetiva* (pós-TTL).
    severity_display = serializers.CharField(source="effective_severity_display", read_only=True)

    class Meta:
        model = SteeringDeviceState
        fields = [
            "severity", "severity_display", "intensity", "frequency_hz", "pattern",
            "vibrating", "message", "total_alerts", "last_event_at", "updated_at",
            "is_stale", "seconds_since_event",
        ]


class SimulateSerializer(serializers.Serializer):
    """Entrada do endpoint de simulação manual (dashboard)."""

    severity = serializers.ChoiceField(choices=SEVERITY_CHOICES, default=Severity.ALERT.value)
    consecutive_frames = serializers.IntegerField(default=25, min_value=0, max_value=300)
