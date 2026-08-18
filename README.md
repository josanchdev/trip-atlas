# trip-atlas

Mapa personal de sitios de viaje guardados desde TikTok. El brief está en
[`CLAUDE.md`](CLAUDE.md) y el plan por hitos en [`KICKOFF.md`](KICKOFF.md).

**Estado: M0.** Un CLI que imprime el JSON de un sitio a partir de una URL. No
hay base de datos, ni API, ni frontend: eso llega cuando el acierto de nombre
pase del 80% sobre las 30 URLs reales.

## Instalación

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Uso

```bash
atlas extract https://vm.tiktok.com/ZN88TsHhc/
```

```json
{
  "name": "Lux Chongzuo",
  "cat": "hotel",
  "city": "Chongzuo",
  "country": "China",
  "note": "The most beautiful hotel in China",
  "url": "https://vm.tiktok.com/ZN88TsHhc/",
  "conf": 0.75,
  "needs_review": false
}
```

| opción      | para qué                                                        |
|-------------|-----------------------------------------------------------------|
| `--trace`   | añade de qué resolver salió cada campo y cuáles se ejecutaron   |
| `--text`    | descripción pegada a mano, si TikTok no es alcanzable           |
| `--offline` | no toca la red                                                  |
| `--compact` | JSON en una línea                                               |
| `-v`        | registro en stderr                                              |

`atlas resolvers` enseña la cadena tal y como está montada.

Sale con código 1 cuando no ha sabido sacar el nombre, para poder contar una
tanda sin analizar el JSON.

## La cadena

```
oembed → caption → hashtag → anchor → comments → ocr → vlm
         ~~~~~~~   ~~~~~~~
         hechos en M0
```

Cada resolver devuelve un `PartialPlace` con su confianza y su firma. Después
de cada uno se reconcilia lo acumulado y se para en cuanto hay nombre con
confianza ≥ 0.8, así que los resolvers caros del final no llegan a ejecutarse
en el caso normal.

Las piezas:

| fichero                       | qué hace                                                   |
|-------------------------------|------------------------------------------------------------|
| `models.py`                   | `PartialPlace` y `Place`                                   |
| `resolvers/base.py`           | el protocolo y el contexto compartido                      |
| `resolvers/caption.py`        | `yt-dlp --skip-download --dump-json`                       |
| `resolvers/hashtag.py`        | separa hashtags pegados y detecta nombres propios          |
| `resolvers/__init__.py`       | `CHAIN`: el orden de prioridad                             |
| `reconcile.py`                | fusiona parciales en una ficha                             |
| `chain.py`                    | recorre la cadena y decide cuándo parar                    |
| `cli.py`                      | `atlas extract`                                            |

**Añadir uno de los cinco que faltan es escribir su módulo y meter una línea en
`CHAIN`.** `reconcile.py` no se toca: es una función pura sobre una lista y no
sabe cuántos resolvers hay. Hay un test que lo comprueba
(`test_anadir_un_resolver_no_toca_reconcile`).

### Cómo se separan los hashtags

`#luxchongzuo` → `Lux Chongzuo`. Es programación dinámica sobre frecuencias de
palabra reales (`wordfreq`), con un coste por token ajustado para que:

- una palabra conocida se separe de un nombre propio (`lux` + `chongzuo`);
- un nombre transliterado no se deshaga en sílabas que existen en el
  diccionario (`fushimiinari`, no `fu shi mi in ari`);
- un hashtag hecho solo de vocabulario corriente o de topónimos conocidos
  (`#tokyofood`) sitúe el vídeo pero no se convierta en el nombre del sitio.

Los costes están en `hashtag.py` y los fija `tests/test_hashtag.py`. Si los
tocas, se caen los tests: es a propósito.

## Evaluación

Las 30 URLs son privadas y no se versionan (`packages/eval/fixtures/` está en
`.gitignore`). El repo solo trae el esquema y el runner.

No hace falta copiar y pegar treinta enlaces. TikTok exporta tus guardados en
**Perfil → ☰ → Ajustes → Cuenta → Descargar tus datos**; tarda unas horas en
estar listo. Con ese fichero:

```bash
atlas-eval seed user_data.json --limit 30
```

Eso escribe `packages/eval/fixtures/urls.jsonl` con cada URL y su descripción ya
sacada de TikTok. Lee también una lista de URLs sueltas, una por línea.

Queda rellenar `expected` a mano en cada línea: cuál es el sitio correcto. Eso es
lo único que no se puede automatizar, y es a propósito — si el esqueleto viniera
relleno con lo que adivina la propia cadena, estarías corrigiendo su respuesta en
vez de escribir la verdad, y el gate mediría al extractor contra sí mismo.

```bash
atlas-eval run
```

```
nombre      24/30  (80%)   exactos: 19
categoría   87%
país        93%
coordenada  sin medir — no hay geocoder en la cadena todavía

M0 SUPERADO — 80% de nombre, por encima del 80%
```

Sale con código 1 si no pasa el gate.

El acierto de nombre se mide **normalizado**: `Lux Chongzuo` cuenta como
acierto contra `LUX Chongzuo Resort`. Las mayúsculas de marca y el sufijo del
tipo de establecimiento los pone el geocoder, que todavía no existe; contarlos
como fallo mediría una pieza que no está. La columna de exactos queda a la
vista para ver cuánto falta.

## Lo que M0 no hace

- **No da coordenadas.** Ni `caption` ni `hashtag` producen `lat`/`lng`: eso es
  trabajo del geocoder. Salen a `null` y la métrica de <2 km se declara sin
  medir en vez de fingir un 0%.
- **No inventa.** Un campo que no se sabe va a `null`. Un vídeo de varios
  sitios ("estas actividades en China") sale con el país y la categoría
  puestos, sin nombre y con `needs_review`.
- **No hay UI.** No se escribe nada de frontend hasta pasar el gate.

## Tests

```bash
pytest
```
