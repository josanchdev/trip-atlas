# CLAUDE.md — trip-atlas

Mapa personal de sitios de viaje guardados desde TikTok. Un solo usuario (yo).
No es un producto: no hay onboarding, ni cuentas, ni ajustes, ni planes de pago.

## Referencia visual

`reference/prototype.html` es un prototipo funcional de un solo fichero y es la
**fuente de verdad del aspecto**. Ábrelo y léelo antes de escribir CSS o tocar el
mapa. El resultado final debe ser indistinguible de él a ojo.

De ahí se copian casi literalmente: el renderer SVG del mapa, el proyector Mercator,
los generadores de sello / lazo / festón, el agrupado por distancia en pantalla, y
todos los tokens CSS. Lo que se reescribe es lo de alrededor: datos, ingesta, tipos.

## Lo que NO se toca

El aspecto visual ya está decidido y validado. No lo rediseñes, no lo
"modernices", no propongas alternativas. En concreto:

- **No instales Tailwind.** Los tokens de abajo van en CSS plano con variables.
  Tailwind arrastra la estética hacia lo genérico y es justo lo que estamos evitando.
- **No uses MapLibre, Mapbox, Leaflet ni tiles de ningún tipo.** El mapa se dibuja
  con SVG a partir de `world.json`. Ese renderer es el producto.
- **No metas librerías de componentes** (shadcn, MUI, Chakra, Radix).
- **No uses fuentes monoespaciadas en ningún sitio.** Las etiquetas de servicio van
  en serif itálica minúscula. Esto es lo que separa "cuaderno" de "dashboard".
- **No uses pines de gota.** Los alfileres son sellos de cera: círculo con borde,
  emoji dentro, dos colas de cinta colgando. Los grupos llevan lazo encima y anillo
  festoneado alrededor, con el número en serif.

Si algo del brief te parece mala idea, dilo antes de escribir código. No lo cambies
por tu cuenta.

## Tokens

```css
--paper:#FDF7F2;  --paper-2:#FBF1EA;  --sea:#F3E4E5;   --land:#FCF6EC;
--ink:#4A3236;    --ink-soft:#8A6B6F;
--rose:#C77E8A;   --ribbon:#B0596B;   --sage:#9CAE94;
--butter:#DFBE79; --lilac:#AE9CBC;
--hair:rgba(74,50,54,.13);  --hair-2:rgba(74,50,54,.26);
```

Mar rosa, tierra crema, tinta cacao-ciruela. La inversión mar/tierra es deliberada:
el mapa debe parecer un recuerdo pintado a mano, no una herramienta.

Categorías: dormir `#C77E8A` 🛏️ · comer `#DFBE79` 🍰 · ver y hacer `#9CAE94` 🌿 ·
comprar `#AE9CBC` 🎀 · otro `#8A6B6F` ✿

## Tipografía

Display y etiquetas en serif de alto contraste. **Auto-hospedar con Fontsource**, no
enlazar a Google Fonts. El prototipo usaba el stack del sistema (`ui-serif`, Didot,
Palatino, Georgia) y por eso cambia de cara en cada dispositivo — hay que fijarlo.

Candidatas, en orden: **Bodoni Moda** (lo más cercano al Didot del prototipo),
Cormorant Garamond (más suave), Playfair Display (más seguro). Cuerpo de texto en
sans del sistema; no cargues una segunda familia solo para párrafos.

Escala: wordmark 25px itálica · títulos de ficha 16px normal · cifras 22px ·
etiquetas 11.5px itálica · cuerpo 12.5–13.5px sans.

## Stack

- **Front**: Vite + React 19 + TypeScript. El mapa es un componente propio con SVG.
- **API**: FastAPI en Cloud Run. Pydantic v2 para los modelos.
- **Datos**: Firestore, colección `places`.
- **Extracción**: Vertex AI (Gemini Flash) como último recurso de la cadena.
- **Ingesta**: bot de Telegram → webhook en el mismo Cloud Run.
- **Deploy**: Firebase Hosting para el front, todo en un proyecto GCP.

GCP y no Azure a propósito: es el hueco que tengo que cerrar antes de las entrevistas.

## La cadena de extracción

Cada resolver devuelve un `PartialPlace` con su propia confianza. El reconciliador
los fusiona por prioridad y para en cuanto tiene nombre. Orden:

1. `oembed` — metadatos oficiales
2. `caption` — `yt-dlp --skip-download --dump-json`, sin bajar el vídeo
3. `hashtag` — el nombre suele estar camuflado ahí: `#luxchongzuo` → LUX Chongzuo
4. `anchor` — el ancla de búsqueda de TikTok ("Search · LUX Chongzuo Resort")
5. `comments` — el comentario top suele ser "where is this?" respondido por el autor
6. `ocr` — frames muestreados, descartando casi-duplicados por hash perceptual
7. `vlm` — solo si sigue sin haber nombre. Da región y categoría, no el nombre.

El geocoder debe **deduplicar por proximidad + similitud de nombre**: "LUX Chongzuo
Resort" devuelve tres fichas casi idénticas en Google Places, separadas 2 km.

Si `conf < 0.7` la ficha entra en la bandeja de revisión con el aviso "falta
confirmar", visible en la tira de recuentos. No inventes datos para rellenar huecos:
un `null` honesto es mejor que un nombre plausible y falso.

## Orden de trabajo

**M0 es un gate, no una fase.** CLI `atlas extract <url>` que imprime el JSON. Sin DB,
sin API, sin frontend. 30 URLs mías reales con el JSON correcto escrito a mano, y
medir: acierto de nombre, coordenada a <2 km, categoría. Si el nombre no pasa del 80%,
paramos el proyecto. No escribas nada de UI antes de tener ese número.

M1 Firestore + Cloud Run + bot. M2 el mapa y el frontend. M3 bandeja de revisión y
export a Google Maps.

## world.json

`{ land: [[[lon,lat],…],…], borders: [[[lon,lat],…],…]}` — 109 polígonos de costa y
410 tramos de frontera, en grados, simplificados con Douglas-Peucker.

Proyección Mercator. La costa se dibuja con dos trazos superpuestos: un eco rosa
grueso al 16% de opacidad detrás de la línea fina en `--ink-soft`. Eso es lo que le da
el aire de grabado, no lo pierdas al refactorizar.

El agrupado es por distancia en pantalla (radio 54px), recalculado en cada
pan/zoom. No uses supercluster: con menos de 200 puntos sobra y añade una dependencia.

## Git

- `main` directo, sin ramas. Proyecto de una persona.
- Conventional commits en inglés: `feat(extractor): add hashtag resolver`,
  `fix(map): correct cluster centroid on wrap`, `chore:`, `docs:`, `test:`.
- Commits pequeños y con una sola intención. No mezcles un resolver nuevo con
  cambios de CSS.
- Haz commit tú mismo cuando termines una unidad de trabajo coherente, sin
  preguntar. **Pregunta antes de hacer push.**
- No hagas `git add -A` a ciegas: revisa `git status` y añade rutas concretas.
- No reescribas historia ya empujada. Nada de `push --force` en `main`.

## Secretos

Nunca en el repo, en ningún commit, ni siquiera temporalmente:

- Claves de cuenta de servicio de GCP → usa `gcloud auth application-default login`
  en local y la identidad del propio servicio en Cloud Run.
- Token del bot de Telegram y claves de la API de geocoding → Secret Manager,
  inyectados como variables de entorno en el despliegue.
- `.env` local, siempre en `.gitignore`, con un `.env.example` versionado que liste
  los nombres de las variables y ningún valor.
- Las 30 URLs del set de evaluación son mías y privadas: `packages/eval/fixtures/`
  va en `.gitignore`. Versiona solo el esquema y el runner.

Si detectas un secreto ya commiteado, para y avísame antes de tocar nada.
