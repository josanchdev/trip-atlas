"""El corazón de M0: separar hashtags pegados y decidir cuáles nombran un sitio.

Si tocas los costes de `hashtag.py`, estos tests son el aviso de que has roto
algo. Los casos vienen de hashtags reales, no inventados.
"""

from __future__ import annotations

import pytest

from extractor.resolvers.hashtag import HashtagResolver, is_distinctive, segment


@pytest.mark.parametrize(
    ("blob", "expected"),
    [
        # El caso de KICKOFF.md §3.
        ("luxchongzuo", ["lux", "chongzuo"]),
        ("luxchongzuoresort", ["lux", "chongzuo", "resort"]),
        # Las mayúsculas del autor mandan sobre cualquier adivinanza mía.
        ("LuxChongzuo", ["lux", "chongzuo"]),
        ("VisitJapan", ["visit", "japan"]),
        # Un nombre transliterado se queda entero en vez de deshacerse en
        # sílabas que existen en el diccionario.
        ("fushimiinari", ["fushimiinari"]),
        ("zhangjiajie", ["zhangjiajie"]),
        ("bukchonhanok", ["bukchon", "hanok"]),
        # Palabras corrientes: aquí sí hay que cortar.
        ("teamlabplanets", ["team", "lab", "planets"]),
        ("beautifulplaces", ["beautiful", "places"]),
        ("streetfoodbangkok", ["street", "food", "bangkok"]),
        ("casabatllo", ["casa", "batllo"]),
    ],
)
def test_segment(blob: str, expected: list[str]) -> None:
    assert segment(blob) == expected


def test_distinctive_separa_nombre_de_tema() -> None:
    # Lo que no sé explicar ni como palabra corriente ni como topónimo fichado.
    assert is_distinctive("gwangjang")
    assert is_distinctive("fushimiinari")
    assert is_distinctive("lux")
    # Vocabulario corriente: describe el vídeo, no nombra el sitio.
    assert not is_distinctive("food")
    assert not is_distinctive("beautiful")
    # Topónimos que ya conozco: sitúan, tampoco nombran. `#luxchongzuo` sigue
    # siendo un nombre porque "lux" acompaña a "chongzuo"; `#tokyofood` no.
    assert not is_distinctive("tokyo")
    assert not is_distinctive("japan")
    assert not is_distinctive("chongzuo")


class FakeCtx:
    """Un contexto con el texto ya puesto, sin red ni yt-dlp."""

    def __init__(self, *texts: str) -> None:
        self._texts = list(texts)

    def texts(self) -> list[str]:
        return self._texts


def resolve(*texts: str):
    return HashtagResolver().resolve(FakeCtx(*texts))  # type: ignore[arg-type]


def test_caso_conocido_luxchongzuo() -> None:
    partial = resolve("The most beautiful hotel in China #luxchongzuo")
    assert partial is not None
    assert partial.name == "Lux Chongzuo"
    assert partial.city == "Chongzuo"
    assert partial.country == "China"
    # Un topónimo fichado dentro del hashtag sube la confianza, pero el 0.8 que
    # pide KICKOFF.md se alcanza confirmando con el geocoder, no adivinando.
    assert partial.conf == pytest.approx(0.75)


def test_hashtag_tematico_situa_pero_no_nombra() -> None:
    partial = resolve("dónde comer #tokyofood #foryoupage")
    assert partial is not None
    assert partial.name is None
    assert partial.city == "Tokio"
    assert partial.country == "Japón"
    assert partial.cat == "food"


def test_hashtags_de_alcance_se_ignoran() -> None:
    assert resolve("qué sitio #fyp #viral #parati #travel") is None


def test_sin_hashtags_no_hay_parcial() -> None:
    assert resolve("un vídeo sin etiquetas") is None


def test_tipo_de_sitio_dentro_del_hashtag_sube_la_confianza() -> None:
    con_resort = resolve("#luxchongzuoresort")
    solo_nombre = resolve("#luxchongzuo")
    assert con_resort is not None and solo_nombre is not None
    assert con_resort.name == "Lux Chongzuo Resort"
    assert con_resort.cat == "hotel"
    assert con_resort.conf > solo_nombre.conf


def test_conectores_en_minuscula() -> None:
    partial = resolve("#mercadodegwangjang")
    assert partial is not None
    assert partial.name is not None
    assert partial.name.startswith("Mercado ")
