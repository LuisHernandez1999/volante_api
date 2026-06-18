"""Casos de uso de leitura (consultas).

Separada dos *services* (escrita) seguindo o padrão services/selectors do
Django styleguide: comandos que mudam estado vivem em ``services.py``;
consultas que só leem vivem aqui. Facilita raciocinar sobre efeitos colaterais.
"""
from __future__ import annotations

from django.db.models import QuerySet

from steering.infrastructure.models import FatigueEvent, SteeringDeviceState

DEFAULT_HISTORY_LIMIT = 25
MAX_HISTORY_LIMIT = 200


def get_device_state() -> SteeringDeviceState:
    """Estado atual do volante (singleton, criado on-demand)."""
    return SteeringDeviceState.load()


def recent_events(limit: int = DEFAULT_HISTORY_LIMIT) -> QuerySet[FatigueEvent]:
    """Últimos eventos recebidos, mais recentes primeiro."""
    limit = max(1, min(limit, MAX_HISTORY_LIMIT))
    return FatigueEvent.objects.all()[:limit]
