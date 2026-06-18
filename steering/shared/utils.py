"""Helpers genéricos do app — coerção de tipos defensiva.

Sem regra de negócio (isso é do ``domain``) e sem Django. Servem para
sanear o payload cru que chega do detector antes de virar um modelo.
"""
from __future__ import annotations

from typing import Any


def coerce_float(value: Any, default: float = 0.0) -> float:
    """Converte para float; devolve ``default`` se não der."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def coerce_int(value: Any, default: int = 0) -> int:
    """Converte para int; devolve ``default`` se não der."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clamp(value: float, lo: float, hi: float) -> float:
    """Limita ``value`` ao intervalo [lo, hi]."""
    return max(lo, min(hi, value))
