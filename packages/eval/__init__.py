"""Evaluación de la cadena de extracción sobre un set de URLs reales."""

from __future__ import annotations

from .metrics import NAME_GATE, distance_km, name_match
from .schema import Expected, Fixture, load

__all__ = ["load", "Fixture", "Expected", "name_match", "distance_km", "NAME_GATE"]
