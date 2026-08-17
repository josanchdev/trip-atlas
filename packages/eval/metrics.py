"""Cómo se cuenta un acierto.

El criterio del nombre es lo delicado. `#luxchongzuo` da "Lux Chongzuo" y la
respuesta correcta es "LUX Chongzuo Resort": las mayúsculas de marca y el tipo
de establecimiento los añade el geocoder, no el hashtag. Contar eso como fallo
mide el geocoder que aún no existe, no el resolver que sí.

Por eso se cuentan dos cosas por separado: el acierto exacto y el acierto
normalizado. El gate del 80% de CLAUDE.md se mide sobre el normalizado, y el
exacto queda a la vista para ver cuánto falta.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Literal

from extractor.lexicon import VENUE_WORDS
from extractor.resolvers.hashtag import CONNECTORS

NameVerdict = Literal["exact", "normalized", "miss", "missing", "unspecified"]

#: Radio de la Tierra en kilómetros.
EARTH_KM = 6371.0088

#: Lo que CLAUDE.md considera "coordenada buena".
COORD_TOLERANCE_KM = 2.0

#: El gate: por debajo de esto, se para el proyecto.
NAME_GATE = 0.80


def tokens(name: str) -> list[str]:
    """Palabras comparables de un nombre: sin acentos, signos ni enlaces."""
    plain = unicodedata.normalize("NFD", name)
    plain = "".join(c for c in plain if unicodedata.category(c) != "Mn")
    words = re.findall(r"[a-z0-9]+", plain.casefold())
    return [w for w in words if w not in CONNECTORS]


def name_match(got: str | None, expected: str | None) -> NameVerdict:
    """Compara el nombre extraído con el correcto.

    * `exact` — igual salvo espacios y mayúsculas.
    * `normalized` — el mismo sitio con más o menos palabras de relleno:
      "Lux Chongzuo" contra "LUX Chongzuo Resort".
    * `miss` — otro sitio, o ninguno.
    """
    if expected is None:
        return "unspecified"
    if got is None:
        return "missing"

    got_words, expected_words = tokens(got), tokens(expected)
    # Guiones, acentos y enlaces son tipografía, no identidad: "Senso-ji" y
    # "Sensoji" son el mismo templo, y "Mercado de Gwangjang" el mismo mercado
    # que "Mercado Gwangjang".
    if "".join(got_words) == "".join(expected_words):
        return "exact"

    got_tokens, expected_tokens = set(got_words), set(expected_words)
    if not got_tokens or not expected_tokens:
        return "miss"

    # Uno tiene que estar contenido en el otro: sobrar "resort" se perdona,
    # cambiar de sitio no.
    if not (got_tokens <= expected_tokens or expected_tokens <= got_tokens):
        return "miss"
    # Y lo que comparten no puede ser solo el tipo de establecimiento: "Hotel
    # Bonito" y "Hotel Feo" comparten "hotel" y no son el mismo sitio.
    if not (got_tokens & expected_tokens) - VENUE_WORDS:
        return "miss"
    return "normalized"


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distancia sobre la esfera entre dos coordenadas."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(a))
