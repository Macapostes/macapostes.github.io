"""Porcentajes de la jornada en curso y calculadora de reducidas, enlazadas desde cada jornada."""
import json

import jornadas as j


def guia(slug, title, h1, desc, intro, contenido):
    url = f"{j.SITE}/{slug}/"
    html = j._head(title + " | QuiniAI", desc, url, {
        "@context": "https://schema.org", "@graph": [
            {"@type": "WebPage", "name": title, "description": desc, "inLanguage": "es-ES", "url": url},
            j._miga([("QuiniAI", j.SITE + "/"), (h1, url)])]}, og_type="website")
    html += f"""<main><section class="hero"><div class="wrap">
<nav class="miga" aria-label="Migas"><a href="/">Inicio</a> › {h1}</nav><h1>{h1}</h1>
<p class="lede">{intro}</p></div></section>
<section><div class="wrap">{contenido}</div></section>
<section class="final"><div class="wrap"><h2>Prueba con la próxima jornada</h2>
<p><a href="/pronosticos-quiniela/">Consulta los 15 partidos</a> o prepara tu columna en la app.
La descarga es gratuita y los análisis de IA usan créditos.</p>{j.CTA}</div></section></main>{j.PIE}</body></html>"""
    d = j.ROOT / slug
    d.mkdir(exist_ok=True)
    (d / "index.html").write_text(html)


def _con_reparto(snap):
    return sum(bool(p.get("lae")) for p in snap["partidos"]) >= 10


def elegir(snaps):
    """(jornada que se enseña, próxima que aún no tiene reparto). La más cercana sin jugar manda."""
    por_fecha = sorted(snaps, key=lambda s: j._rango(s)[0])
    previas = [s for s in por_fecha if j._estado(s) == "previa"]
    empezadas = [s for s in reversed(por_fecha) if j._estado(s) != "previa" and _con_reparto(s)]
    if previas and _con_reparto(previas[0]):
        return previas[0], None
    en_juego = [s for s in empezadas if j._estado(s) == "en_juego"]
    return next(iter(en_juego + empezadas), None), next(iter(previas), None)


def _ruta(snap):
    return f"/{j.SECCION}/{j.slug(snap['jornada'], snap['temporada'])}/"


def porcentajes(snaps):
    snap, pendiente = elegir(snaps)
    out = []
    if pendiente:
        n = pendiente["jornada"]
        out.append(f'<div class="nota"><p><strong>Jornada {n}:</strong> Loterías todavía no ha publicado el reparto. '
                   f'Aparecerá aquí en cuanto salga. Mientras tanto, mira <a href="{_ruta(pendiente)}">el pronóstico '
                   f'de la jornada {n} según las cuotas</a>.</p></div>')
    if not snap:
        return "\n".join(out)
    n, filas = snap["jornada"], [p for p in snap["partidos"] if p.get("lae")]
    cuando = j._hora_txt(max(p.get("datos_de") or snap["actualizada"] for p in filas))
    out.append(f"<h2>Jornada {n}: qué marca el público</h2>")
    out.append(f'<p class="sub">{"Datos" if j._estado(snap) == "previa" else "La jornada ya ha empezado. Datos"} '
               f'guardados el {cuando} (hora de Madrid). Arriba, el porcentaje de quinielas con cada signo. '
               'Debajo, en pequeño, lo que dicen las cuotas (un guion si faltan).</p>')
    out.append('<table class="prono tres"><thead><tr><th>Partido</th><th>1</th><th>X</th><th>2</th></tr></thead><tbody>')
    for p in filas:
        fav, mercado = j._fav(p["lae"])[0], p.get("mercado")
        celdas = ""
        for k in "1X2":
            v = j._num(p["lae"][k]) + "&nbsp;%"
            celdas += (f"<td>{'<b>' + v + '</b>' if k == fav else v}"
                       f"<small>{j._num(mercado[k]) + '&nbsp;%' if mercado else '–'}</small></td>")
        out.append(f'<tr><td><a href="{_ruta(snap)}#partido-{p["n"]}">{p["n"]}. {j.e(j._partido(p))}</a></td>{celdas}</tr>')
    out.append("</tbody></table>")
    out.append("<p>El partido 15 no aparece porque el Pleno se juega a goles y tiene otro reparto.</p>")
    difs = sorted(((p["lae"][k] - p["mercado"][k], k, p) for p in filas if p.get("mercado") for k in "1X2"),
                  key=lambda x: -abs(x[0]))
    vistos, li = set(), []
    for d, k, p in difs:
        if abs(d) < 5 or p["n"] in vistos or len(li) == 4:
            continue
        vistos.add(p["n"])
        signo = {"1": f"la victoria de {p['local']}", "X": "el empate", "2": f"la victoria de {p['visitante']}"}[k]
        li.append(f"<li><strong>{j.e(j._partido(p))}:</strong> {j.e(signo)} va en el {j._num(p['lae'][k])} % de las quinielas "
                  f"y las cuotas le dan un {j._num(p['mercado'][k])} %.</li>")
    if li:
        out.append('<h2>Dónde no coinciden el público y las cuotas</h2><ul class="vistazo">' + "".join(li) + "</ul>")
    out.append(f'<p><a href="{_ruta(snap)}">Ver la jornada {n} completa</a></p>' + j.AVISO)
    return "\n".join(out)


EXPLICACION = """<h2>¿Qué significa un 11 % al empate?</h2>
<p>En la previa del Antequera – Villarreal de la <a href="/pronosticos-quiniela/jornada-30-2026-27/#partido-1">jornada 30</a>,
el 14 de diciembre de 2026 a las 16:26, el 11 % del reparto correspondía a la X. Es decir, unas 11 de cada 100 selecciones marcaban empate.</p>
<div class="nota"><b>El mismo encuentro, dos lecturas</b>
<p>Público · 1 del 18 % · X del 11 % · 2 del 71 %</p>
<p>Mercado · 1 del 15,2 % · X del 19,6 % · 2 del 65,2 %</p></div>
<h2>Cómo se calcula el porcentaje del mercado</h2>
<p>Las cuotas del ejemplo eran 6,00, 4,665 y 1,40. Dividimos uno entre cada cuota y sumamos los tres valores.
Al dividir el inverso de la cuota del empate entre esa suma, obtenemos el 19,6 % tras redondear. Este ajuste elimina el margen conjunto.</p>
<p>La diferencia en la X es de 8,6 puntos. Un doble 12 dejaría ese resultado fuera. Ninguna de las dos cifras garantiza el desenlace.</p>
<h2>¿Qué ocurre si faltan cuotas?</h2>
<p>Para el Cádiz – Sporting aún faltaban precios en esa misma consulta. El reparto era 42 / 26 / 32. Se puede consultar la preferencia del público, pero calcular una cuota invirtiendo esa cifra repetiría la misma información.</p>
<p><a href="/quiniela-reducida/">Entender el alcance de una reducida</a></p>"""


def estadisticas(snaps):
    completas = [s for s in snaps if j._estado(s) == "cerrada"
                 and len(s["partidos"]) == 15
                 and all(p.get("resultado") in ("1", "X", "2") for p in s["partidos"][:14])]
    if not completas:
        return "<p>Aún no hay jornadas completas en el archivo.</p>"
    filas = []
    totales = dict.fromkeys("1X2", 0)
    for s in sorted(completas, key=lambda x: (x["temporada"], x["jornada"]), reverse=True):
        signos = [p["resultado"] for p in s["partidos"][:14]]
        for k in totales:
            totales[k] += signos.count(k)
        celdas = "".join(f"<td>{signos.count(k)}</td>" for k in totales)
        filas.append(f'<tr><td><a href="{_ruta(s)}">J{int(s["jornada"])} '
                     f'<small>{j.e(s["temporada"].replace("-", "/"))}</small></a></td>{celdas}'
                     f'<td>{14 - signos.count("1")}</td></tr>')
    n = sum(totales.values())
    def dato(k):
        return f"{totales[k]} ({j._num(round(100 * totales[k] / n, 1))} %)"
    return f"""<h2>¿Cuántos empates han salido en La Quiniela?</h2>
<p>El archivo recoge {n} partidos de {len(completas)} {"jornada completa" if len(completas) == 1 else "jornadas completas"}.
Hubo <strong>{dato("X")} empates</strong>. Los equipos locales ganaron {dato("1")} partidos y los visitantes, {dato("2")}.</p>
<h2>Resultados por jornada</h2>
<p>Abre una jornada para comprobar sus signos y los marcadores disponibles. Las variantes son la suma de empates (X) y victorias visitantes (2).</p>
<table class="prono"><thead><tr><th>Jornada</th><th>1</th><th>X</th><th>2</th><th>Variantes</th></tr></thead>
<tbody>{"".join(filas)}</tbody></table>
<h2>Cómo interpretar la tabla</h2>
<p>Si una jornada tiene cuatro equis y tres doses, suma siete variantes. Los otros siete partidos terminaron con victoria local.
La <a href="/quiniela-condicionada/">calculadora de condicionadas</a> permite ver qué columnas encajan con un número concreto de variantes.</p>
<p>Contamos los primeros 14 signos de cada jornada cerrada de nuestro archivo, a partir de los resultados de Loterías y Apuestas del Estado.
Excluimos el Pleno al 15, que se expresa en goles, y las jornadas pendientes o incompletas. La tabla se actualiza al cierre de cada jornada.</p>
<p>Esta muestra solo describe los partidos de la tabla. Para la próxima jornada puedes consultar
<a href="/porcentajes-quiniela/">qué signos marca el público y qué indican las cuotas</a>.</p>"""


CONDICIONADA = """<h2>¿Qué es una quiniela condicionada?</h2>
<p>Es una combinación de dobles y triples en la que eliges qué columnas conservar.
Por ejemplo, con cuatro triples hay 81 columnas posibles. Si pides exactamente una X y un 2, quedan 12.
Los otros dos partidos tienen que ser victorias locales.</p>
<h2>Calculadora de variantes, equis y doses</h2>
<p>Prueba con un grupo de dos a catorce partidos. Escribe los signos de cada doble o triple separados por espacios.
Los demás partidos se consideran fijos. Puedes dejar cualquier filtro vacío.</p>
<form id="condiciones" hidden>
<label for="grupo">Dobles y triples del grupo</label>
<input id="grupo" value="1X2 1X2 1X2 1X2" spellcheck="false" maxlength="80">
<div class="filtros">
<label>Variantes<input id="variantes" placeholder="Todas" inputmode="numeric" maxlength="2"></label>
<label>Equis<input id="equis" value="1" placeholder="Todas" inputmode="numeric" maxlength="2"></label>
<label>Doses<input id="doses" value="1" placeholder="Todos" inputmode="numeric" maxlength="2"></label>
</div>
<button type="reset">Restablecer ejemplo</button>
<p role="status" id="recuento"></p>
</form>
<script defer src="/assets/condiciones.js?v=2"></script>
<h2>Cómo se cuentan las 12 columnas del ejemplo</h2>
<p>La X puede ocupar cualquiera de los cuatro partidos. Para cada posición quedan tres sitios para el 2.
En total hay 4 × 3 = 12 columnas. A 0,75 € por columna, el importe orientativo es 9 € frente a los 60,75 € de las 81 iniciales.</p>
<p>Por ejemplo, <b>1 X 2 1</b> cumple las dos condiciones. <b>1 X X 1</b> también tiene dos variantes,
pero se descarta porque tiene dos empates y ninguna victoria visitante.</p>
<h2>¿Por qué a veces salen cero columnas?</h2>
<p>Cada X y cada 2 cuentan como una variante. Pedir tres variantes, una X y un 2 es incompatible.
También importan los signos de partida. Con dos dobles 1X, ninguna combinación contiene un 2.</p>
<h2>¿En qué se diferencia de una reducida?</h2>
<p>Una <a href="/quiniela-reducida/">quiniela reducida</a> selecciona columnas con una matriz fija.
La condicionada conserva las que cumplen tus filtros. Si el resultado queda fuera del filtro, también queda fuera de las columnas.</p>
<p>Este simulador usa cantidades exactas en un único grupo, sin complementos ni Pleno al 15.
El importe es orientativo. Puedes consultar la <a href="https://www.loteriasyapuestas.es/f/loterias/documentos/Quiniela/Ayuda%20Condicionadas.pdf">ayuda de Loterías sobre condicionadas</a>
y las <a href="/estadisticas-quiniela/">variantes de jornadas anteriores</a>.</p>"""


def generar():
    snaps = [json.loads(p.read_text()) for p in j.DATA.glob("jornada-*.json")]
    guia("estadisticas-quiniela", "Estadísticas 1X2 de La Quiniela por jornada",
         "Estadísticas de La Quiniela por jornada",
         "Consulta el histórico de resultados de La Quiniela. Compara victorias locales, empates, victorias visitantes y variantes de cada jornada cerrada. +18.",
         "Cuántas veces salió cada signo y cuántas variantes hubo en cada jornada del archivo.", estadisticas(snaps))
    guia("quiniela-condicionada", "Quiniela condicionada con calculadora y ejemplos",
         "Cómo hacer una quiniela condicionada",
         "Calcula cuántas columnas quedan al filtrar dobles y triples por variantes, equis y doses. Ejemplos con cuatro triples y coste orientativo. +18.",
         "Elige un grupo de partidos y comprueba qué cambia al limitar los empates o las victorias visitantes.", CONDICIONADA)
    activa, pendiente = elegir(snaps)
    titulo = "Porcentajes de la quiniela de esta jornada"
    if activa and not pendiente:
        titulo = f"Porcentajes de La Quiniela de la jornada {activa['jornada']} · LAE y cuotas"
    guia("porcentajes-quiniela", titulo, titulo,
         "Qué marca el público en cada partido de esta jornada de La Quiniela y en cuáles no coincide con las cuotas. +18.",
         "Qué marca el público en cada partido y en cuáles no coincide con las cuotas.",
         porcentajes(snaps) + EXPLICACION)
    guia("quiniela-reducida", "Quiniela reducida: calculadora de apuestas", "Calculadora de quinielas reducidas",
         "Calcula cuántas apuestas y cuántos euros cuesta cada reducción oficial de La Quiniela según tus dobles y triples. +18.",
         "Compara cuántas apuestas contiene cada reducción y qué parte de las combinaciones posibles queda incluida.",
         """<label for="tipo"><b>Elige una reducción</b></label>
<select id="tipo" style="display:block;width:100%;margin:16px 0;padding:14px;font:inherit;border:1px solid #aeb8cf;border-radius:12px">
<option value="0,4,9">R1 · 4 triples</option><option value="7,0,16" selected>R2 · 7 dobles</option>
<option value="3,3,24">R3 · 3 dobles y 3 triples</option><option value="6,2,64">R4 · 6 dobles y 2 triples</option>
<option value="0,8,81">R5 · 8 triples</option><option value="11,0,132">R6 · 11 dobles</option></select>
<div class="nota" aria-live="polite"><h2 id="coste">16 apuestas · 12,00 €</h2>
<p id="alcance">De las 128 combinaciones posibles se incluyen 16. Quedan fuera 112.</p></div>
<small>Cálculo orientativo con 0,75 € por apuesta. Sin complementos.</small>
<h2>Cuánto cuesta cada quiniela reducida</h2>
<p>Las seis reducciones base, sin dobles ni triples adicionales. La columna «Directa» cuenta todas las combinaciones posibles antes de aplicar la reducción.</p>
<table class="prono"><thead><tr><th>Reducción</th><th>Directa</th><th>Reducida</th><th>Coste</th></tr></thead>
<tbody>
<tr><td>R1 · 4 triples</td><td>81</td><td>9</td><td>6,75 €</td></tr>
<tr><td>R2 · 7 dobles</td><td>128</td><td>16</td><td>12 €</td></tr>
<tr><td>R3 · 3 dobles y 3 triples</td><td>216</td><td>24</td><td>18 €</td></tr>
<tr><td>R4 · 6 dobles y 2 triples</td><td>576</td><td>64</td><td>48 €</td></tr>
<tr><td>R5 · 8 triples</td><td>6.561</td><td>81</td><td>60,75 €</td></tr>
<tr><td>R6 · 11 dobles</td><td>2.048</td><td>132</td><td>99 €</td></tr>
</tbody></table>
<p class="sub">Fuente de las combinaciones base · <a href="https://www.loteriasyapuestas.es/f/loterias/documentos/Quiniela/Como%20jugar/GUIA_DEL_QUINIELISTA.pdf">Guía del quinielista de Loterías</a>.</p>
<h2>¿Por qué siete dobles dan 128 combinaciones?</h2><p>Cada doble ofrece dos signos. Con siete dobles, multiplicar dos por sí mismo siete veces da 128. En una R2 solo se incluyen 16 de esas combinaciones.</p>
<p>Por ejemplo, acertar en cada uno de los dobles un signo de los que has marcado no asegura que los catorce signos coincidan en una de las 16 apuestas. La fracción de combinaciones incluidas tampoco equivale a la probabilidad de acertar.</p>
<h2>¿Qué diferencia hay con una condicionada?</h2>
<p>La reducida aplica una matriz definida. La <a href="/quiniela-condicionada/">quiniela condicionada</a> filtra según reglas que eliges, como el número de empates admitidos. Si pides al menos un empate, quedan fuera todas las columnas del grupo sin ninguna X.</p>
<p><a href="/porcentajes-quiniela/">Comparar el reparto del público y el mercado</a></p>
<script>
const tipo=document.getElementById("tipo")
function calcular(){
  const [d,t,n]=tipo.value.split(",").map(Number)
  const total=2**d*3**t
  document.getElementById("coste").textContent=n+" apuestas · "+(n*0.75).toLocaleString("es-ES",{style:"currency",currency:"EUR"})
  document.getElementById("alcance").textContent="De las "+total+" combinaciones posibles se incluyen "+n+". Quedan fuera "+(total-n)+"."
}
tipo.addEventListener("change",calcular)
calcular()
</script>""")


if __name__ == "__main__":
    generar()
