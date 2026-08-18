"""Runner y métricas de evaluación.

Sin fixtures reales: los de aquí son inventados. Los tuyos no se versionan.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.metrics import COORD_TOLERANCE_KM, distance_km, name_match
from eval.runner import evaluate
from eval.schema import Fixture, load


@pytest.mark.parametrize(
    ("got", "expected", "verdict"),
    [
        ("LUX Chongzuo Resort", "LUX Chongzuo Resort", "exact"),
        ("lux chongzuo resort", "LUX Chongzuo Resort", "exact"),
        # Lo que de verdad produce M0: le falta el sufijo que pone el geocoder.
        ("Lux Chongzuo", "LUX Chongzuo Resort", "normalized"),
        ("Mercado de Gwangjang", "Mercado Gwangjang", "exact"),
        ("Senso-ji", "Sensoji", "exact"),
        # Otro sitio es otro sitio.
        ("Lux Guilin", "LUX Chongzuo Resort", "miss"),
        # Compartir solo el tipo de establecimiento no es acertar.
        ("Hotel Bonito", "Hotel Feo", "miss"),
        (None, "LUX Chongzuo Resort", "missing"),
        ("Lo que sea", None, "unspecified"),
    ],
)
def test_name_match(got: str | None, expected: str | None, verdict: str) -> None:
    assert name_match(got, expected) == verdict


def test_distancia() -> None:
    # Chongzuo contra un punto a un par de kilómetros.
    assert distance_km(22.7062, 106.9139, 22.7062, 106.9139) == pytest.approx(0.0)
    cerca = distance_km(22.7062, 106.9139, 22.7150, 106.9139)
    assert 0.9 < cerca < 1.1
    assert cerca <= COORD_TOLERANCE_KM


def test_load_valida_y_salta_comentarios(tmp_path: Path) -> None:
    path = tmp_path / "urls.jsonl"
    path.write_text(
        '// un comentario\n\n{"url":"https://x/","expected":{"name":"Algo"}}\n',
        encoding="utf-8",
    )
    fixtures = load(path)
    assert len(fixtures) == 1
    assert fixtures[0].expected.name == "Algo"


def test_load_avisa_de_donde_esta_el_error(tmp_path: Path) -> None:
    path = tmp_path / "urls.jsonl"
    path.write_text('{"url":"https://x/","expected":{"cat":"castillo"}}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="urls.jsonl:1"):
        load(path)


def test_load_explica_qué_hacer_si_no_hay_fixtures(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="fixtures.example.jsonl"):
        load(tmp_path / "no-existe.jsonl")


def test_evaluate_mide_el_caso_conocido() -> None:
    fixtures = [
        Fixture(
            url="https://vm.tiktok.com/ZN88TsHhc/",
            text="The most beautiful hotel in China #luxchongzuo",
            expected={"name": "LUX Chongzuo Resort", "cat": "hotel", "country": "China"},
        )
    ]
    report = evaluate(fixtures, offline=True)

    assert report.outcomes[0].name == "normalized"
    assert report.name_rate == 1.0
    assert report.cat_rate == 1.0
    assert report.country_rate == 1.0
    assert report.passes_gate
    # Sin geocoder no hay coordenada que medir, y eso no es un 0%.
    assert report.coords_measured == 0


def test_evaluate_respeta_skip() -> None:
    fixtures = [
        Fixture(url="https://x/", text="#luxchongzuo", expected={"name": "Lux Chongzuo"}, skip=True)
    ]
    assert evaluate(fixtures, offline=True).outcomes == []


def test_gate_falla_si_el_nombre_no_llega() -> None:
    fixtures = [
        Fixture(url=f"https://x/{i}", text="un vídeo cualquiera", expected={"name": "Algo"})
        for i in range(5)
    ]
    report = evaluate(fixtures, offline=True)
    assert report.name_rate == 0.0
    assert not report.passes_gate


# ── seed: de la exportación de TikTok a un esqueleto de fixtures ────


def test_seed_lee_una_lista_de_urls(tmp_path: Path) -> None:
    from eval.runner import _read_urls

    path = tmp_path / "urls.txt"
    path.write_text(
        "// un comentario\n"
        "https://vm.tiktok.com/AAA/\n"
        "\n"
        "https://www.tiktok.com/@alguien/video/123\n"
        "esto no es una url\n",
        encoding="utf-8",
    )
    assert _read_urls(path) == [
        "https://vm.tiktok.com/AAA",
        "https://www.tiktok.com/@alguien/video/123",
    ]


def test_seed_encuentra_los_enlaces_en_el_json_de_exportacion(tmp_path: Path) -> None:
    """El formato cambia de un año a otro, así que se busca por todo el árbol."""
    from eval.runner import _read_urls

    path = tmp_path / "user_data.json"
    path.write_text(
        json.dumps(
            {
                "Activity": {
                    "Favorite Videos": {
                        "FavoriteVideoList": [
                            {"Date": "2026-01-01", "Link": "https://www.tiktok.com/@a/video/1"},
                            {"Date": "2026-01-02", "Link": "https://www.tiktok.com/@b/video/2"},
                        ]
                    },
                    "Otra Cosa": {"Lista": [{"url": "https://ejemplo.com/nada"}]},
                }
            }
        ),
        encoding="utf-8",
    )
    assert sorted(_read_urls(path)) == [
        "https://www.tiktok.com/@a/video/1",
        "https://www.tiktok.com/@b/video/2",
    ]


def test_seed_deduplica_por_url_canonica(tmp_path: Path) -> None:
    """El mismo vídeo compartido dos veces trae rastros distintos."""
    from eval.runner import _read_urls

    path = tmp_path / "urls.txt"
    path.write_text(
        "https://www.tiktok.com/@a/video/1?_r=1&_t=XXX\n"
        "https://www.tiktok.com/@a/video/1?_r=1&_t=YYY\n",
        encoding="utf-8",
    )
    assert _read_urls(path) == ["https://www.tiktok.com/@a/video/1"]
