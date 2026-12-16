# QuiniAI

Landing de **QuiniAI**, la app para preparar La Quiniela con inteligencia artificial.

- Web: https://macapostes.github.io/
- App: https://play.google.com/store/apps/details?id=com.macapostes.quiniai

`app-ads.txt` sirve la verificación de AdMob y **no debe borrarse ni moverse**: Google lo
lee en la raíz del dominio.

## Publicación de jornadas

El flujo «Publicar jornadas» lee las rutas públicas del servidor en los minutos 17 y 47 de cada hora UTC y admite ejecución manual. No almacena claves de administración ni genera quinielas de clientes. Solo sube datos y páginas modificadas. El token temporal de Actions solicita una compilación de Pages de main si falta la última revisión.

Para verificar en local, ejecutar `python3 -B -m unittest discover -s tools`. Para reconstruir las guías, `python3 -B tools/guias.py`. Para actualizar las jornadas, `python3 -B tools/publicar.py`. Acepta números de jornada como argumentos para recuperar un hueco. El comando `python3 -B tools/publicar.py --verificar-web` comprueba la publicación.

Una jornada que falla conserva su última copia. El flujo publica las demás que hayan superado los controles y marca la ejecución fallida. Tras la primera hora de inicio programada, los precios y porcentajes previos quedan congelados. Las jornadas sin previa se recuperan sin inventar precios ni columnas. Las notas editoriales se mantienen aparte en data/notas.

El boleto cambia de aspecto cuando empieza la jornada: la fecha pasa de «15/12/2026» a «2026-12-15 21:00:00» y los equipos de «R.MADRID» a «REAL MADRID (M)». `mismo_cruce` reconoce que es el mismo partido y conserva los nombres y la previa guardados.

El pronóstico que abre cada jornada es el signo más probable según las cuotas guardadas antes del primer partido. Si a un partido le faltan, usa el más jugado por el público y lo indica. Las jornadas recuperadas después de jugarse no tienen pronóstico publicado y solo enseñan cuántos signos acertó el favorito del público.
