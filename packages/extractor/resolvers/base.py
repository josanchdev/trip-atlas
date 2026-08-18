"""El contrato que cumple todo resolver, y el contexto que comparten.

Un resolver mira una URL y devuelve un `PartialPlace` o `None`. No sabe quién
va antes ni después, no lee lo que han sacado los demás y no decide cuándo
parar la cadena: de eso se encarga `chain.py`.

Lo único que comparten es `Ctx`, que existe para dos cosas:

* que la llamada cara (resolver la URL corta, el volcado de yt-dlp) se haga una
  sola vez aunque la necesiten tres resolvers;
* que el texto que encuentra un resolver quede disponible para los siguientes.
  `caption` deja ahí la descripción y `hashtag` la lee del bote común, sin
  llamarse el uno al otro. Cuando entren `oembed` o `anchor` aportarán texto al
  mismo sitio y `hashtag` se aprovechará sin cambiar una línea.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol, runtime_checkable

from ..models import PartialPlace

log = logging.getLogger(__name__)

# vm.tiktok.com contesta ROBOTS_DISALLOWED a cualquier cosa que huela a script.
# Con estas cabeceras devuelve el 301 normal. Está documentado en KICKOFF.md §3.
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
}

NETWORK_TIMEOUT = 20


class Ctx:
    """Estado compartido de una extracción. Un `Ctx` por URL."""

    def __init__(self, url: str, *, offline: bool = False, seed_text: str | None = None) -> None:
        self.url = url
        self.offline = offline
        self._canonical: str | None = None
        self._ytdlp: dict | None | object = _UNSET
        self._texts: list[str] = []
        # Texto pegado a mano. Sirve para cuando TikTok no es alcanzable desde
        # donde se ejecuta esto, que pasa más de lo que parece.
        self.contribute_text(seed_text)

    # ── red, memoizada ──────────────────────────────────────────────

    @property
    def canonical_url(self) -> str:
        """La URL larga de TikTok, siguiendo la redirección de `vm.tiktok.com`.

        Si la redirección falla devuelve la original: perder el `aweme_id` es
        peor que seguir con el enlace corto, que yt-dlp también entiende.
        """
        if self._canonical is None:
            self._canonical = self._follow_redirect(self.url)
        return self._canonical

    def _follow_redirect(self, url: str) -> str:
        if self.offline:
            return url
        req = urllib.request.Request(url, headers=BROWSER_HEADERS, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=NETWORK_TIMEOUT) as resp:
                return canonicalize(resp.geturl())
        except (urllib.error.URLError, OSError, ValueError) as exc:
            log.debug("no he podido resolver la URL corta %s: %s", url, exc)
            return url

    def ytdlp(self) -> dict | None:
        """Volcado de metadatos de yt-dlp, sin bajar el vídeo. Una sola vez.

        Devuelve `None` si yt-dlp no está, falla o el vídeo no es accesible.
        Que no haya metadatos no es un error de la extracción: la cadena sigue
        con lo que puedan sacar los demás resolvers.
        """
        if self._ytdlp is _UNSET:
            self._ytdlp = self._run_ytdlp()
        return self._ytdlp  # type: ignore[return-value]

    def _run_ytdlp(self) -> dict | None:
        if self.offline:
            return None
        launcher = _ytdlp_launcher()
        if launcher is None:
            log.warning("yt-dlp no está instalado; me salto los metadatos")
            return None
        cmd = [
            *launcher,
            "--skip-download",
            "--dump-json",
            "--no-warnings",
            "--no-playlist",
            "--user-agent",
            BROWSER_HEADERS["User-Agent"],
            self.url,
        ]
        try:
            done = subprocess.run(
                cmd, capture_output=True, text=True, timeout=90, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.warning("yt-dlp no ha respondido: %s", exc)
            return None
        if done.returncode != 0:
            log.warning("yt-dlp ha fallado (%s): %s", done.returncode, done.stderr.strip()[:300])
            return None
        try:
            return json.loads(done.stdout.splitlines()[0])
        except (json.JSONDecodeError, IndexError) as exc:
            log.warning("no entiendo la salida de yt-dlp: %s", exc)
            return None

    # ── bote común de texto ─────────────────────────────────────────

    def contribute_text(self, text: str | None) -> None:
        """Deja un texto para los resolvers que vengan detrás."""
        if text and (clean := text.strip()) and clean not in self._texts:
            self._texts.append(clean)

    def texts(self) -> list[str]:
        """Todo el texto conocido de este vídeo, en orden de llegada.

        Si nadie ha aportado nada todavía, tira del volcado de yt-dlp: así
        `hashtag` funciona igual aunque `caption` esté desactivado.
        """
        if not self._texts:
            if (info := self.ytdlp()) is not None:
                for key in ("description", "title", "fulltitle"):
                    self.contribute_text(info.get(key))
        return list(self._texts)


def canonicalize(url: str) -> str:
    """Quita de la URL lo que no identifica al vídeo.

    Compartir un TikTok cuelga un rastro de la propia compartición:
    `?_r=1&_t=ZN-98xVCnAwCyk`. Cambia cada vez que compartes el mismo vídeo, así
    que dos fichas del mismo sitio no se reconocerían como duplicadas, y además
    es un identificador de tu sesión que no pinta nada guardado.
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    if not parts.scheme or not parts.netloc:
        return url
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


def _ytdlp_launcher() -> list[str] | None:
    """Cómo lanzar yt-dlp desde aquí.

    Primero como módulo del intérprete que está corriendo: yt-dlp es una
    dependencia declarada, así que está en el mismo entorno, y el binario no
    aparece en el `PATH` cuando se invoca `atlas` por su ruta absoluta.
    """
    if importlib.util.find_spec("yt_dlp") is not None:
        return [sys.executable, "-m", "yt_dlp"]
    if binary := shutil.which("yt-dlp"):
        return [binary]
    return None


class _Unset:
    """Centinela: `None` es un resultado válido de yt-dlp, "sin calcular" no."""


_UNSET = _Unset()


@runtime_checkable
class Resolver(Protocol):
    """Lo que tiene que cumplir un eslabón de la cadena."""

    #: Firma que aparece en `Place.provenance`. Estable: la evaluación agrega por él.
    name: str

    def resolve(self, ctx: Ctx) -> PartialPlace | None:
        """Devuelve lo que sepa del sitio, o `None` si no sabe nada.

        No debe lanzar: si algo se tuerce dentro, que devuelva `None`. Un
        resolver roto no puede tumbar la extracción entera.
        """
        ...
