"""La cadena de resolvers, en orden de prioridad.

Este fichero es el único sitio donde se declara qué resolvers existen y en qué
orden mandan. Añadir uno de los cinco que faltan es escribir su módulo y meter
una línea en `CHAIN`: ni `reconcile.py` ni `chain.py` se enteran.

Orden previsto (CLAUDE.md § la cadena de extracción):

    oembed → caption → hashtag → anchor → comments → ocr → vlm

De barato a caro y de fiable a especulativo. En M0 solo están los dos del
medio; los huecos no son `None` ni banderas, simplemente todavía no existen.
"""

from __future__ import annotations

from .base import Ctx, Resolver
from .caption import CaptionResolver
from .hashtag import HashtagResolver

#: Orden de prioridad. El primero que aporte un campo se queda con él.
CHAIN: tuple[Resolver, ...] = (
    CaptionResolver(),
    HashtagResolver(),
)

__all__ = ["CHAIN", "Ctx", "Resolver", "CaptionResolver", "HashtagResolver"]
