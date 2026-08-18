"""Resolver `caption`: los metadatos del vídeo, vía yt-dlp.

`yt-dlp --skip-download --dump-json` da la descripción, el autor y los likes sin
descargar un solo byte de vídeo. De ahí salen casi todos los campos de relleno
de la ficha; el nombre, en cambio, rara vez está escrito tal cual en la
descripción, así que aquí solo se propone cuando hay una señal fuerte y se deja
que `hashtag` haga el trabajo de verdad.

Este resolver también deja la descripción en el bote común del contexto, que es
de donde beben los resolvers de texto que vienen detrás.
"""

from __future__ import annotations

import re

from ..lexicon import VENUE_WORDS, find_city, find_country, fold, guess_category
from ..models import PartialPlace
from .base import Ctx, canonicalize

#: Lo que sale de la API es un hecho, no una estimación.
METADATA_CONF = 0.95
COUNTRY_CONF = 0.75
CITY_CONF = 0.8
#: La descripción cruda es materia prima para la nota, no una nota redactada.
NOTE_CONF = 0.4

#: Un nombre propio escrito con su tipo de establecimiento al lado
#: ("LUX Chongzuo Resort") es tan buena señal como un hashtag.
NAME_WITH_VENUE_CONF = 0.8
NAME_QUOTED_CONF = 0.6
NAME_AFTER_PREPOSITION_CONF = 0.55

#: Arranques de frase que se escriben en mayúscula por gramática, no por ser
#: nombres propios. Sin esto, "The most beautiful hotel" acaba siendo un sitio.
LEADING_STOPWORDS = frozenset(
    {
        "the", "this", "that", "these", "those", "a", "an", "my", "our", "your",
        "i", "we", "you", "it", "there", "here", "when", "if", "best", "most",
        "el", "la", "los", "las", "un", "una", "unos", "unas", "este", "esta",
        "estos", "estas", "ese", "esa", "mi", "mis", "nuestro", "su", "yo",
        "no", "si", "que", "y", "and", "pov", "day", "dia",
    }
)

_QUOTED = re.compile(r"[\"“”«»']([^\"“”«»'\n]{3,60})[\"“”«»']")
_CAP_RUN = re.compile(r"\b([A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü'’&.-]*(?:\s+[A-ZÁÉÍÓÚÑÜ0-9][\wÁÉÍÓÚÑÜáéíóúñü'’&.-]*){0,5})")
_AFTER_PREP = re.compile(
    r"\b(?:at|in|en|de)\s+([A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü'’&.-]*(?:\s+[A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü'’&.-]*){0,4})"
)
_HASHTAG = re.compile(r"#\w+", re.UNICODE)
_MENTION = re.compile(r"@[\w.]+")
_URL = re.compile(r"https?://\S+")


class CaptionResolver:
    """Metadatos oficiales del vídeo. Barato: una llamada, sin descarga."""

    name = "caption"

    def resolve(self, ctx: Ctx) -> PartialPlace | None:
        info = ctx.ytdlp()

        if info is not None:
            description = _first_text(info)
            ctx.contribute_text(description)
        else:
            # Sin metadatos todavía puede haber descripción, si viene pegada a
            # mano. Leer el texto del vídeo es el trabajo de este resolver,
            # dé igual quién lo haya traído.
            description = next(iter(ctx.texts()), None)

        if info is None and description is None:
            return None

        claims: dict[str, object] = {}
        field_conf: dict[str, float] = {}

        def claim(field: str, value: object | None, conf: float) -> None:
            if value is not None:
                claims[field] = value
                field_conf[field] = conf

        if info is not None:
            claim("author", _clean(info.get("uploader") or info.get("channel")), METADATA_CONF)
            claim("likes", _positive_int(info.get("like_count")), METADATA_CONF)
            claim("url", canonicalize(info.get("webpage_url") or ctx.url), METADATA_CONF)

        if description:
            prose = _strip_noise(description)

            if guessed := guess_category(description):
                claim("cat", guessed[0], guessed[1])

            if city_hint := find_city(re.findall(r"[\wÁÉÍÓÚÑÜáéíóúñü]+", description)):
                claim("city", city_hint[0], CITY_CONF)
                claim("country", city_hint[1], CITY_CONF)
            elif country := find_country(description):
                claim("country", country, COUNTRY_CONF)

            if len(prose.split()) >= 4:
                claim("note", prose, NOTE_CONF)

            if found := _find_name(prose):
                claim("name", found[0], found[1])

        if not claims:
            return None

        return PartialPlace(
            source=self.name,
            # El `conf` del parcial es el de su propuesta de nombre: es el único
            # número que mira la regla de parada de la cadena.
            conf=field_conf.get("name", 0.0),
            field_conf=field_conf,
            **claims,  # type: ignore[arg-type]
        )


def _first_text(info: dict) -> str | None:
    for key in ("description", "title", "fulltitle"):
        if value := _clean(info.get(key)):
            return value
    return None


def _clean(value: object) -> str | None:
    if isinstance(value, str) and (stripped := value.strip()):
        return stripped
    return None


def _positive_int(value: object) -> int | None:
    return value if isinstance(value, int) and value >= 0 else None


def _strip_noise(text: str) -> str:
    """La descripción sin hashtags, menciones ni enlaces."""
    without = _URL.sub("", _MENTION.sub("", _HASHTAG.sub("", text)))
    return re.sub(r"\s+", " ", without).strip(" -–—·|,;")


def _find_name(prose: str) -> tuple[str, float] | None:
    """Nombre propio en la descripción, solo si el texto lo sostiene."""
    for run in _CAP_RUN.findall(prose):
        candidate = run.strip(" .,;:-")
        words = candidate.split()
        if len(words) < 2 or fold(words[0]) in LEADING_STOPWORDS:
            continue
        # Un tipo de establecimiento junto a mayúsculas es un nombre casi seguro.
        if any(fold(word) in VENUE_WORDS for word in words):
            return candidate, NAME_WITH_VENUE_CONF

    if quoted := _QUOTED.search(prose):
        candidate = quoted.group(1).strip()
        if len(candidate.split()) <= 8 and fold(candidate) not in LEADING_STOPWORDS:
            return candidate, NAME_QUOTED_CONF

    for run in _AFTER_PREP.findall(prose):
        candidate = run.strip(" .,;:-")
        words = candidate.split()
        if fold(words[0]) in LEADING_STOPWORDS:
            continue
        # "in China" es el país, no el sitio: eso ya lo resuelve el léxico.
        if find_country(candidate) or find_city(words):
            continue
        if len(words) >= 2:
            return candidate, NAME_AFTER_PREPOSITION_CONF

    return None
