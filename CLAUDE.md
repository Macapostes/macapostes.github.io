# CLAUDE.md — macapostes.github.io (web pública de QuiniAI)

> **Repositorio PÚBLICO y además servido tal cual por GitHub Pages** (hay `.nojekyll`): este
> fichero se puede leer en `https://macapostes.github.io/CLAUDE.md`. Aquí solo va lo técnico.
> El conocimiento completo de QuiniAI está en el `CLAUDE.md` del repo privado
> `Macapostes/quiniela-backend`. No escribas aquí claves, URLs de paneles, datos de usuarios ni
> cifras o estrategia de negocio. Lee también `README.md` (se conserva tal cual).

## Qué es

La web de QuiniAI (`https://macapostes.github.io/`): landing de la app, páginas de
pronósticos por jornada, porcentajes del público, guía de quinielas reducidas y la página
`/invita/` de «invita a un amigo». HTML estático generado por scripts de Python.

Repos relacionados: `quiniela-backend` (privado; de él salen los datos y es quien dispara la
actualización), `quiniai-data` (worker de datos), `quiniai-privacy` (política antigua),
`quiniela_app` / `quiniela_ios` (apps).

## Estructura

- `index.html` — portada. `pronosticos-quiniela/` (índice + `jornada-N-2026-27/` por jornada),
  `porcentajes-quiniela/`, `quiniela-reducida/`, `invita/`.
- `assets/` — estilos, imágenes y `campana.js` (marca por página los enlaces a las tiendas).
- `data/jornadas/` — JSON por jornada (generado). `data/notas/` — notas editoriales (a mano,
  aparte de lo generado). `data/columnas/` — columna de la IA (de momento solo la J25 la
  enseña, aunque el JSON ya tiene el campo `columna`).
- `tools/jornadas.py` (generación; constantes de URLs del servidor y de las tiendas),
  `tools/publicar.py` (actualiza jornadas, `--verificar-web` comprueba lo publicado),
  `tools/guias.py` (reconstruye las guías), `tools/test_publicar.py`.
- `sitemap.xml`, `robots.txt`.
- **`app-ads.txt` y `google0bea784a9e7b5b7b.html` no se borran, no se mueven y no se
  renombran**: son verificaciones (anuncios y Search Console) que se leen en la raíz exacta.

## Probar y generar

```bash
python3 -B -m unittest discover -s tools      # pruebas
python3 -B tools/publicar.py                   # actualizar jornadas (admite números de jornada)
python3 -B tools/publicar.py --verificar-web   # comprobar la publicación
python3 -B tools/guias.py                      # reconstruir las guías
```

Solo biblioteca estándar de Python. `publicar.py` sale con 2 si alguna jornada falla los
controles (conserva su última copia y publica las demás).

## Despliegue

- **GitHub Pages en modo «legacy», rama `main`, carpeta raíz**: todo push a `main` se publica
  en minutos. Sin Jekyll (`.nojekyll`), así que **cualquier fichero del repo es público en la
  web**, incluido este.
- Workflow `.github/workflows/jornadas.yml` («Publicar jornadas»): cron a los minutos 17 y 47
  de cada hora, en push a `main` que toque `tools/**` o el propio workflow, y manual. Pasa las
  pruebas, ejecuta `publicar.py`, hace commit como `github-actions[bot]` y, si Pages no ha
  construido la última revisión, la pide. Usa solo el `GITHUB_TOKEN` automático.
- **El cron de GitHub en esta cuenta arranca horas tarde**, así que desde el 17/12/2026 el
  servidor de QuiniAI lanza este workflow cada 30 min (`workflow_dispatch`). La antigua tarea
  del Mac está retirada: no recrearla.
- El bot hace muchos commits al día: haz `git pull --rebase` antes de empujar.

## Reglas del contenido (ver también README)

- Tras la primera hora de inicio programada de una jornada, precios y porcentajes previos
  quedan **congelados**. Las jornadas recuperadas después de jugarse no inventan precios ni
  columnas y solo enseñan cuántos signos acertó el favorito del público.
- El pronóstico que abre cada jornada es el signo más probable según las cuotas guardadas antes
  del primer partido; si faltan, el más jugado por el público, y se indica.
- El boleto cambia de formato al empezar la jornada («15/12/2026» → «2026-12-15 21:00:00»,
  «R.MADRID» → «REAL MADRID (M)»): `mismo_cruce` lo reconoce. Ese cambio tumbó la publicación
  el 16/12/2026 («Calendario no verificado»); arreglado en 0e0b3f4.
- No cambiar títulos, textos ni palabras clave sin hablarlo antes (hay una medición de
  indexación en curso; detalles en el repo privado).

## Ramas abiertas

Ninguna rama ni PR abiertos a 18/12/2026.

## Secretos necesarios

Este repo no necesita secretos propios.

| Nombre | Host | Para qué |
|---|---|---|
| `GITHUB_TOKEN` (automático) | GitHub Actions | Commit de las jornadas y petición de build de Pages |
| `QUINIAI_WEB_GITHUB_TOKEN` | Variables del servidor de QuiniAI (no aquí) | Token limitado a este repo con el que el servidor lanza `jornadas.yml` |
