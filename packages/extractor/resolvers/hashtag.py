"""Resolver `hashtag`: el nombre del sitio suele estar camuflado ahí.

`#luxchongzuo` → `LUX Chongzuo`. Nadie escribe el nombre del hotel en la
descripción, pero casi todo el mundo lo pone de hashtag pegado y en minúsculas.

Separar eso es un problema de segmentación, no de expresiones regulares:
`luxchongzuo` se puede cortar de veinte formas y hay que elegir la buena. Se
resuelve con programación dinámica sobre frecuencias de palabra reales
(`wordfreq`), con un coste por token que castiga tanto trocear de más como
tragarse dos palabras juntas.

Lo que hace que esto funcione en nombres propios es aceptar tokens
desconocidos: `chongzuo` no está en ningún diccionario, y precisamente por eso
es un candidato a nombre propio y no a palabra de relleno.
"""

from __future__ import annotations

import re
from functools import lru_cache

from wordfreq import zipf_frequency

from ..lexicon import (
    CITY_HINTS,
    COUNTRY_ALIASES,
    HASHTAG_STOPWORDS,
    VENUE_WORDS,
    find_city,
    fold,
    guess_category,
)
from ..models import PartialPlace
from .base import Ctx

# ── coste de segmentación ───────────────────────────────────────────
# Ajustado para que "lux" (zipf 3.33) se separe de "chongzuo" (desconocida) y
# para que "chongzuo" no se parta en "chong" + "zuo". Los tests de
# `tests/test_hashtag.py` fijan ese comportamiento: si tocas estos números,
# se caen.

BOUNDARY_COST = 1.5  #: peaje por token, para no trocear de más
UNKNOWN_BASE = 3.0  #: lo que cuesta admitir un token que no es palabra
UNKNOWN_PER_CHAR = 2.6  #: y lo que cuesta cada letra suya
MIN_ZIPF = 2.8  #: por debajo de esto no lo considero una palabra
GAZETTEER_ZIPF = 4.5  #: los topónimos que conozco valen como palabra común
MAX_TOKEN = 24

#: Recargo para palabras cortas. Son las que más daño hacen: "fu", "shi", "mi",
#: "in" y "ari" existen las cinco en el diccionario, así que sin este recargo
#: `fushimiinari` se deshace en cinco pedazos en vez de quedarse entero. Dentro
#: de un hashtag pegado, una palabra de una o dos letras casi nunca es real.
SHORT_WORD_PENALTY = {1: 9.0, 2: 6.0, 3: 2.0}

#: Un token con esta frecuencia es vocabulario corriente, no un nombre propio.
COMMON_ZIPF = 4.0

# ── confianzas ──────────────────────────────────────────────────────
NAME_BASE_CONF = 0.5
GAZETTEER_BONUS = 0.2  #: el hashtag contiene un topónimo que conozco
VENUE_BONUS = 0.1  #: …o un tipo de establecimiento
MULTIWORD_BONUS = 0.05
CAMEL_BONUS = 0.1  #: #LuxChongzuo viene ya separado por el autor
NAME_CONF_CAP = 0.85
CITY_CONF = 0.75

_HASHTAG = re.compile(r"#([\w]+)", re.UNICODE)
_CAMEL_SPLIT = re.compile(r"(?<=[a-záéíóúñü])(?=[A-ZÁÉÍÓÚÑÜ])|(?<=[A-ZÁÉÍÓÚÑÜ]{2})(?=[A-ZÁÉÍÓÚÑÜ][a-z])")

#: Topónimos y tipos de sitio que trato como palabras aunque no lo sean.
_GAZETTEER: frozenset[str] = frozenset(CITY_HINTS) | frozenset(COUNTRY_ALIASES) | VENUE_WORDS


@lru_cache(maxsize=8192)
def word_cost(token: str) -> tuple[float, bool]:
    """Coste de aceptar `token` como una pieza, y si es palabra conocida."""
    if token in _GAZETTEER:
        return BOUNDARY_COST + (9.0 - GAZETTEER_ZIPF), True
    zipf = max(zipf_frequency(token, "en"), zipf_frequency(token, "es"))
    if zipf >= MIN_ZIPF:
        penalty = SHORT_WORD_PENALTY.get(len(token), 0.0)
        return BOUNDARY_COST + (9.0 - zipf) + penalty, True
    return BOUNDARY_COST + UNKNOWN_BASE + UNKNOWN_PER_CHAR * len(token), False


def segment(blob: str) -> list[str]:
    """Parte una cadena pegada en las palabras que la componen.

    `luxchongzuo` → `["lux", "chongzuo"]`. Si la cadena ya viene separada por
    mayúsculas (`LuxChongzuo`) se respeta ese corte, que lo puso una persona y
    siempre es mejor que el que adivine yo.
    """
    if camel := [p for p in _CAMEL_SPLIT.split(blob) if p]:
        if len(camel) > 1:
            return [p.lower() for p in camel]

    text = fold(blob)
    if not text:
        return []

    # best[i] = coste mínimo de segmentar text[:i]
    best = [0.0] + [float("inf")] * len(text)
    cut = [0] * (len(text) + 1)
    for end in range(1, len(text) + 1):
        for start in range(max(0, end - MAX_TOKEN), end):
            if best[start] == float("inf"):
                continue
            cost = best[start] + word_cost(text[start:end])[0]
            if cost < best[end]:
                best[end] = cost
                cut[end] = start

    tokens: list[str] = []
    end = len(text)
    while end > 0:
        start = cut[end]
        tokens.append(text[start:end])
        end = start
    return tokens[::-1]


def is_distinctive(token: str) -> bool:
    """¿Este token puede ser parte del nombre propio de un sitio?

    Ni vocabulario corriente ("food", "beautiful") ni un topónimo que ya tengo
    fichado ("tokyo"): eso describe dónde y de qué va el vídeo, no cómo se
    llama el sitio. Lo que queda — `chongzuo`, `gwangjang`, `lux` — es lo que
    de verdad nombra.
    """
    if token in CITY_HINTS or token in COUNTRY_ALIASES:
        return False
    if len(token) < 3:
        return False
    return max(zipf_frequency(token, "en"), zipf_frequency(token, "es")) < COMMON_ZIPF


class HashtagResolver:
    """Nombres propios escondidos en los hashtags."""

    name = "hashtag"

    def resolve(self, ctx: Ctx) -> PartialPlace | None:
        tags = _collect_tags(ctx.texts())
        if not tags:
            return None

        every_token: list[str] = []
        best: tuple[float, str, list[str]] | None = None
        for tag in tags:
            if fold(tag) in HASHTAG_STOPWORDS or len(tag) < 4 or tag.isdigit():
                continue
            tokens = segment(tag)
            if not tokens or any(token in HASHTAG_STOPWORDS for token in tokens):
                continue
            every_token.extend(tokens)
            scored = _score(tag, tokens)
            if scored and (best is None or scored[0] > best[0]):
                best = scored

        claims: dict[str, object] = {}
        field_conf: dict[str, float] = {}

        if best is not None:
            conf, display, _ = best
            claims["name"] = display
            field_conf["name"] = conf

        # La ciudad y la categoría salen de todos los hashtags, no solo del que
        # da el nombre: #luxchongzuo nombra y #chinatravel sitúa.
        if hint := find_city(every_token):
            claims["city"], claims["country"] = hint
            field_conf["city"] = field_conf["country"] = CITY_CONF
        if guessed := guess_category(" ".join(every_token)):
            claims["cat"], field_conf["cat"] = guessed

        if not claims:
            return None

        return PartialPlace(
            source=self.name,
            conf=field_conf.get("name", 0.0),
            field_conf=field_conf,
            **claims,  # type: ignore[arg-type]
        )


def _collect_tags(texts: list[str]) -> list[str]:
    seen: list[str] = []
    for text in texts:
        for raw in _HASHTAG.findall(text):
            if raw not in seen:
                seen.append(raw)
    return seen


def _score(raw: str, tokens: list[str]) -> tuple[float, str, list[str]] | None:
    """Puntúa un hashtag ya separado como candidato a nombre de sitio."""
    # Sin un token distintivo, el hashtag describe el tema del vídeo
    # (#beautifulplaces, #tokyofood), no cómo se llama el sitio.
    if not any(is_distinctive(token) for token in tokens):
        return None

    conf = NAME_BASE_CONF
    if any(token in CITY_HINTS or token in COUNTRY_ALIASES for token in tokens):
        conf += GAZETTEER_BONUS
    if any(token in VENUE_WORDS for token in tokens):
        conf += VENUE_BONUS
    if len(tokens) > 1:
        conf += MULTIWORD_BONUS
    if _CAMEL_SPLIT.search(raw):
        conf += CAMEL_BONUS

    return min(conf, NAME_CONF_CAP), _display(tokens), tokens


#: Enlaces que van en minúscula dentro de un nombre: "Mercado de Gwangjang".
CONNECTORS = frozenset({"de", "del", "la", "el", "los", "las", "en", "y", "of", "the", "and", "a"})


def _display(tokens: list[str]) -> str:
    """`["lux", "chongzuo"]` → `"Lux Chongzuo"`.

    Las mayúsculas reales del nombre ("LUX") no se pueden deducir de un hashtag
    escrito en minúsculas. Recuperarlas es trabajo del geocoder, cuando llegue.
    """
    words = []
    for position, token in enumerate(tokens):
        if position and token in CONNECTORS:
            words.append(token)
        else:
            words.append(token[:1].upper() + token[1:])
    return " ".join(words)
