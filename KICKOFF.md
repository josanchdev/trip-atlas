# Arrancar trip-atlas con Claude Code

## 1. Crear el repo y meter los tres ficheros

```bash
mkdir trip-atlas && cd trip-atlas
git init -b main

mkdir -p reference assets
# de las descargas de este chat:
cp ~/Downloads/CLAUDE.md            ./CLAUDE.md
cp ~/Downloads/petit-atlas.html     ./reference/prototype.html
cp ~/Downloads/world.json           ./assets/world.json

cat > .gitignore <<'EOF'
.env
.env.*
!.env.example
__pycache__/
.venv/
node_modules/
dist/
*-key.json
service-account*.json
packages/eval/fixtures/
.DS_Store
EOF

git add CLAUDE.md reference/prototype.html assets/world.json .gitignore
git commit -m "chore: add design reference, map geometry and project brief"

gh repo create josanchdev/trip-atlas --private --source=. --push
```

Privado de momento. Cuando pase el gate de M0 y tenga algo que enseñar, lo abro.

## 2. Primera sesión de Claude Code

```bash
claude
```

Pégale esto tal cual:

> Lee CLAUDE.md completo y luego reference/prototype.html antes de proponer nada.
>
> Vamos a por M0 y solo M0: un CLI `atlas extract <url>` que imprima el JSON de un
> sitio a partir de una URL de TikTok. Sin base de datos, sin API, sin frontend, sin
> Docker, sin GCP todavía. Si te pido algo de eso, recuérdame que M0 es un gate.
>
> Empieza montando `packages/extractor` con:
> - `models.py` — Pydantic v2: `PartialPlace` (todos los campos opcionales + `conf` y
>   `source`) y `Place` (el resultado reconciliado).
> - `resolvers/base.py` — el protocolo que cumple todo resolver.
> - `resolvers/caption.py` — vía `yt-dlp --skip-download --dump-json`.
> - `resolvers/hashtag.py` — separa hashtags pegados en palabras y detecta nombres
>   propios de sitios.
> - `reconcile.py` — fusiona por prioridad, se detiene en cuanto hay nombre con
>   confianza suficiente.
> - `cli.py` — Typer.
>
> Solo esos dos resolvers por ahora. Los demás (anchor, comments, ocr, vlm) vienen
> después, y quiero que la cadena esté diseñada para que añadirlos no toque
> `reconcile.py`.
>
> Antes de escribir código, dime en cinco líneas cómo vas a estructurar el protocolo
> de resolver y la reconciliación, y espera a que te confirme.

Ese último párrafo importa: sin él se pone a escribir quince ficheros y luego cuesta
más corregir el diseño que haberlo discutido.

## 3. El caso de prueba que ya conozco

```
url:     https://vm.tiktok.com/ZN88TsHhc/
caption: The most beautiful hotel in China #luxchongzuo
```

Esperado: `LUX Chongzuo Resort`, `hotel`, Daxin/Chongzuo, China,
`22.7062, 106.9139`, `conf >= 0.8`.

Se resuelve en la capa `hashtag`, sin llegar a OCR ni VLM. Si el pipeline necesita el
vídeo para sacar esto, está mal diseñado.

Ojo: `vm.tiktok.com` devuelve ROBOTS_DISALLOWED desde servidor. La resolución de la
URL corta tiene que hacerse con el user-agent y las cabeceras adecuadas, o desde el
cliente.

## 4. Después de M0

Solo cuando el acierto de nombre pase del 80% sobre las 30 URLs reales:

- **M1** Firestore + FastAPI en Cloud Run + bot de Telegram con webhook.
- **M2** Vite + React 19 + TS, portando el mapa del prototipo.
- **M3** bandeja de revisión y export a Google Maps.

Un `gh` issue por milestone y las tareas dentro. Así Claude Code puede leer el
contexto de cada sesión sin que se lo repita.

## 5. Bandera roja

Si en cualquier sesión aparece Tailwind, MapLibre, shadcn o un pin en forma de gota,
paro y vuelvo a CLAUDE.md. La deriva estética no es visible commit a commit, solo se
nota tres semanas después, cuando ya no se distingue de las quince apps que descarté.
