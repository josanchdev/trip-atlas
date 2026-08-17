"""Modelos de la cadena de extracción.

`PartialPlace` es lo que devuelve un resolver: lo poco o mucho que ha sabido
averiguar, con su confianza y su firma. `Place` es el resultado de fusionar
todos los parciales, y lleva la traza de qué resolver aportó cada campo.

La forma de `Place` es la de la ficha del prototipo (`reference/prototype.html`,
SEED y render de `.card`), para que M2 pueda pintarla sin traducir nada.
"""

from __future__ import annotations

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, computed_field

# Las cinco categorías del prototipo. No inventes una sexta: la leyenda, los
# colores y los emoji están cerrados en CLAUDE.md.
Category = Literal["hotel", "food", "nature", "shop", "other"]

CATEGORIES: tuple[str, ...] = get_args(Category)

Conf = Annotated[float, Field(ge=0.0, le=1.0)]

#: Por debajo de esto la ficha va a la bandeja de revisión con "falta confirmar".
REVIEW_THRESHOLD = 0.7

#: Con un nombre a esta confianza la cadena para: lo que quede por probar es
#: más caro y no va a mejorar la respuesta.
STOP_THRESHOLD = 0.8

#: Campos de hecho: los que un resolver puede aportar y el reconciliador fusiona.
#: `source`, `conf` y `field_conf` describen el parcial, no el sitio, y por eso
#: quedan fuera.
FACT_FIELDS: tuple[str, ...] = (
    "name",
    "cat",
    "city",
    "country",
    "lat",
    "lng",
    "price",
    "note",
    "author",
    "likes",
    "url",
)


class PartialPlace(BaseModel):
    """Lo que un resolver ha sabido sacar. Todo opcional a propósito.

    Un campo que el resolver no sabe va a `None`. Nunca se rellena con un valor
    plausible: un hueco honesto se puede completar después, un nombre inventado
    contamina la ficha y no hay forma de distinguirlo.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str = Field(description="Nombre del resolver que lo produjo.")
    conf: Conf = Field(description="Confianza por defecto de este parcial.")

    #: Confianza por campo, cuando un resolver sabe unas cosas mejor que otras.
    #: `caption` conoce al autor con certeza (viene de la API) pero adivina la
    #: categoría con un diccionario de palabras. Sin esto habría que elegir entre
    #: infravalorar lo uno o inflar lo otro.
    field_conf: dict[str, Conf] = Field(default_factory=dict)

    name: str | None = None
    cat: Category | None = None
    city: str | None = None
    country: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    price: str | None = None
    note: str | None = None
    author: str | None = None
    likes: int | None = Field(default=None, ge=0)
    url: str | None = None

    def conf_for(self, field: str) -> float:
        """Confianza con la que este parcial defiende `field`."""
        return self.field_conf.get(field, self.conf)

    def claims(self) -> dict[str, object]:
        """Campos de hecho que este parcial aporta, sin los nulos."""
        return {f: v for f in FACT_FIELDS if (v := getattr(self, f)) is not None}


class FieldOrigin(BaseModel):
    """De dónde salió un campo de la ficha final."""

    model_config = ConfigDict(frozen=True)

    source: str
    conf: Conf


class Place(BaseModel):
    """La ficha reconciliada: una sola respuesta por URL."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    cat: Category = "other"
    city: str | None = None
    country: str | None = None
    lat: float | None = None
    lng: float | None = None
    price: str | None = None
    note: str | None = None
    author: str | None = None
    likes: int | None = None
    url: str | None = None

    #: Confianza de la ficha = confianza del nombre. Es lo que decide si esto se
    #: puede colocar en el mapa o se queda en la bandeja de revisión.
    conf: Conf = 0.0

    #: Qué resolver aportó cada campo y con qué confianza. Sin esto, medir la
    #: cadena sobre las 30 URLs no dice qué eslabón hay que arreglar.
    provenance: dict[str, FieldOrigin] = Field(default_factory=dict)

    #: Resolvers que llegaron a ejecutarse, en orden. Los que no aparecen es
    #: porque la cadena paró antes.
    resolvers_run: list[str] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def needs_review(self) -> bool:
        """Va a la bandeja con el aviso "falta confirmar"."""
        return self.name is None or self.conf < REVIEW_THRESHOLD
