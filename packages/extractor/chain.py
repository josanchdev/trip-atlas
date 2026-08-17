"""Recorrido de la cadena y regla de parada.

Aquí vive lo único que sabe que los resolvers son una secuencia: se ejecutan en
orden, se reconcilia lo acumulado después de cada uno y se para en cuanto hay
nombre con confianza suficiente. Los resolvers caros del final (`ocr`, `vlm`)
no llegan a ejecutarse si el hashtag ya ha resuelto el sitio, que es el caso
normal.

El corte está aquí y no en `reconcile.py` a propósito: reconciliar es una
función pura sobre una lista, y quién produjo esa lista no es asunto suyo.
"""

from __future__ import annotations

import logging

from .models import STOP_THRESHOLD, PartialPlace, Place
from .reconcile import is_settled, reconcile
from .resolvers import CHAIN, Ctx, Resolver

log = logging.getLogger(__name__)


def run(
    url: str,
    *,
    chain: tuple[Resolver, ...] = CHAIN,
    ctx: Ctx | None = None,
    stop_threshold: float = STOP_THRESHOLD,
) -> Place:
    """Extrae un sitio de una URL recorriendo la cadena.

    Devuelve siempre un `Place`, aunque salga vacío: que no se haya sabido
    resolver un vídeo es un resultado, y con `needs_review` puesto acaba en la
    bandeja en vez de perderse.
    """
    ctx = ctx or Ctx(url)
    partials: list[PartialPlace] = []
    resolvers_run: list[str] = []
    place = reconcile(partials)

    for resolver in chain:
        resolvers_run.append(resolver.name)
        try:
            partial = resolver.resolve(ctx)
        except Exception:  # noqa: BLE001 — un resolver roto no tumba la extracción
            log.exception("el resolver %s ha fallado; sigo con los demás", resolver.name)
            continue

        if partial is None:
            log.debug("%s no ha encontrado nada", resolver.name)
            continue

        partials.append(partial)
        place = reconcile(partials)
        if is_settled(place, stop_threshold):
            log.debug("paro en %s: %r a %.2f", resolver.name, place.name, place.conf)
            break

    place.resolvers_run = resolvers_run
    if place.url is None:
        place.url = url
    return place
