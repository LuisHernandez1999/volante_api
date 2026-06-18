"""Persistência (Django ORM) — camada de infraestrutura.

Dois modelos:

- ``FatigueEvent``: cada evento recebido do detector (append-only, histórico).
- ``SteeringDeviceState``: estado atual *singleton* do atuador (o volante).

Os modelos consomem as enums do ``domain`` (fonte da verdade dos valores) e
adicionam apenas o que é responsabilidade desta camada: rótulos de exibição
(pt-BR) e as colunas. As regras de negócio (intensidade, TTL) ficam no
``domain`` — os modelos só *delegam* a ele.

> Nota Django: este módulo vive em ``steering.infrastructure.models``, mas o
> shim ``steering/models.py`` o reexporta para satisfazer a convenção do
> framework (auto-import de ``<app>.models``) e registrar os modelos.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from steering import domain
# Re-export para compatibilidade de import: ``from steering.models import Severity``
from steering.domain import EventType, Severity, VibrationPattern  # noqa: F401

__all__ = [
    "Severity",
    "VibrationPattern",
    "EventType",
    "SEVERITY_LABELS",
    "PATTERN_LABELS",
    "EVENT_TYPE_LABELS",
    "SEVERITY_CHOICES",
    "PATTERN_CHOICES",
    "EVENT_TYPE_CHOICES",
    "severity_label",
    "FatigueEvent",
    "SteeringDeviceState",
]

# --- rótulos de exibição (responsabilidade da camada de persistência/UI) ---
SEVERITY_LABELS: dict[str, str] = {
    Severity.NORMAL: "Normal",
    Severity.WARNING: "Atenção",
    Severity.ALERT: "Alerta",
}
PATTERN_LABELS: dict[str, str] = {
    VibrationPattern.OFF: "Desligado",
    VibrationPattern.PULSE: "Pulsado",
    VibrationPattern.CONTINUOUS: "Contínuo",
}
EVENT_TYPE_LABELS: dict[str, str] = {
    EventType.ALERT: "Alerta de fadiga",
    EventType.RECOVERY: "Recuperação",
    EventType.STATE: "Heartbeat de estado",
}

SEVERITY_CHOICES = [(v.value, label) for v, label in SEVERITY_LABELS.items()]
PATTERN_CHOICES = [(v.value, label) for v, label in PATTERN_LABELS.items()]
EVENT_TYPE_CHOICES = [(v.value, label) for v, label in EVENT_TYPE_LABELS.items()]


def severity_label(value: str) -> str:
    return SEVERITY_LABELS.get(Severity(value), value)


class FatigueEvent(models.Model):
    """Evento de fadiga recebido do detector (um por POST)."""

    event_type = models.CharField(
        max_length=32, choices=EVENT_TYPE_CHOICES, default=EventType.ALERT.value,
    )
    severity = models.CharField(
        max_length=16, choices=SEVERITY_CHOICES, default=Severity.NORMAL.value,
    )
    ear = models.FloatField(default=0.0)
    mar = models.FloatField(default=0.0)
    consecutive_frames = models.IntegerField(default=0)
    frame_index = models.IntegerField(default=0)
    # timestamp monotônico que veio do detector (não é wall-clock)
    source_timestamp = models.FloatField(default=0.0)
    # vibração derivada deste evento (snapshot no momento do recebimento)
    intensity = models.FloatField(default=0.0)
    vibration_pattern = models.CharField(
        max_length=16, choices=PATTERN_CHOICES, default=VibrationPattern.OFF.value,
    )
    # payload cru, pra auditoria e futura extensão sem migração
    raw = models.JSONField(default=dict, blank=True)
    received_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        app_label = "steering"
        ordering = ["-received_at", "-id"]
        verbose_name = "Evento de fadiga"
        verbose_name_plural = "Eventos de fadiga"

    def __str__(self) -> str:
        return f"{self.event_type}/{self.severity} @ frame {self.frame_index}"


class SteeringDeviceState(models.Model):
    """Estado atual do volante (atuador). Linha única (pk=1)."""

    SINGLETON_ID = 1

    severity = models.CharField(
        max_length=16, choices=SEVERITY_CHOICES, default=Severity.NORMAL.value,
    )
    intensity = models.FloatField(default=0.0)  # 0.0–1.0
    frequency_hz = models.FloatField(default=0.0)  # frequência do motor de vibração
    pattern = models.CharField(
        max_length=16, choices=PATTERN_CHOICES, default=VibrationPattern.OFF.value,
    )
    vibrating = models.BooleanField(default=False)
    message = models.CharField(max_length=120, default="Volante em repouso")
    last_event = models.ForeignKey(
        FatigueEvent, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )
    last_event_at = models.DateTimeField(null=True, blank=True)
    total_alerts = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = "steering"
        verbose_name = "Estado do volante"
        verbose_name_plural = "Estado do volante"

    def __str__(self) -> str:
        return f"Volante[{self.severity} {self.intensity:.0%}]"

    # -- singleton ----------------------------------------------------------
    @classmethod
    def load(cls) -> "SteeringDeviceState":
        obj, _ = cls.objects.get_or_create(pk=cls.SINGLETON_ID)
        return obj

    def save(self, *args, **kwargs):
        self.pk = self.SINGLETON_ID
        super().save(*args, **kwargs)

    # -- TTL / decaimento (delega a regra ao domínio) -----------------------
    @property
    def seconds_since_event(self) -> float | None:
        if self.last_event_at is None:
            return None
        return (timezone.now() - self.last_event_at).total_seconds()

    @property
    def is_stale(self) -> bool:
        return domain.cooled_down(
            vibrating=self.vibrating,
            seconds_since_event=self.seconds_since_event,
            ttl_seconds=settings.STEERING_EVENT_TTL_SECONDS,
        )

    @property
    def effective_severity(self) -> str:
        return Severity.NORMAL.value if self.is_stale else self.severity

    @property
    def effective_severity_display(self) -> str:
        return severity_label(self.effective_severity)

    @property
    def effective_intensity(self) -> float:
        return 0.0 if self.is_stale else self.intensity

    @property
    def effective_vibrating(self) -> bool:
        return False if self.is_stale else self.vibrating

    @property
    def effective_pattern(self) -> str:
        return VibrationPattern.OFF.value if self.is_stale else self.pattern
