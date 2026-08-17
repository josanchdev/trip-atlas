"""Esquema de los fixtures de evaluación.

Un fixture es una URL tuya con el JSON correcto escrito a mano. El fichero de
datos vive en `packages/eval/fixtures/` y está en `.gitignore`: las URLs son
privadas y no se versionan. Aquí solo está la forma.

Formato: JSON Lines, un fixture por línea. Ver `fixtures.example.jsonl`.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from extractor.models import Category

#: Donde el runner busca los fixtures si no le dices otra cosa.
DEFAULT_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "urls.jsonl"


class Expected(BaseModel):
    """Lo que debería salir. Lo que no sepas, déjalo a `null`."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    cat: Category | None = None
    city: str | None = None
    country: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class Fixture(BaseModel):
    """Una URL del set de evaluación con su respuesta correcta."""

    model_config = ConfigDict(extra="forbid")

    url: str
    expected: Expected
    #: Descripción pegada a mano, para poder medir sin depender de la red.
    text: str | None = None
    #: Para ti: por qué este caso está en el set y qué se supone que prueba.
    note: str | None = None
    #: Casos que sabes que fallan y no quieres que ensucien la señal todavía.
    skip: bool = False


def load(path: Path) -> list[Fixture]:
    """Lee un `.jsonl` de fixtures y valida cada línea."""
    if not path.exists():
        raise FileNotFoundError(
            f"No encuentro {path}. Copia fixtures.example.jsonl a "
            f"{path.parent / path.name} y mete tus URLs; esa carpeta no se versiona."
        )

    fixtures: list[Fixture] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not (stripped := line.strip()) or stripped.startswith("//"):
            continue
        try:
            fixtures.append(Fixture.model_validate(json.loads(stripped)))
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"{path}:{number} no es un fixture válido: {exc}") from exc
    return fixtures
