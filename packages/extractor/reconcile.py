"""Fusión de parciales en una ficha.

Una función pura: le das los `PartialPlace` que han salido hasta ahora, en
orden de prioridad, y te devuelve el `Place` resultante. No llama a nadie, no
sabe cuántos resolvers hay, no decide si la cadena sigue o para. Por eso no
hay que tocarla al añadir `anchor`, `comments`, `ocr`, `vlm` u `oembed`.

La regla es prioridad con una excepción medida: manda el resolver que va antes
en la cadena, salvo que uno posterior defienda el mismo campo con bastante más
confianza. Sin esa excepción, una corazonada de `caption` a 0.55 le ganaría a
un nombre de `hashtag` a 0.75 solo por ir primero en la lista.
"""

from __future__ import annotations

from collections.abc import Iterable

from .models import FACT_FIELDS, FieldOrigin, PartialPlace, Place

#: Cuánta confianza de más necesita un resolver posterior para adelantar al que
#: va delante. Pequeño y explícito: con 0.1 se corrigen las corazonadas sin que
#: el orden de la cadena deje de significar nada.
CONF_MARGIN = 0.1


def reconcile(partials: Iterable[PartialPlace]) -> Place:
    """Fusiona los parciales en una sola ficha, campo a campo."""
    values: dict[str, object] = {}
    provenance: dict[str, FieldOrigin] = {}

    for partial in partials:
        for field, value in partial.claims().items():
            conf = partial.conf_for(field)
            incumbent = provenance.get(field)
            if incumbent is None or conf > incumbent.conf + CONF_MARGIN:
                values[field] = value
                provenance[field] = FieldOrigin(source=partial.source, conf=conf)

    place = Place(**values, provenance=provenance)  # type: ignore[arg-type]
    # La confianza de la ficha es la del nombre: es lo que decide si esto se
    # puede colocar en el mapa o se queda en la bandeja de revisión.
    place.conf = provenance["name"].conf if "name" in provenance else 0.0
    return place


def is_settled(place: Place, threshold: float) -> bool:
    """¿Hay ya un nombre lo bastante firme como para dejar de buscar?"""
    return place.name is not None and place.conf >= threshold
