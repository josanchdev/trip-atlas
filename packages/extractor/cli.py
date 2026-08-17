"""CLI de M0: `atlas extract <url>` imprime el JSON de un sitio.

Sin base de datos, sin API y sin frontend. Lo único que hay que poder hacer
todavía es mirar la salida de una URL y decidir si el nombre está bien.
"""

from __future__ import annotations

import json
import logging
import sys

import typer

from . import chain
from .models import Place
from .resolvers import CHAIN, Ctx

app = typer.Typer(
    add_completion=False,
    help="Saca un sitio de viaje de una URL de TikTok.",
    no_args_is_help=True,
)


@app.command()
def extract(
    url: str = typer.Argument(..., help="URL del TikTok, corta o larga."),
    compact: bool = typer.Option(False, "--compact", help="JSON en una sola línea."),
    trace: bool = typer.Option(
        False, "--trace", help="Añade de qué resolver salió cada campo."
    ),
    text: str = typer.Option(
        None,
        "--text",
        help="Descripción pegada a mano, para cuando TikTok no es alcanzable.",
    ),
    offline: bool = typer.Option(
        False, "--offline", help="Sin red: solo lo que se pueda sacar de la propia URL."
    ),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Registro en stderr."),
) -> None:
    """Extrae un sitio y escribe el JSON por la salida estándar."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    place = chain.run(url, ctx=Ctx(url, offline=offline, seed_text=text))
    typer.echo(_render(place, trace=trace, compact=compact))

    # Salida 1 si no hay nombre: así un bucle sobre las 30 URLs se puede contar
    # sin analizar el JSON.
    if place.name is None:
        raise typer.Exit(code=1)


@app.command("resolvers")
def list_resolvers() -> None:
    """Enseña la cadena tal y como está montada ahora mismo."""
    for position, resolver in enumerate(CHAIN, start=1):
        typer.echo(f"{position}. {resolver.name}")


def _render(place: Place, *, trace: bool, compact: bool) -> str:
    data = place.model_dump(mode="json", exclude_none=True)
    if not trace:
        data.pop("provenance", None)
        data.pop("resolvers_run", None)
    return json.dumps(
        data,
        ensure_ascii=False,
        indent=None if compact else 2,
        sort_keys=False,
    )


if __name__ == "__main__":
    app()
