"""Enumerações canônicas do domínio — strings puras, sem Django.

São a *única fonte da verdade* dos valores. Os modelos (camada de
persistência) reaproveitam estes valores e adicionam os rótulos de exibição
em pt-BR; o domínio não conhece rótulos de UI.

Usamos ``StrEnum`` (Python 3.11+): cada membro é também uma ``str``, então
``Severity.ALERT == "alert"`` é verdadeiro e a serialização para o ORM/JSON
é transparente.
"""
from __future__ import annotations

from enum import StrEnum


class Severity(StrEnum):
    """Severidade de fadiga reportada pelo detector."""

    NORMAL = "normal"
    WARNING = "warning"
    ALERT = "alert"


class VibrationPattern(StrEnum):
    """Padrão físico de acionamento do motor de vibração do volante."""

    OFF = "off"
    PULSE = "pulse"
    CONTINUOUS = "continuous"


class EventType(StrEnum):
    """Tipo de evento recebido do detector (contrato do HttpWebhookSink)."""

    ALERT = "fatigue_alert"
    RECOVERY = "fatigue_recovery"
    STATE = "state"
