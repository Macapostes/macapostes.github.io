"""Guías de incorporación enlazadas desde cada jornada."""
import jornadas as j

def guia(slug, title, intro, contenido):
    url = f"{j.SITE}/{slug}/"
    html = j._head(title + " | QuiniAI", intro, url, {
        "@context": "https://schema.org", "@type": "WebPage", "name": title,
        "description": intro, "inLanguage": "es-ES", "url": url})
    html += f"""<main><section class="hero"><div class="wrap"><h1>{title}</h1>
<p class="lede">{intro}</p></div></section>
<section><div class="wrap">{contenido}</div></section>
<section class="final"><div class="wrap"><h2>Prueba con la próxima jornada</h2>
<p><a href="/pronosticos-quiniela/">Consulta los 15 partidos</a> o prepara tu columna en la app.
La descarga es gratuita y los análisis de IA usan créditos.</p>{j.CTA}</div></section></main>{j.PIE}</body></html>"""
    d = j.ROOT / slug
    d.mkdir(exist_ok=True)
    (d / "index.html").write_text(html)


def generar():
    guia("porcentajes-quiniela", "Porcentajes de la quiniela y cuotas de mercado",
          "El reparto de LAE indica lo que ha elegido el público. Las cuotas permiten calcular otra referencia para el 1, la X y el 2.",
          """<h2>¿Qué significa un 11 % al empate?</h2>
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
<p><a href="/quiniela-reducida/">Entender el alcance de una reducida</a></p>""")
    guia("quiniela-reducida", "Calculadora de quinielas reducidas",
          "Compara cuántas apuestas contiene cada reducción y qué parte de las combinaciones posibles queda incluida.",
          """<label for="tipo"><b>Elige una reducción</b></label>
<select id="tipo" style="display:block;width:100%;margin:16px 0;padding:14px;font:inherit;border:1px solid #aeb8cf;border-radius:12px">
<option value="0,4,9">R1 · 4 triples</option><option value="7,0,16" selected>R2 · 7 dobles</option>
<option value="3,3,24">R3 · 3 dobles y 3 triples</option><option value="6,2,64">R4 · 6 dobles y 2 triples</option>
<option value="0,8,81">R5 · 8 triples</option><option value="11,0,132">R6 · 11 dobles</option></select>
<div class="nota" aria-live="polite"><h2 id="coste">16 apuestas · 12,00 €</h2>
<p id="alcance">De las 128 combinaciones posibles se incluyen 16. Quedan fuera 112.</p></div>
<small>Cálculo orientativo con 0,75 € por apuesta. Sin complementos.</small>
<h2>¿Por qué siete dobles dan 128 combinaciones?</h2><p>Cada doble ofrece dos signos. Con siete dobles, multiplicar dos por sí mismo siete veces da 128. En una R2 solo se incluyen 16 de esas combinaciones.</p>
<p>Por ejemplo, acertar en cada uno de los dobles un signo de los que has marcado no asegura que los catorce signos coincidan en una de las 16 apuestas. La fracción de combinaciones incluidas tampoco equivale a la probabilidad de acertar.</p>
<h2>¿Qué diferencia hay con una condicionada?</h2>
<p>La reducida aplica una matriz definida. La condicionada filtra según reglas que eliges, como el número de empates admitidos. Si pides al menos un empate, quedan fuera todas las columnas del grupo sin ninguna X.</p>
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
