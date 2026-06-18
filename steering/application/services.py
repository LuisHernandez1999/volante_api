"""Casos de uso de escrita (comandos).

Orquestra a regra de domínio (``steering.domain``) com a persistência
(``steering.infrastructure.models``). É a única camada que escreve no banco.
As views delegam para cá; ela nunca conhece HTTP.

Apenas operações que mudam estado vivem aqui — leituras estão em
``steering.application.selectors``.
"""
from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from steering import domain
from steering.domain import EventType, Severity, VibrationProfile
from steering.infrastructure.models import FatigueEvent, SteeringDeviceState
from steering.shared import utils


@transaction.atomic
def process_fatigue_event(payload: dict[str, Any]) -> tuple[FatigueEvent, SteeringDeviceState]:
    """Registra um evento recebido do detector e atualiza o volante.

    Aceita o payload do ``HttpWebhookSink`` do detector de fadiga:
    ``{event, timestamp, frame_index, ear, mar, severity, consecutive_frames}``.

    Retorna o evento persistido e o novo estado do dispositivo.
    """
    event_type = domain.coerce_event_type(payload.get("event"))
    consecutive = utils.coerce_int(payload.get("consecutive_frames"))

    # Recuperação zera a vibração independentemente da severidade enviada.
    if event_type == EventType.RECOVERY:
        severity = Severity.NORMAL
    else:
        severity = domain.normalize_severity(payload.get("severity"))

    profile = domain.build_profile(severity, consecutive)

    # Heartbeats de "state" chegam ~15x/s e atualizam o volante ao vivo, mas
    # NÃO viram histórico (evita inflar o banco e floodar a timeline). Só
    # transições reais (alert/recovery) são persistidas como evidência.
    event: FatigueEvent | None = None
    if event_type != EventType.STATE:
        event = FatigueEvent.objects.create(
            event_type=event_type.value,
            severity=severity.value,
            ear=utils.coerce_float(payload.get("ear")),
            mar=utils.coerce_float(payload.get("mar")),
            consecutive_frames=consecutive,
            frame_index=utils.coerce_int(payload.get("frame_index")),
            source_timestamp=utils.coerce_float(payload.get("timestamp")),
            intensity=profile.intensity,
            vibration_pattern=profile.pattern.value,
            raw=payload,
        )

    state = _apply_profile_to_state(profile, event, event_type)
    return event, state


def _apply_profile_to_state(
    profile: VibrationProfile,
    event: FatigueEvent | None,
    event_type: EventType,
) -> SteeringDeviceState:
    state = SteeringDeviceState.load()
    state.severity = profile.severity.value
    state.intensity = profile.intensity
    state.frequency_hz = profile.frequency_hz
    state.pattern = profile.pattern.value
    state.vibrating = profile.vibrating
    state.message = profile.message
    # last_event_at marca o frescor (alimenta o TTL) em TODO evento, inclusive
    # heartbeats; já o FK last_event só aponta para transições reais.
    state.last_event_at = timezone.now()
    if event is not None:
        state.last_event = event
    if event_type == EventType.ALERT and profile.severity == Severity.ALERT:
        state.total_alerts += 1
    state.save()
    return state


@transaction.atomic
def reset_device() -> SteeringDeviceState:
    """Força o volante para repouso (botão de teste / fim de sessão)."""
    profile = domain.build_profile(Severity.NORMAL, 0)
    state = SteeringDeviceState.load()
    state.severity = profile.severity.value
    state.intensity = profile.intensity
    state.frequency_hz = profile.frequency_hz
    state.pattern = profile.pattern.value
    state.vibrating = profile.vibrating
    state.message = profile.message
    state.last_event = None
    state.last_event_at = None
    state.save()
    return state


@transaction.atomic
def simulate_event(
    severity: str,
    consecutive_frames: int = 25,
) -> tuple[FatigueEvent, SteeringDeviceState]:
    """Gera um evento sintético (para o botão 'simular' do dashboard)."""
    severity = domain.normalize_severity(severity)
    event = EventType.RECOVERY if severity == Severity.NORMAL else EventType.ALERT
    payload = {
        "event": event.value,
        "severity": severity.value,
        "consecutive_frames": consecutive_frames,
        "ear": 0.15 if severity == Severity.ALERT else 0.28,
        "mar": 0.7 if severity == Severity.ALERT else 0.3,
        "frame_index": 0,
        "timestamp": 0.0,
        "simulated": True,
    }
    return process_fatigue_event(payload)
