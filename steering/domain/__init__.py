"""Núcleo de domínio do simulador de volante.

Camada **pura**: não importa Django nem nada de I/O. Contém as enumerações
e as regras de negócio que traduzem fadiga → vibração háptica. Tudo aqui é
testável sem banco, sem HTTP e sem o framework.

Regra de dependência: ``domain`` não depende de ninguém do app; as outras
camadas (models, services, selectors, views) é que dependem dele.
"""
from steering.domain.enums import EventType, Severity, VibrationPattern
from steering.domain.vibration import (
    FREQ_MAX_HZ,
    FREQ_MIN_HZ,
    SATURATION_FRAMES,
    VibrationProfile,
    build_profile,
    cooled_down,
    coerce_event_type,
    frequency_for,
    intensity_for,
    message_for,
    normalize_severity,
    pattern_for,
)

__all__ = [
    "Severity",
    "VibrationPattern",
    "EventType",
    "VibrationProfile",
    "build_profile",
    "intensity_for",
    "frequency_for",
    "pattern_for",
    "message_for",
    "normalize_severity",
    "coerce_event_type",
    "cooled_down",
    "SATURATION_FRAMES",
    "FREQ_MIN_HZ",
    "FREQ_MAX_HZ",
]
