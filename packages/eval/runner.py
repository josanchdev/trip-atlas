"""El runner de evaluación: pasa la cadena por tus URLs y da el número.

    atlas-eval run

El número que decide es el acierto de nombre. Si no pasa del 80% sobre las 30
URLs reales, M0 no está superado y no se escribe nada de UI (CLAUDE.md §orden
de trabajo).

Los fixtures no están en el repo. Copia `fixtures.example.jsonl` a
`fixtures/urls.jsonl` y mete ahí tus URLs.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import typer

from extractor import chain
from extractor.models import Place
from extractor.resolvers import Ctx
from extractor.resolvers.base import canonicalize

from .metrics import COORD_TOLERANCE_KM, NAME_GATE, NameVerdict, distance_km, name_match
from .schema import DEFAULT_FIXTURES, Fixture, load

app = typer.Typer(add_completion=False, help="Mide la cadena de extracción.", no_args_is_help=True)


@dataclass
class Outcome:
    """Resultado de una URL."""

    fixture: Fixture
    place: Place
    name: NameVerdict
    cat_ok: bool | None
    country_ok: bool | None
    km: float | None


@dataclass
class Report:
    """Cuentas de toda la tanda."""

    outcomes: list[Outcome] = field(default_factory=list)

    def _counted(self, attr: str) -> list[Outcome]:
        return [o for o in self.outcomes if getattr(o, attr) is not None]

    @property
    def name_total(self) -> int:
        return len([o for o in self.outcomes if o.name != "unspecified"])

    @property
    def name_hits(self) -> int:
        return len([o for o in self.outcomes if o.name in ("exact", "normalized")])

    @property
    def name_exact(self) -> int:
        return len([o for o in self.outcomes if o.name == "exact"])

    @property
    def name_rate(self) -> float:
        return self.name_hits / self.name_total if self.name_total else 0.0

    @property
    def cat_rate(self) -> float:
        counted = self._counted("cat_ok")
        return len([o for o in counted if o.cat_ok]) / len(counted) if counted else 0.0

    @property
    def country_rate(self) -> float:
        counted = self._counted("country_ok")
        return len([o for o in counted if o.country_ok]) / len(counted) if counted else 0.0

    @property
    def coords_measured(self) -> int:
        return len(self._counted("km"))

    @property
    def coord_rate(self) -> float:
        counted = self._counted("km")
        close = [o for o in counted if o.km is not None and o.km <= COORD_TOLERANCE_KM]
        return len(close) / len(counted) if counted else 0.0

    @property
    def passes_gate(self) -> bool:
        return self.name_total > 0 and self.name_rate >= NAME_GATE


def evaluate(fixtures: list[Fixture], *, offline: bool = False) -> Report:
    """Pasa la cadena por cada fixture y compara con lo esperado."""
    report = Report()
    for fixture in fixtures:
        if fixture.skip:
            continue
        ctx = Ctx(fixture.url, offline=offline, seed_text=fixture.text)
        place = chain.run(fixture.url, ctx=ctx)
        expected = fixture.expected

        km = None
        if expected.lat is not None and expected.lng is not None:
            if place.lat is not None and place.lng is not None:
                km = distance_km(place.lat, place.lng, expected.lat, expected.lng)

        report.outcomes.append(
            Outcome(
                fixture=fixture,
                place=place,
                name=name_match(place.name, expected.name),
                cat_ok=(place.cat == expected.cat) if expected.cat else None,
                country_ok=(place.country == expected.country) if expected.country else None,
                km=km,
            )
        )
    return report


@app.command()
def run(
    fixtures: Path = typer.Option(
        DEFAULT_FIXTURES, "--fixtures", "-f", help="Fichero .jsonl con las URLs."
    ),
    offline: bool = typer.Option(
        False, "--offline", help="Sin red: usa solo el campo `text` de cada fixture."
    ),
    save: Path = typer.Option(None, "--save", help="Guarda el informe completo en JSON."),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="Solo el resumen."),
) -> None:
    """Mide la cadena y dice si M0 pasa el gate."""
    cases = load(fixtures)
    if not cases:
        typer.echo(f"{fixtures} está vacío: mete tus URLs antes de medir.", err=True)
        raise typer.Exit(code=2)

    report = evaluate(cases, offline=offline)

    if not quiet:
        for outcome in report.outcomes:
            typer.echo(_line(outcome))
        typer.echo("")
    typer.echo(_summary(report))

    if save:
        save.write_text(_as_json(report), encoding="utf-8")
        typer.echo(f"\ninforme completo en {save}")

    raise typer.Exit(code=0 if report.passes_gate else 1)


@app.command()
def seed(
    urls: Path = typer.Argument(
        ..., help="Lista de URLs (una por línea) o el JSON de 'Descargar tus datos' de TikTok."
    ),
    out: Path = typer.Option(
        DEFAULT_FIXTURES, "--out", "-o", help="Dónde escribir el esqueleto de fixtures."
    ),
    pause: float = typer.Option(
        1.0, "--pause", help="Segundos entre vídeos, para no abusar de TikTok."
    ),
    limit: int = typer.Option(None, "--limit", help="Coge solo las primeras N URLs."),
) -> None:
    """Prepara el fichero de fixtures con la descripción de cada vídeo ya rellena.

    Lo único que queda por hacer a mano es lo único que no se puede automatizar:
    escribir en `expected` cuál es el sitio correcto. Eso se deja en blanco a
    propósito — si lo rellenara con lo que adivina la propia cadena, estarías
    corrigiendo su respuesta en vez de escribir la verdad, y el gate mediría al
    extractor contra sí mismo.
    """
    found = _read_urls(urls)
    if not found:
        typer.echo(f"No he encontrado ninguna URL de TikTok en {urls}.", err=True)
        raise typer.Exit(code=2)
    if limit:
        found = found[:limit]

    out.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with out.open("w", encoding="utf-8") as handle:
        handle.write(_SEED_HEADER)
        for position, url in enumerate(found, start=1):
            typer.echo(f"[{position}/{len(found)}] {url}", err=True)
            ctx = Ctx(url)
            info = ctx.ytdlp()
            text = None
            if info is not None:
                for key in ("description", "title", "fulltitle"):
                    if isinstance(value := info.get(key), str) and value.strip():
                        text = value.strip()
                        break
            if text is None:
                typer.echo("      sin descripción — lo dejo con text a null", err=True)

            handle.write(
                json.dumps(
                    {
                        "url": url,
                        "text": text,
                        "expected": {"name": None, "cat": None, "city": None, "country": None},
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            written += 1
            if pause and position < len(found):
                time.sleep(pause)

    typer.echo(f"\n{written} fixtures en {out}. Rellena `expected` en cada línea y luego: atlas-eval run")


_SEED_HEADER = """// Esqueleto generado por `atlas-eval seed`.
// Rellena `expected` en cada línea con el sitio correcto: ese es el patrón
// contra el que se mide la cadena. Lo que no sepas, déjalo a null.
//   cat: hotel | food | nature | shop | other
// Borra la línea o pon "skip": true para dejar un caso fuera de la cuenta.
"""


def _read_urls(path: Path) -> list[str]:
    """Saca las URLs de TikTok de una lista o del JSON de exportación."""
    raw = path.read_text(encoding="utf-8")

    if path.suffix.lower() == ".json" or raw.lstrip().startswith(("{", "[")):
        try:
            return _walk_for_links(json.loads(raw))
        except json.JSONDecodeError:
            pass  # No era JSON: se lee como lista de líneas.

    found: list[str] = []
    for line in raw.splitlines():
        candidate = line.strip()
        if candidate and not candidate.startswith("//") and _is_tiktok(candidate):
            found.append(candidate)
    return _dedupe(found)


def _walk_for_links(node: object) -> list[str]:
    """Busca enlaces de TikTok por todo el árbol del JSON.

    El formato de la exportación cambia de un año a otro, así que en vez de
    seguir una ruta fija se recorre entero buscando lo que parezca un enlace.
    """
    found: list[str] = []
    stack: list[object] = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
        elif isinstance(current, str) and _is_tiktok(current.strip()):
            found.append(current.strip())
    return _dedupe(found)


def _is_tiktok(text: str) -> bool:
    return text.startswith(("http://", "https://")) and "tiktok.com" in text


def _dedupe(urls: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for url in urls:
        seen.setdefault(canonicalize(url), None)
    return list(seen)


MARK = {"exact": "✓", "normalized": "≈", "miss": "✗", "missing": "·", "unspecified": "?"}


def _line(outcome: Outcome) -> str:
    got = outcome.place.name or "—"
    expected = outcome.fixture.expected.name or "—"
    tail = "" if outcome.name in ("exact", "unspecified") else f"   (esperaba: {expected})"
    return f" {MARK[outcome.name]}  {got:<38.38}{tail}"


def _summary(report: Report) -> str:
    lines = [
        f"nombre      {report.name_hits}/{report.name_total}"
        f"  ({report.name_rate:.0%})   exactos: {report.name_exact}",
        f"categoría   {report.cat_rate:.0%}",
        f"país        {report.country_rate:.0%}",
    ]
    if report.coords_measured:
        lines.append(f"coordenada  {report.coord_rate:.0%} a menos de {COORD_TOLERANCE_KM:g} km")
    else:
        # Los dos resolvers de M0 no producen coordenadas. Decirlo es más útil
        # que enseñar un 0% que parece un fallo de la cadena.
        lines.append("coordenada  sin medir — no hay geocoder en la cadena todavía")

    verdict = (
        f"M0 SUPERADO — {report.name_rate:.0%} de nombre, por encima del {NAME_GATE:.0%}"
        if report.passes_gate
        else f"M0 NO SUPERADO — {report.name_rate:.0%} de nombre, hace falta {NAME_GATE:.0%}"
    )
    return "\n".join([*lines, "", verdict])


def _as_json(report: Report) -> str:
    return json.dumps(
        {
            "resumen": {
                "nombre_aciertos": report.name_hits,
                "nombre_total": report.name_total,
                "nombre_exactos": report.name_exact,
                "nombre_ratio": round(report.name_rate, 4),
                "categoria_ratio": round(report.cat_rate, 4),
                "pais_ratio": round(report.country_rate, 4),
                "coordenadas_medidas": report.coords_measured,
                "gate": report.passes_gate,
            },
            "casos": [
                {
                    "url": o.fixture.url,
                    "veredicto": o.name,
                    "esperado": o.fixture.expected.model_dump(exclude_none=True),
                    "obtenido": o.place.model_dump(mode="json", exclude_none=True),
                    "km": o.km,
                }
                for o in report.outcomes
            ],
        },
        ensure_ascii=False,
        indent=2,
    )


if __name__ == "__main__":
    app()
