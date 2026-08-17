"""El runner de evaluación: pasa la cadena por tus URLs y da el número.

    atlas-eval

El número que decide es el acierto de nombre. Si no pasa del 80% sobre las 30
URLs reales, M0 no está superado y no se escribe nada de UI (CLAUDE.md §orden
de trabajo).

Los fixtures no están en el repo. Copia `fixtures.example.jsonl` a
`fixtures/urls.jsonl` y mete ahí tus URLs.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import typer

from extractor import chain
from extractor.models import Place
from extractor.resolvers import Ctx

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
