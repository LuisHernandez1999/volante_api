"""Regras de domínio: fadiga → vibração háptica do volante.

Funções **puras** (sem Django, sem I/O), keyed pelas enums do domínio. É o
coração do simulador: dado uma severidade e há quanto tempo ela se sustenta,
decide intensidade (0–1), frequência do motor (Hz) e padrão de acionamento.

Por que funções puras: podem ser testadas isoladamente, reusadas fora de uma
request HTTP, e mantêm a regra de negócio independente do banco e do framework.
"""
from __future__ import annotations

from dataclasses import dataclass

from steering.domain.enums import EventType, Severity, VibrationPattern

# --- parâmetros do atuador (constantes de domínio) -------------------------

# Intensidade-base por severidade. Em warning/alert a intensidade escala de
# base→max conforme o tempo sustentado (consecutive_frames) cresce.
_BASE_INTENSITY: dict[Severity, float] = {
    Severity.NORMAL: 0.0,
    Severity.WARNING: 0.35,
    Severity.ALERT: 0.75,
}
_MAX_INTENSITY: dict[Severity, float] = {
    Severity.NORMAL: 0.0,
    Severity.WARNING: 0.55,
    Severity.ALERT: 1.0,
}
_PATTERN: dict[Severity, VibrationPattern] = {
    Severity.NORMAL: VibrationPattern.OFF,
    Severity.WARNING: VibrationPattern.PULSE,
    Severity.ALERT: VibrationPattern.CONTINUOUS,
}
_MESSAGE: dict[Severity, str] = {
    Severity.NORMAL: "Volante em repouso",
    Severity.WARNING: "Atenção — vibração leve de alerta",
    Severity.ALERT: "FADIGA — vibração forte no volante!",
}

#: Frames consecutivos em que a intensidade satura no máximo da faixa.
SATURATION_FRAMES = 40
#: Faixa de frequência do motor de vibração (Hz), interpolada pela intensidade.
FREQ_MIN_HZ = 8.0
FREQ_MAX_HZ = 55.0


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


# --- coerção / normalização de entrada -------------------------------------

def normalize_severity(raw: str | None) -> Severity:
    """Converte uma string crua numa ``Severity`` válida (fallback NORMAL)."""
    value = (raw or "").strip().lower()
    if value in frozenset(Severity):
        return Severity(value)
    return Severity.NORMAL


def coerce_event_type(raw: str | None) -> EventType:
    """Converte uma string crua num ``EventType`` válido (fallback ALERT)."""
    value = (raw or "").strip().lower()
    if value in frozenset(EventType):
        return EventType(value)
    return EventType.ALERT


# --- mapeamento severidade → atuador ---------------------------------------

@dataclass(frozen=True, slots=True)
class VibrationProfile:
    """Resultado imutável do mapeamento severidade → atuador."""

    severity: Severity
    intensity: float
    frequency_hz: float
    pattern: VibrationPattern
    vibrating: bool
    message: str


def intensity_for(severity: Severity, consecutive_frames: int = 0) -> float:
    """Intensidade 0–1 a partir da severidade + tempo sustentado.

    Em warning/alert interpola linearmente de base→max conforme
    ``consecutive_frames`` cresce até ``SATURATION_FRAMES``.
    """
    severity = normalize_severity(severity)
    base = _BASE_INTENSITY[severity]
    top = _MAX_INTENSITY[severity]
    if top <= base:
        return base
    ramp = _clamp(consecutive_frames / SATURATION_FRAMES, 0.0, 1.0)
    return round(base + (top - base) * ramp, 3)


def frequency_for(intensity: float) -> float:
    """Frequência do motor (Hz) proporcional à intensidade."""
    intensity = _clamp(intensity, 0.0, 1.0)
    if intensity <= 0.0:
        return 0.0
    return round(FREQ_MIN_HZ + (FREQ_MAX_HZ - FREQ_MIN_HZ) * intensity, 1)


def pattern_for(severity: Severity) -> VibrationPattern:
    return _PATTERN[normalize_severity(severity)]


def message_for(severity: Severity) -> str:
    return _MESSAGE[normalize_severity(severity)]


def build_profile(severity: Severity, consecutive_frames: int = 0) -> VibrationProfile:
    """Constrói o perfil de vibração completo para uma severidade."""
    severity = normalize_severity(severity)
    intensity = intensity_for(severity, consecutive_frames)
    return VibrationProfile(
        severity=severity,
        intensity=intensity,
        frequency_hz=frequency_for(intensity),
        pattern=pattern_for(severity),
        vibrating=intensity > 0.0,
        message=message_for(severity),
    )


# --- regra de decaimento (TTL) ---------------------------------------------

def cooled_down(
    *,
    vibrating: bool,
    seconds_since_event: float | None,
    ttl_seconds: float,
) -> bool:
    """True se o volante deveria voltar ao repouso por falta de eventos.

    Evita um volante "travado" vibrando para sempre se o detector parar de
    enviar eventos no meio de um alerta (queda de conexão, processo morto).
    """
    if not vibrating or seconds_since_event is None:
        return False
    return seconds_since_event > ttl_seconds
