"""La cadena real, de URL a ficha, sin red.

Es el caso de KICKOFF.md §3 pasado por los resolvers de verdad: si esto se
rompe, M0 está roto.
"""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from extractor import chain
from extractor.cli import app
from extractor.resolvers import Ctx

CAPTION = "The most beautiful hotel in China #luxchongzuo"


def extract(text: str, url: str = "https://vm.tiktok.com/ZN88TsHhc/"):
    return chain.run(url, ctx=Ctx(url, offline=True, seed_text=text))


def test_caso_conocido_de_kickoff() -> None:
    place = extract(CAPTION)

    assert place.name == "Lux Chongzuo"
    assert place.cat == "hotel"
    assert place.city == "Chongzuo"
    assert place.country == "China"
    assert place.conf == pytest.approx(0.75)
    assert not place.needs_review
    # Se resuelve en la capa de hashtags, sin tocar el vídeo.
    assert place.provenance["name"].source == "hashtag"
    assert place.provenance["cat"].source == "caption"


def test_sin_coordenadas_hasta_que_haya_geocoder() -> None:
    """M0 no inventa lat/lng: un hueco honesto es mejor que un punto falso."""
    place = extract(CAPTION)
    assert place.lat is None
    assert place.lng is None


def test_video_de_varios_sitios_situa_pero_no_nombra() -> None:
    place = extract("No te pierdas estas actividades en China #chinatravel #fyp")

    assert place.name is None
    assert place.country == "China"
    assert place.cat == "nature"
    assert place.needs_review, "sin nombre, a la bandeja de revisión"


def test_cli_imprime_json_valido() -> None:
    result = CliRunner().invoke(
        app, ["extract", "https://vm.tiktok.com/ZN88TsHhc/", "--offline", "--text", CAPTION]
    )

    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["name"] == "Lux Chongzuo"
    # Sin --trace la salida es la ficha, sin la fontanería.
    assert "provenance" not in data
    assert "resolvers_run" not in data


def test_cli_sale_con_error_si_no_hay_nombre() -> None:
    result = CliRunner().invoke(
        app, ["extract", "https://vm.tiktok.com/XX/", "--offline", "--text", "un vídeo cualquiera"]
    )

    assert result.exit_code == 1
    assert json.loads(result.stdout)["needs_review"] is True


def test_cli_con_trace_enseña_de_dónde_sale_cada_campo() -> None:
    result = CliRunner().invoke(
        app,
        ["extract", "https://vm.tiktok.com/ZN88TsHhc/", "--offline", "--trace", "--text", CAPTION],
    )

    data = json.loads(result.stdout)
    assert data["provenance"]["name"]["source"] == "hashtag"
    assert data["resolvers_run"] == ["caption", "hashtag"]


@pytest.mark.parametrize(
    ("crudo", "limpio"),
    [
        (
            "https://www.tiktok.com/@murxldn/video/7659073867826220291?_r=1&_t=ZN-98xVCnAwCyk",
            "https://www.tiktok.com/@murxldn/video/7659073867826220291",
        ),
        # La misma URL compartida dos veces tiene que quedar igual.
        (
            "https://www.tiktok.com/@murxldn/video/7659073867826220291?_t=OTRO#frag",
            "https://www.tiktok.com/@murxldn/video/7659073867826220291",
        ),
        ("https://vm.tiktok.com/ZN88TsHhc/", "https://vm.tiktok.com/ZN88TsHhc"),
        # Lo que no es una URL se devuelve tal cual, sin reventar.
        ("no soy una url", "no soy una url"),
    ],
)
def test_canonicalize(crudo: str, limpio: str) -> None:
    from extractor.resolvers.base import canonicalize

    assert canonicalize(crudo) == limpio
