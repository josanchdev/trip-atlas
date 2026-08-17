"""Fusión de parciales y regla de parada.

Lo que se comprueba aquí es sobre todo la promesa de diseño: que meter un
resolver nuevo en la cadena no obligue a tocar `reconcile.py`.
"""

from __future__ import annotations

import pytest

from extractor import chain
from extractor.models import REVIEW_THRESHOLD, PartialPlace
from extractor.reconcile import is_settled, reconcile


def test_ficha_vacia_si_no_hay_parciales() -> None:
    place = reconcile([])
    assert place.name is None
    assert place.conf == 0.0
    assert place.cat == "other"
    assert place.needs_review


def test_gana_el_primero_de_la_cadena() -> None:
    place = reconcile(
        [
            PartialPlace(source="caption", conf=0.6, city="Tokio"),
            PartialPlace(source="hashtag", conf=0.6, city="Kioto"),
        ]
    )
    assert place.city == "Tokio"
    assert place.provenance["city"].source == "caption"


def test_un_posterior_adelanta_si_confia_bastante_mas() -> None:
    place = reconcile(
        [
            PartialPlace(source="caption", conf=0.55, name="Hotel Bonito"),
            PartialPlace(source="hashtag", conf=0.75, name="Lux Chongzuo"),
        ]
    )
    assert place.name == "Lux Chongzuo"
    assert place.conf == pytest.approx(0.75)


def test_una_diferencia_pequena_no_rompe_la_prioridad() -> None:
    place = reconcile(
        [
            PartialPlace(source="caption", conf=0.7, name="Hotel Bonito"),
            PartialPlace(source="hashtag", conf=0.75, name="Lux Chongzuo"),
        ]
    )
    assert place.name == "Hotel Bonito"


def test_los_campos_se_mezclan_entre_resolvers() -> None:
    place = reconcile(
        [
            PartialPlace(source="caption", conf=0.0, author="murxldn", likes=396100,
                         field_conf={"author": 0.95, "likes": 0.95}),
            PartialPlace(source="hashtag", conf=0.75, name="Lux Chongzuo", country="China",
                         field_conf={"name": 0.75, "country": 0.75}),
        ]
    )
    assert (place.name, place.author, place.likes, place.country) == (
        "Lux Chongzuo", "murxldn", 396100, "China",
    )
    assert place.provenance["author"].source == "caption"
    assert place.provenance["name"].source == "hashtag"


def test_confianza_por_campo_manda_sobre_la_del_parcial() -> None:
    place = reconcile(
        [
            PartialPlace(source="caption", conf=0.2, cat="hotel", author="alguien",
                         field_conf={"author": 0.95}),
        ]
    )
    assert place.provenance["author"].conf == pytest.approx(0.95)
    assert place.provenance["cat"].conf == pytest.approx(0.2)


def test_bandeja_de_revision_por_debajo_del_umbral() -> None:
    bajo = reconcile([PartialPlace(source="hashtag", conf=REVIEW_THRESHOLD - 0.01, name="Algo")])
    alto = reconcile([PartialPlace(source="hashtag", conf=REVIEW_THRESHOLD, name="Algo")])
    assert bajo.needs_review
    assert not alto.needs_review


def test_is_settled_exige_nombre() -> None:
    sin_nombre = reconcile([PartialPlace(source="caption", conf=0.9, city="Tokio")])
    assert not is_settled(sin_nombre, 0.8)


# ── la cadena ───────────────────────────────────────────────────────


class FakeResolver:
    def __init__(self, name: str, partial: PartialPlace | None) -> None:
        self.name = name
        self._partial = partial
        self.calls = 0

    def resolve(self, ctx: object) -> PartialPlace | None:
        self.calls += 1
        return self._partial


class BrokenResolver:
    name = "roto"

    def resolve(self, ctx: object) -> PartialPlace | None:
        raise RuntimeError("me he caído")


def run_with(*resolvers, url: str = "https://vm.tiktok.com/TEST/"):
    return chain.run(url, chain=tuple(resolvers), ctx=_offline_ctx(url))


def _offline_ctx(url: str):
    from extractor.resolvers import Ctx

    return Ctx(url, offline=True)


def test_la_cadena_para_al_tener_nombre_firme() -> None:
    primero = FakeResolver("primero", PartialPlace(source="primero", conf=0.85, name="Sitio"))
    segundo = FakeResolver("segundo", PartialPlace(source="segundo", conf=0.9, name="Otro"))

    place = run_with(primero, segundo)

    assert place.name == "Sitio"
    assert segundo.calls == 0, "el resolver caro no debería haberse ejecutado"
    assert place.resolvers_run == ["primero"]


def test_la_cadena_sigue_si_la_confianza_no_llega() -> None:
    primero = FakeResolver("primero", PartialPlace(source="primero", conf=0.6, name="Dudoso"))
    segundo = FakeResolver("segundo", PartialPlace(source="segundo", conf=0.9, name="Seguro"))

    place = run_with(primero, segundo)

    assert place.name == "Seguro"
    assert segundo.calls == 1
    assert place.resolvers_run == ["primero", "segundo"]


def test_un_resolver_roto_no_tumba_la_extraccion() -> None:
    bueno = FakeResolver("bueno", PartialPlace(source="bueno", conf=0.85, name="Sitio"))

    place = run_with(BrokenResolver(), bueno)

    assert place.name == "Sitio"
    assert place.resolvers_run == ["roto", "bueno"]


def test_siempre_devuelve_ficha_aunque_nadie_resuelva() -> None:
    place = run_with(FakeResolver("vacio", None))
    assert place.name is None
    assert place.needs_review
    assert place.url == "https://vm.tiktok.com/TEST/"


def test_anadir_un_resolver_no_toca_reconcile() -> None:
    """El resolver nuevo entra por la lista y se fusiona sin cambiar nada."""
    viejos = [
        FakeResolver("caption", PartialPlace(source="caption", conf=0.0, author="alguien",
                                             field_conf={"author": 0.95})),
        FakeResolver("hashtag", PartialPlace(source="hashtag", conf=0.6, name="Dudoso")),
    ]
    nuevo = FakeResolver("anchor", PartialPlace(source="anchor", conf=0.9, name="LUX Chongzuo Resort"))

    place = run_with(*viejos, nuevo)

    assert place.name == "LUX Chongzuo Resort"
    assert place.provenance["name"].source == "anchor"
    assert place.author == "alguien"
