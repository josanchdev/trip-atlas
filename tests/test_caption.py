"""Resolver `caption`, con el volcado de yt-dlp simulado.

No hay red en los tests: se le da a `Ctx` el diccionario que devolvería yt-dlp.
"""

from __future__ import annotations

import pytest

from extractor.resolvers.caption import CaptionResolver

# Volcado recortado del vídeo de KICKOFF.md §3.
DUMP = {
    "description": "The most beautiful hotel in China #luxchongzuo #travel",
    "uploader": "murxldn",
    "like_count": 396100,
    "webpage_url": "https://www.tiktok.com/@murxldn/video/7000000000000000000",
}


class FakeCtx:
    def __init__(self, dump: dict | None) -> None:
        self._dump = dump
        self.contributed: list[str] = []

    def ytdlp(self) -> dict | None:
        return self._dump

    def contribute_text(self, text: str | None) -> None:
        if text:
            self.contributed.append(text)

    def texts(self) -> list[str]:
        return list(self.contributed)


def test_metadatos_del_volcado() -> None:
    ctx = FakeCtx(DUMP)
    partial = CaptionResolver().resolve(ctx)  # type: ignore[arg-type]

    assert partial is not None
    assert partial.author == "murxldn"
    assert partial.likes == 396100
    assert partial.url.endswith("/video/7000000000000000000")
    assert partial.conf_for("author") == pytest.approx(0.95)


def test_deja_la_descripcion_en_el_bote_comun() -> None:
    """Es lo que permite que `hashtag` no vuelva a llamar a yt-dlp."""
    ctx = FakeCtx(DUMP)
    CaptionResolver().resolve(ctx)  # type: ignore[arg-type]
    assert ctx.texts() == [DUMP["description"]]


def test_categoria_y_pais_del_texto() -> None:
    partial = CaptionResolver().resolve(FakeCtx(DUMP))  # type: ignore[arg-type]
    assert partial is not None
    assert partial.cat == "hotel"
    assert partial.country == "China"


def test_no_se_inventa_el_nombre() -> None:
    """"The most beautiful hotel" está en mayúscula por gramática, no por serlo."""
    partial = CaptionResolver().resolve(FakeCtx(DUMP))  # type: ignore[arg-type]
    assert partial is not None
    assert partial.name is None
    assert partial.conf == 0.0


def test_nombre_cuando_viene_escrito_con_su_tipo_de_sitio() -> None:
    dump = DUMP | {"description": "Nos quedamos en el LUX Chongzuo Resort y fue una locura"}
    partial = CaptionResolver().resolve(FakeCtx(dump))  # type: ignore[arg-type]
    assert partial is not None
    assert partial.name == "LUX Chongzuo Resort"
    assert partial.conf == pytest.approx(0.8)


def test_la_nota_va_sin_hashtags_ni_enlaces() -> None:
    dump = DUMP | {
        "description": "Vistas increíbles desde la habitación #luxchongzuo https://t.co/x @amigo"
    }
    partial = CaptionResolver().resolve(FakeCtx(dump))  # type: ignore[arg-type]
    assert partial is not None
    assert partial.note == "Vistas increíbles desde la habitación"


def test_sin_volcado_no_hay_parcial() -> None:
    assert CaptionResolver().resolve(FakeCtx(None)) is None  # type: ignore[arg-type]


def test_video_generico_situa_sin_nombrar() -> None:
    """El caso de "no te pierdas estas actividades en China"."""
    dump = DUMP | {"description": "No te pierdas estas actividades en China #chinatravel"}
    partial = CaptionResolver().resolve(FakeCtx(dump))  # type: ignore[arg-type]
    assert partial is not None
    assert partial.name is None
    assert partial.country == "China"
    assert partial.cat == "nature"


def test_url_sin_el_rastro_de_la_comparticion() -> None:
    """`?_r=1&_t=…` cambia en cada compartición y rompería la deduplicación."""
    dump = DUMP | {
        "webpage_url": "https://www.tiktok.com/@murxldn/video/7659073867826220291?_r=1&_t=ZN-98xVCnAwCyk"
    }
    partial = CaptionResolver().resolve(FakeCtx(dump))  # type: ignore[arg-type]
    assert partial is not None
    assert partial.url == "https://www.tiktok.com/@murxldn/video/7659073867826220291"
