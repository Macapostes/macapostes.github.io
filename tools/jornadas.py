#!/usr/bin/env python3
"""Páginas de pronósticos por jornada de La Quiniela para macapostes.github.io.

Dos pasos, separados a propósito:

  1) datos: lee del backend de QuiniAI (endpoints públicos /partidos y
     /home/jornada, sin coste) los 15 partidos, horarios, resultados,
     porcentajes de la LAE y, si hay, cuotas de Pinnacle y clasificación.
     Guarda una foto en data/jornadas/jornada-N-AAAA-AA.json.
     Los datos previos al partido (cuotas, clasificación) solo se actualizan
     mientras el partido está pendiente: después del pitido se conservan
     los de la previa (las cuotas en vivo de un partido jugado no sirven).
     --quiniela ID añade la columna de la IA desde una avanzada YA generada
     y guardada (endpoint admin de solo lectura; NO genera nada ni gasta
     créditos). Necesita QUINIAI_ADMIN_KEY o /home/box/.quiniai_admin_key.

  2) html: genera /pronosticos-quiniela/ (índice), una página por jornada,
     y reescribe sitemap.xml. Sin red.

  columna: carga la columna de una avanzada que ya no está en el backend
     (las no aceptadas se borran) desde una copia local: JSON del admin +
     PDF o texto del informe. Ejemplo (J25):
       python3 tools/jornadas.py columna 25 --json data/columnas/jornada-25-2026-27-hilo-1340.json \
         --texto data/columnas/jornada-25-2026-27-hilo-1340.txt --hilo URL_DEL_HILO
     Ojo: la columna de la casa de la J25 es la condicionada 1340 del hilo de
     apertura de X (37 apuestas, 27,75 €), NO la reducida 1381.
     «datos» sin --quiniela conserva la columna que ya haya en la foto.

Uso típico cada semana:
  python3 tools/jornadas.py datos 27
  python3 tools/jornadas.py datos 27 --quiniela 1400   # si hay columna de la casa
  python3 tools/jornadas.py html
  git add -A && git commit -m "Jornada 27" && git push

Texto propio de la jornada (opcional): data/notas/jornada-N-AAAA-AA.html
(HTML sencillo: <p>, <ul>, <strong>). Solo datos reales; nada inventado.
Solo librería estándar de Python (+ pdftotext opcional para las columnas).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "jornadas"
NOTAS = ROOT / "data" / "notas"
SECCION = "pronosticos-quiniela"
GUIAS = ("porcentajes-quiniela", "quiniela-reducida", "quiniela-condicionada", "estadisticas-quiniela")
SITE = "https://macapostes.github.io"
BACKEND = "https://quiniela-backend-production-cb1a.up.railway.app"
PLAY = "https://play.google.com/store/apps/details?id=com.macapostes.quiniai"
APPSTORE = "https://apps.apple.com/app/id6824570063"
PRIVACIDAD = "https://macapostes.github.io/quiniai-privacy/"
from zoneinfo import ZoneInfo
MADRID = ZoneInfo("Europe/Madrid")

# ---------------------------------------------------------------- nombres
NOMBRES = {
    "AVILA": "Ávila", "MJALLBY": "Mjällby", "RACING S.": "Racing de Santander",
    "R.SOCIEDAD": "Real Sociedad", "R.MADRID": "Real Madrid", "ATH.CLUB": "Athletic Club",
    "AT.MADRID": "Atlético de Madrid", "R.ZARAGOZA": "Real Zaragoza", "R.MAJADAHONDA": "Rayo Majadahonda",
    "ATL.PASO": "Atlético Paso", "CD.CORIA": "Coria", "SESTAO RIVER": "Sestao River",
    "RAYO": "Rayo Vallecano", "ANDORRA FC": "Andorra", "R.OVIEDO": "Real Oviedo",
    "R.BETIS": "Real Betis", "R.VALLADOLID": "Real Valladolid", "R.RACING": "Racing",
    "MAN.UNITED": "Manchester United", "MAN.CITY": "Manchester City", "B.DORTMUND": "Borussia Dortmund",
    "ST.JOHNSTONE": "St. Johnstone", "SC.U.TORREENSE": "Torreense",
    "R.ÁVILA": "Real Ávila", "RACING": "Racing de Santander", "DEPORTIVO": "Deportivo", "ESPANYOL": "Espanyol",
}


def nombre(raw: str) -> str:
    s = re.sub(r"\s*\(M\)$", "", str(raw or "").strip())
    if re.search(r"\(F\)$", s):
        return nombre(s[:-3]) + " (fem.)"
    corto = re.sub(r"\.\s+", ".", s.upper())
    if corto in NOMBRES:
        return NOMBRES[corto]
    if any(c.islower() for c in s):
        return s
    return " ".join(w[:1].upper() + w[1:].lower() if len(w) > 2 else w for w in s.split())


def slug(j: int, temporada: str) -> str:
    return f"jornada-{j}-{temporada}"


def temporada_label(t: int) -> str:
    return f"{t}-{str(t + 1)[-2:]}"


# ---------------------------------------------------------------- red
def _get(url: str, admin: bool = False):
    req = urllib.request.Request(url, headers={"User-Agent": "quiniai-web/1.0"})
    if admin:
        key = os.environ.get("QUINIAI_ADMIN_KEY") or Path("/home/box/.quiniai_admin_key").read_text().strip()
        req.add_header("X-Admin-Key", key)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    time.sleep(1.0)  # de una en una, sin saturar el backend
    return data


def _pct(a, b, c):
    try:
        v = [float(a), float(b), float(c)]
    except (TypeError, ValueError):
        return None
    if not (95 <= sum(v) <= 105):
        return None
    return {"1": round(v[0], 1), "X": round(v[1], 1), "2": round(v[2], 1)}


def _liga(nombre_liga: str | None) -> str | None:
    n = (nombre_liga or "").upper()
    if "LALIGA 2" in n:
        return "Segunda"
    if "LALIGA" in n:
        return "Primera"
    return None


def _previa(home_p: dict) -> dict:
    """Cuotas reales (solo casa de apuestas, nunca estimadas) y clasificación."""
    ctx = home_p.get("contexto_backend") or {}
    out: dict = {}
    odds = ctx.get("odds") or {}
    casa = ctx.get("bookmaker")
    try:
        o = {k: float(odds[k]) for k in ("1", "X", "2")}
        if casa and all(v > 1 for v in o.values()):
            out["cuotas"] = {**o, "casa": casa}
            norm = (ctx.get("market_context") or {}).get("normalized_percent") or {}
            m = _pct(norm.get("1"), norm.get("X"), norm.get("2"))
            if m:
                out["mercado"] = m
    except (KeyError, TypeError, ValueError):
        pass
    h = ctx.get("history_context") or {}
    if h.get("supported") and (h.get("table_quality") or {}).get("positions_usable"):
        for lado, k in (("home", "local"), ("away", "visitante")):
            t = (h.get(lado) or {}).get("table") or {}
            liga = _liga(t.get("league_name"))
            if t.get("position") and liga:
                out.setdefault("tabla", {})[k] = {"puesto": int(t["position"]), "puntos": t.get("points"), "liga": liga}
            # La racha de cinco partidos del proveedor llegaba desfasada (J26: daba
            # GGGGG al Real Madrid dos días después de perder con el Alavés). No se usa.
    return out


def cmd_datos(args) -> None:
    j = int(args.jornada)
    partidos = _get(f"{BACKEND}/partidos?jornada={j}")["partidos"]
    home = _get(f"{BACKEND}/home/jornada/{j}")
    temporada = temporada_label(int(home.get("temporada") or args.temporada))
    path = DATA / f"{slug(j, temporada)}.json"
    previo = json.loads(path.read_text()) if path.exists() else {}
    prev_by = {p["n"]: p for p in previo.get("partidos", [])}
    home_by = {p["id"]: p for p in home.get("partidos", [])}
    ahora = dt.datetime.now(MADRID).strftime("%Y-%m-%dT%H:%M:%S%z")
    filas = []
    for p in sorted(partidos, key=lambda x: x["id"]):
        n = int(p["id"])
        old = prev_by.get(n, {})
        pendiente = (p.get("estado_partido") == "pendiente") and not p.get("resultado")
        fila = {
            "n": n, "local": nombre(p["local"]), "visitante": nombre(p["visitante"]),
            "local_lae": p["local"], "visitante_lae": p["visitante"],
            "fecha": p.get("fecha"), "hora": p.get("hora"),
            "resultado": p.get("resultado") or None, "marcador": p.get("marcador") or None,
        }
        hp = home_by.get(n, {})
        lae = None
        if n != 15:  # /partidos no siempre trae el reparto LAE; /home/jornada sí
            lae = _pct(p.get("pct_1"), p.get("pct_x"), p.get("pct_2")) or _pct(hp.get("pct_1"), hp.get("pct_x"), hp.get("pct_2"))
        quin = _pct(p.get("informed_pct_1"), p.get("informed_pct_x"), p.get("informed_pct_2")) if n != 15 else None
        if pendiente or not old:
            fila["lae"] = lae
            fila["quinielistas"] = quin
            fila.update(_previa(home_by.get(n, {})) if pendiente else {})
            fila["datos_de"] = ahora
        else:
            for k in ("lae", "quinielistas", "cuotas", "mercado", "tabla", "datos_de"):
                if k in old:
                    fila[k] = old[k]
            if not fila.get("lae") and lae:
                fila["lae"] = lae
        filas.append(fila)
    snap = {
        "jornada": j, "temporada": temporada,
        "publicada": previo.get("publicada") or ahora[:10],
        "actualizada": ahora,
        "fuente": "Backend de QuiniAI: calendario, resultados y porcentajes de Loterías y Apuestas del Estado; cuotas Pinnacle; clasificación ESPN.",
        "partidos": filas,
        "columna": previo.get("columna"),
    }
    if args.quiniela:
        snap["columna"] = columna_desde_quiniela(int(args.quiniela), j)
    if snap.get("columna"):
        _puntuar(snap)
    DATA.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n")
    print(f"ok {path.relative_to(ROOT)}")


def columna_desde_quiniela(qid: int, jornada: int) -> dict:
    """Columna de una avanzada YA generada (lectura admin; no genera ni cobra)."""
    d = _get(f"{BACKEND}/admin/quiniela/{qid}", admin=True)
    return _columna_desde_admin(d, qid, jornada, _columnas_pdf((d.get("fila") or {}).get("pdf_url")))


def _columna_desde_admin(d: dict, qid: int, jornada: int, cols: list[str] | None) -> dict:
    fila = d.get("fila") or {}
    if int(fila.get("jornada") or 0) != jornada:
        sys.exit(f"La quiniela {qid} es de la jornada {fila.get('jornada')}, no de la {jornada}")
    r = d.get("informe_resumen") or {}
    preds = []
    for p in d.get("predicciones") or []:
        txt = str(p.get("justificacion") or "").strip()
        if re.search(r"\b1 entre \d|\bP\d{1,2}\b", txt):
            txt = ""  # nada de códigos ni «1 entre X» de cara al público
        preds.append({"n": int(p["partido"]), "signo": str(p.get("seleccion") or ""), "tipo": p.get("tipo"), "por_que": txt})
    creada = fila.get("creada_en") or ""
    try:
        c = dt.datetime.fromisoformat(creada).replace(tzinfo=dt.timezone.utc).astimezone(MADRID)
        creada = c.strftime("%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        pass
    col = {
        "quiniela_id": qid, "generada": creada, "tipo": r.get("tipo_quiniela"),
        "estrategia": r.get("estrategia_aplicada"), "apuestas": r.get("numero_apuestas_total"),
        "coste": r.get("presupuesto_estimado"), "signos": sorted(preds, key=lambda x: x["n"]),
        "pleno15": f"{r.get('pleno15_local')}-{r.get('pleno15_visitante')}" if r.get("pleno15_local") is not None else None,
    }
    if r.get("tipo_quiniela") == "condicionada" and r.get("cond_ids"):
        col["condiciones"] = {"partidos": [int(x) for x in r["cond_ids"]], **(r.get("condiciones") or {})}
    if cols:
        if col.get("apuestas") and len(cols) != int(col["apuestas"]):
            sys.exit(f"El PDF trae {len(cols)} columnas y la quiniela dice {col['apuestas']}")
        col["columnas"] = cols
    return col


def cmd_columna(args) -> None:
    """Columna de una avanzada ya BORRADA del backend, desde una copia local
    (JSON del endpoint admin + texto o PDF del informe). Sin red."""
    j = int(args.jornada)
    path = next(DATA.glob(f"jornada-{j}-*.json"), None)
    if not path:
        sys.exit("Primero: datos " + str(j))
    snap = json.loads(path.read_text())
    d = json.loads(Path(args.json).read_text())
    qid = int((d.get("fila") or {}).get("id") or 0)
    src = Path(args.texto)
    txt = subprocess.run(["pdftotext", "-layout", str(src), "-"], capture_output=True, text=True, check=True).stdout \
        if src.suffix.lower() == ".pdf" else src.read_text()
    col = _columna_desde_admin(d, qid, j, _columnas_desde_texto(txt))
    if args.hilo:
        col["hilo"] = args.hilo
    snap["columna"] = col
    _puntuar(snap)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n")
    print(f"ok {path.relative_to(ROOT)}: columna {qid}, {len(col.get('columnas') or [])} columnas")


def _columnas_pdf(url: str | None):
    if not url:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "q.pdf"
            urllib.request.urlretrieve(url, pdf)
            txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    except Exception as exc:  # pdftotext ausente o PDF caducado: se publica sin columnas
        print(f"aviso: sin columnas del PDF ({exc})")
        return None
    return _columnas_desde_texto(txt)


def _columnas_desde_texto(txt: str):
    """Tablas «Partido 1..14 × columnas» del informe; puede venir en varios bloques."""
    filas: dict[int, list[list[str]]] = {}
    for l in txt.splitlines():
        m = re.match(r"\s+(\d{1,2})\s+((?:[12X]\s+)+[12X])\s*$", l)
        if m and 1 <= int(m.group(1)) <= 14:
            filas.setdefault(int(m.group(1)), []).append(m.group(2).split())
    if sorted(filas) != list(range(1, 15)) or len({len(v) for v in filas.values()}) != 1:
        return None
    cols = []
    for b in range(len(filas[1])):
        bloque = [filas[n][b] for n in range(1, 15)]
        if len({len(x) for x in bloque}) != 1:
            return None
        cols += ["".join(c) for c in zip(*bloque)]
    return cols


def _puntuar(snap: dict) -> None:
    col = snap["columna"]
    res = {p["n"]: p.get("resultado") for p in snap["partidos"]}
    jugados = [n for n in range(1, 15) if res.get(n) in ("1", "X", "2")]
    col["jugados"] = len(jugados)
    col["aciertos_cubiertos"] = sum(1 for s in col["signos"] if s["n"] in jugados and res[s["n"]] in s["signo"])
    if col.get("columnas") and jugados:
        col["mejor_boleto"] = max(sum(1 for n in jugados if c[n - 1] == res[n]) for c in col["columnas"])


# ---------------------------------------------------------------- html
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
e = html.escape


def _fecha(s: str | None) -> dt.date | None:
    # El boleto pasa de «15/12/2026» a «2026-12-15 21:00:00» cuando empieza la jornada.
    for texto, formato in ((s or "", "%d/%m/%Y"), ((s or "")[:10], "%Y-%m-%d")):
        try:
            return dt.datetime.strptime(texto, formato).date()
        except ValueError:
            pass
    return None


def _fecha_larga(d: dt.date) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def _rango(snap: dict) -> tuple[dt.date | None, dt.date | None]:
    fs = [f for f in (_fecha(p.get("fecha")) for p in snap["partidos"]) if f]
    return (min(fs), max(fs)) if fs else (None, None)


def _rango_txt(snap) -> str:
    a, b = _rango(snap)
    if not a:
        return ""
    if a == b:
        return f"el {_fecha_larga(a)} de {a.year}"
    if a.month == b.month:
        return f"del {DIAS[a.weekday()]} {a.day} al {_fecha_larga(b)} de {b.year}"
    return f"del {_fecha_larga(a)} al {_fecha_larga(b)} de {b.year}"


def _num(v: float) -> str:
    return (f"{v:.0f}" if float(v).is_integer() else f"{v:.1f}").replace(".", ",")


def _euros(v: float) -> str:
    return f"{v:.0f}" if float(v).is_integer() else f"{v:.2f}".replace(".", ",")


def _cuota(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def _fav(pct: dict) -> tuple[str, float]:
    s = max(("1", "X", "2"), key=lambda k: pct[k])
    return s, pct[s]


def _quien(p: dict, s: str) -> str:
    return {"1": p["local"], "2": p["visitante"], "X": "el empate"}[s]


def _partido(p) -> str:
    return f"{p['local']}–{p['visitante']}"


def _estado(snap) -> str:
    ps = snap["partidos"]
    hechos = sum(1 for p in ps if p.get("resultado"))
    if hechos == 0 and not snap.get("iniciada"):
        return "previa"
    return "cerrada" if hechos == len(ps) else "en_juego"


def _lectura_partido(p: dict) -> list[str]:
    """Frases de datos (no predicciones) sobre el partido."""
    out = []
    lae, quin, mer = p.get("lae"), p.get("quinielistas"), p.get("mercado")
    if lae:
        s, v = _fav(lae)
        if v >= 65:
            out.append(f"El público lo tiene muy claro: el {_num(v)} % de las quinielas va con {_quien(p, s)}.")
        elif v <= 45:
            out.append(f"Es de los más repartidos de la jornada: ningún signo pasa del {_num(v)} % en las quinielas.")
        if mer:
            sm, vm = _fav(mer)
            d = lae[sm] - mer[sm]
            if abs(d) >= 5:
                mas = "más" if d > 0 else "menos"
                out.append(f"Las quinielas juegan a {_quien(p, sm)} {mas} de lo que le dan las casas de apuestas ({_num(lae[sm])} % frente a {_num(vm)} %).")
        if quin:
            sq, vq = _fav(quin)
            d = quin[sq] - lae[sq]
            if d >= 15:
                out.append(f"Los aficionados que siguen la quiniela de cerca son mucho más rotundos con {_quien(p, sq)}: {_num(quin[sq])} % frente al {_num(lae[sq])} % del público general.")
            elif d <= -15:
                out.append(f"Los aficionados que siguen la quiniela de cerca lo ven mucho menos claro: {_num(quin[sq])} % con {_quien(p, sq)}, frente al {_num(lae[sq])} % del público general.")
            elif sq != _fav(lae)[0] and abs(quin[sq] - lae[sq]) >= 5:
                out.append(f"Los aficionados que siguen la quiniela de cerca se inclinan por otro signo: {_num(quin[sq])} % con {_quien(p, sq)}.")
    elif p["n"] == 15 and p.get("cuotas"):
        c = p["cuotas"]
        s = min(("1", "X", "2"), key=lambda k: c[k])
        out.append(f"Para las casas de apuestas el favorito es {_quien(p, s)} (cuota {_cuota(c[s])}).")
    if mer and lae:
        signo = max("1X2", key=lambda k: abs(mer[k] - lae[k]))
        if abs(mer[signo] - lae[signo]) >= 4 and not any("casas de apuestas" in x for x in out):
            out.append(f"El signo {signo} reúne el {_num(lae[signo])} % de las apuestas y el "
                       f"{_num(mer[signo])} % del mercado sin margen.")
    return out


def _barra(pct: dict | None) -> str:
    if not pct:
        return '<span class="nd">Sin publicar</span>'
    s, _ = _fav(pct)
    celdas = "".join(
        f'<span class="pc{" top" if k == s else ""}"><b>{k}</b>{_num(pct[k])}&nbsp;%</span>' for k in ("1", "X", "2")
    )
    return f'<span class="pcs">{celdas}</span>'


def _signo_html(signo: str, resultado: str | None) -> str:
    out = []
    for s in ("1", "X", "2"):
        on = s in signo
        cls = "sg" + (" on" if on else "") + (" s" + s.lower() if on else "")
        if resultado and on:
            cls += " ok" if s == resultado else ""
        out.append(f'<span class="{cls}">{s}</span>')
    return '<span class="sgs">' + "".join(out) + "</span>"


def _resumen_columna(snap) -> str:
    col = snap.get("columna")
    if not col:
        return ""
    by = {p["n"]: p for p in snap["partidos"]}
    fijos, dobles, triples, contra = [], [], [], []
    for s in col["signos"]:
        p = by.get(s["n"])
        if not p or s["n"] > 14:
            continue
        if len(s["signo"]) == 1:
            fijos.append(f"{_partido(p)} ({s['signo']})")
        elif len(s["signo"]) == 2:
            dobles.append(f"{_partido(p)} ({s['signo']})")
        else:
            triples.append(_partido(p))
        if p.get("lae"):
            fs, fv = _fav(p["lae"])
            if fs not in s["signo"]:
                contra.append(f"en {_partido(p)} deja fuera {('el ' + fs) if fs != 'X' else 'la X'}, que marca el {_num(fv)} % del público")
    tipo = {"reducida": "reducida", "directa": "directa", "condicionada": "condicionada", "elige8": "Elige 8"}.get(col.get("tipo") or "", col.get("tipo") or "")
    perfil = {"arriesgada": "arriesgado", "equilibrada": "equilibrado", "conservadora": "conservador", "bote": "de bote"}.get(col.get("estrategia") or "", "")
    partes = []
    cab = "Quiniela " + tipo
    if col.get("apuestas"):
        cab += f" de {col['apuestas']} apuestas"
    if col.get("coste"):
        cab += f" ({_euros(float(col['coste']))} €)"
    if perfil:
        cab += f", perfil {perfil}"
    partes.append(f"<p><strong>{e(cab)}.</strong> {len(fijos)} partidos con un solo signo, {len(dobles)} con doble y {len(triples)} con triple.</p>")
    if triples:
        partes.append(f"<p><strong>Triples:</strong> {e(', '.join(triples))}.</p>")
    if dobles:
        partes.append(f"<p><strong>Dobles:</strong> {e(', '.join(dobles))}.</p>")
    cond = col.get("condiciones")
    if cond and cond.get("partidos"):
        comb = 1
        for x in col["signos"]:
            if x["n"] <= 14:
                comb *= max(1, len(x["signo"]))
        nombres = ", ".join(_partido(by[n]) for n in cond["partidos"] if n in by)
        def _r(v, txt):
            v = sorted(v or [])
            if not v:
                return ""
            return f"{v[0]} {txt}" if len(v) == 1 else f"entre {v[0]} y {v[-1]} {txt}"
        reglas = [x for x in (_r(cond.get("variantes"), "signos que no son el 1"), _r(cond.get("equis"), "empates"), _r(cond.get("doses"), "doses")) if x]
        txt = f"De las {comb} combinaciones de esos signos se queda con {col.get('apuestas')}. Solo filtra los {len(cond['partidos'])} partidos abiertos ({nombres}): en ellos pide " + ", ".join(reglas[:-1]) + (" y " if len(reglas) > 1 else "") + reglas[-1] + "."
        partes.append(f"<p><strong>El filtro:</strong> {e(txt)}</p>")
    if contra:
        partes.append(f"<p><strong>Dónde se aparta del público:</strong> {e('; '.join(contra))}.</p>")
    else:
        partes.append("<p><strong>Dónde se aparta del público:</strong> en ningún partido deja fuera el signo más jugado.</p>")
    if col.get("pleno15"):
        p15 = by.get(15)
        partes.append(f"<p><strong>Pleno al 15:</strong> {e(_partido(p15)) if p15 else ''} {e(col['pleno15'])}.</p>")
    if col.get("jugados"):
        txt = f"Con {col['jugados']} de 14 partidos jugados, la columna cubría {col['aciertos_cubiertos']} resultados"
        if col.get("mejor_boleto") is not None:
            txt += f" y su mejor boleto de los {len(col['columnas'])} sumó {col['mejor_boleto']} aciertos"
        partes.append(f"<p><strong>Balance:</strong> {e(txt)}.</p>")
    return "\n".join(partes)


def pronostico(snap: dict) -> dict:
    """Signo más probable de cada partido con lo guardado antes del primer saque.

    Sale de las cuotas. Si a un partido le faltan, usa el más jugado por el público y lo dice.
    Una jornada recuperada ya jugada no tuvo pronóstico publicado: solo se puntúa al público.
    """
    ps = snap["partidos"]
    publicado = _estado(snap) == "previa" or sum(bool(p.get("mercado")) for p in ps) >= 8
    filas = []
    for p in ps:
        origen = "cuotas" if publicado and p.get("mercado") else "publico" if p.get("lae") else None
        signo, pct = _fav(p["mercado" if origen == "cuotas" else "lae"]) if origen else (None, None)
        res = p.get("resultado") if p.get("resultado") in ("1", "X", "2") and p["n"] != 15 else None
        filas.append(dict(p=p, signo=signo, pct=pct, origen=origen, acierto=res == signo if res and signo else None))
    jugados = [f for f in filas if f["acierto"] is not None]
    return dict(publicado=publicado, filas=filas, jugados=len(jugados), aciertos=sum(f["acierto"] for f in jugados),
                fecha=max((f["p"].get("datos_de") or "" for f in filas if f["origen"] == "cuotas"), default=""))


AVISO = ('<p class="aviso">Mayores de 18 años. Juega con responsabilidad: '
         '<a href="https://www.juegoseguro.es">juegoseguro.es</a></p>')


def _bloque_pronostico(snap: dict) -> str:
    j, estado, pr = snap["jornada"], _estado(snap), pronostico(snap)
    filas = pr["filas"]
    con = [f for f in filas if f["signo"] and f["p"]["n"] != 15]
    if not con and estado != "previa":
        rows = "".join(f'<tr><td><a href="#partido-{p["n"]}">{p["n"]}. {e(_partido(p))}</a></td>'
                       f'<td>{e(p.get("marcador") or "–")}</td><td>{e(p.get("resultado") or "–")}</td></tr>'
                       for p in snap["partidos"])
        return (f'<h2>Resultados de la jornada {j}</h2><p>No hay reparto del público disponible para comparar.</p>'
                '<table class="prono"><thead><tr><th>Partido</th><th>Marcador</th><th>Signo</th></tr></thead>'
                f'<tbody>{rows}</tbody></table>' + CTA + AVISO)
    if not con:
        return (f'<h2>Pronóstico de la jornada {j}</h2><p>Todavía no hay cuotas ni porcentajes de estos '
                'partidos. El pronóstico aparecerá aquí en cuanto se publiquen.</p>' + CTA + AVISO)
    out = []
    marca = f"{pr['aciertos']} de {pr['jugados']}"
    if pr["publicado"]:
        out.append(f"<h2>Pronóstico de la jornada {j}</h2>")
        cuando = _hora_txt(pr["fecha"])
        if not cuando:
            out.append('<p class="sub">Sin fecha de cuotas disponible. Las filas marcadas como público muestran el signo más elegido.</p>')
        elif estado == "previa":
            out.append(f'<p class="sub">El signo más probable de cada partido según las cuotas del {e(cuando)} (hora de Madrid).</p>')
        else:
            out.append(f'<p class="sub">El signo más probable de cada partido según las cuotas guardadas el {e(cuando)}, antes del primer partido.</p>')
            if pr["jugados"]:
                out.append(f'<p class="marca"><strong>{"Acertó" if estado == "cerrada" else "De momento lleva"} {marca}.</strong></p>')
    else:
        out.append("<h2>¿Cuánto acertó el favorito del público?</h2>")
        previo = "Para comparar" if snap.get("columna") else (
            "De esta jornada no publicamos un pronóstico con cuotas antes de empezar. Como referencia")
        out.append(f'<p class="sub">{previo}, esto es lo que habría salido marcando siempre el signo más jugado.</p>')
        out.append(f'<p class="marca"><strong>Acertó {marca}.</strong></p>')
    cab = "Cuotas" if pr["publicado"] else "Público"
    hay_res = estado != "previa"
    out.append(f'<table class="prono"><thead><tr><th>Partido</th><th>Signo</th><th>{cab}</th>'
               + ("<th>Salió</th>" if hay_res else "") + "</tr></thead><tbody>")
    for f in filas:
        p, nota = f["p"], ""
        if p["n"] == 15:
            nota = "<small>Pleno al 15: se juega a goles</small>"
        if pr["publicado"] and f["origen"] == "publico":
            nota += "<small>Sin cuotas: el más jugado por el público</small>"
        elif not f["origen"] and p["n"] != 15:
            nota += "<small>Aún sin cuotas ni porcentajes</small>"
        signo = f'<b class="sg on s{f["signo"].lower()}">{f["signo"]}</b>' if f["signo"] else "–"
        celda = ""
        if hay_res:
            r = (p.get("marcador") if p["n"] == 15 else None) or p.get("resultado")
            cls = {True: ' class="si"', False: ' class="no"', None: ""}[f["acierto"]]
            icono = {True: " ✓", False: " ✗", None: ""}[f["acierto"]]
            celda = f"<td{cls}>{e(r) + icono if r else '<small>pendiente</small>'}</td>"
        out.append(f'<tr><td><a href="#partido-{p["n"]}">{p["n"]}. {e(_partido(p))}</a>{nota}</td><td>{signo}</td>'
                   f'<td>{_num(f["pct"]) + "&nbsp;%" if f["signo"] else "–"}</td>{celda}</tr>')
    out.append("</tbody></table>")
    if estado == "previa":
        de_cuotas = [f for f in con if f["origen"] == "cuotas"]
        if len(de_cuotas) >= 4:
            claros = sorted(de_cuotas, key=lambda f: -f["pct"])[:3]
            abierto = min(de_cuotas, key=lambda f: f["pct"])
            m = abierto["p"]["mercado"]
            out.append("<p><strong>Los más claros:</strong> "
                       + e(", ".join(f"{_quien(f['p'], f['signo'])} ({_num(f['pct'])} %)" for f in claros)) + ". "
                       + f"<strong>El más abierto:</strong> {e(_partido(abierto['p']))} ({' / '.join(_num(m[k]) for k in '1X2')}).</p>")
        out.append('<p>El signo favorito puede fallar. Consulta <a href="/estadisticas-quiniela/">cuántos empates '
                   'y victorias visitantes hubo en las últimas jornadas</a>.</p>')
    out.append('<p><strong>¿Quieres seguir tus aciertos?</strong> En QuiniAI puedes preparar tu propia columna, '
               'guardarla en «Mis quinielas» y ver cómo cambia con cada marcador. También puedes compartirla con amigos.</p>')
    out.append(CTA + AVISO)
    return "\n".join(out)


CTA = f"""<div class="cta-row" data-store-ctas>
  <a class="cta store-android" href="{PLAY}"><span>Descargar en Google Play<small>Gratis · Android</small></span></a>
  <a class="cta store-ios" href="{APPSTORE}"><span>Descargar en App Store<small>Gratis · iPhone</small></span></a>
</div>"""

PIE = f"""<footer>
  <div class="wrap">
    <div class="foot">
      <div>
        <a href="/">Inicio</a>
        <a href="/porcentajes-quiniela/">Porcentajes</a>
        <a href="/quiniela-reducida/">Reducidas</a>
        <a href="/quiniela-condicionada/">Condicionadas</a>
        <a href="/estadisticas-quiniela/">Estadísticas 1X2</a>
        <a href="/{SECCION}/">Pronósticos por jornada</a>
        <a href="{PLAY}">Google&nbsp;Play</a>
        <a href="{APPSTORE}">App&nbsp;Store</a>
        <a href="{PRIVACIDAD}">Privacidad</a>
        <a href="mailto:appquiniai@gmail.com">Contacto</a>
      </div>
      <div>© 2026 QuiniAI</div>
    </div>
    <p class="legal">
      QuiniAI es una herramienta de análisis y pronóstico deportivo. No tramita quinielas, no
      gestiona apuestas y no garantiza resultados ni premios. La Quiniela es un producto de la Sociedad
      Estatal Loterías y Apuestas del Estado; QuiniAI no está asociada ni patrocinada por ella.
      Juega con responsabilidad: <a href="https://www.juegoseguro.es">juegoseguro.es</a>. Prohibido a menores de 18 años.
    </p>
  </div>
</footer>
<script defer src="/assets/campana.js"></script>
<script>
(function(){{var ua=navigator.userAgent||"";var ios=/iPhone|iPad|iPod/i.test(ua)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1);var an=/Android/i.test(ua);if(!ios&&!an)return;var k=ios?"is-ios":"is-android";document.querySelectorAll("[data-store-ctas]").forEach(function(el){{el.classList.add(k);}});}})();
</script>"""


def _head(title, desc, url, ld, og_type="article") -> str:
    datos = json.dumps(ld, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<link rel="icon" href="/assets/icon.png" type="image/png">
<link rel="apple-touch-icon" href="/assets/icon.png">
<meta name="theme-color" content="#0d1440">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="QuiniAI">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/assets/icon.png">
<meta property="og:locale" content="es_ES">
<meta name="twitter:card" content="summary">
<link rel="stylesheet" href="/assets/jornada.css">
<script type="application/ld+json">
{datos}
</script>
</head>
<body>
<header class="top">
  <div class="wrap bar">
    <a class="brand" href="/"><img src="/assets/icon.png" alt="" width="34" height="34"><span>QuiniAI</span></a>
    <a class="toplink" href="/{SECCION}/">Pronósticos por jornada</a>
  </div>
</header>
"""


def _miga(items) -> dict:
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}


def _agenda(snap, todas):
    """Horarios y acceso a la siguiente jornada incluso desde resultados antiguos."""
    ps = sorted((p for p in snap["partidos"] if p.get("hora") and _fecha(p.get("fecha"))),
                key=lambda p: (_fecha(p["fecha"]), p["hora"].zfill(5)))
    lineas = []
    if _estado(snap) == "previa" and len(ps) == 15:
        primero, ultimo = ps[0], ps[-1]
        def encuentro(p):
            return (f'<a href="#partido-{p["n"]}">{e(_partido(p))}</a> '
                    f'el {_fecha_larga(_fecha(p["fecha"]))} a las {e(p["hora"])}')
        lineas.append(f'<strong>Horario peninsular.</strong> El primer partido es {encuentro(primero)}. '
                      f'El último previsto es {encuentro(ultimo)}.')
    proximas = [s for s in todas if _estado(s) == "previa" and _rango(s)[0]
                and (s["temporada"], s["jornada"]) != (snap["temporada"], snap["jornada"])
                and (_estado(snap) != "previa" or _rango(s)[0] > (_rango(snap)[0] or dt.date.min))]
    if proximas:
        sig = min(proximas, key=lambda s: _rango(s)[0])
        ruta = f'/{SECCION}/{slug(sig["jornada"], sig["temporada"])}/'
        lineas.append(f'<a href="{ruta}">Pronóstico de la jornada {sig["jornada"]}</a> · {e(_rango_txt(sig))}')
    return "".join(f'<p class="sub">{linea}</p>' for linea in lineas)


def pagina_jornada(snap: dict, todas: list[dict]) -> str:
    j, t = snap["jornada"], snap["temporada"]
    url = f"{SITE}/{SECCION}/{slug(j, t)}/"
    estado = _estado(snap)
    ps = snap["partidos"]
    rango = _rango_txt(snap)
    col = snap.get("columna")
    a, b = _rango(snap)
    corto = ""
    if a:
        corto = f"{a.day} de {MESES[a.month - 1]}" if a == b else (
            f"del {a.day} al {b.day} de {MESES[b.month - 1]}" if a.month == b.month
            else f"del {a.day} de {MESES[a.month - 1]} al {b.day} de {MESES[b.month - 1]}")
    if estado != "previa":
        titular = "resultados y aciertos" if estado == "cerrada" else "resultados y pronóstico"
        desc = f"Resultados de la quiniela de la jornada {j}, {corto}, "
        if col or pronostico(snap)["publicado"]:
            desc += ("y cuántos acertamos: signo a signo, con los fallos incluidos. +18." if estado == "cerrada"
                     else "y cuántos signos llevamos acertados, con los fallos incluidos. +18.")
        else:
            desc += "los porcentajes del público y cuántos signos acertó el favorito. +18."
    else:
        titular = "pronóstico y porcentajes"
        desc = f"Pronóstico 1X2 de los 15 partidos de la jornada {j}, {corto}, "
        desc += ("con los porcentajes del público y lo que dicen las cuotas. +18." if any(p.get("lae") for p in ps)
                 else "según las cuotas, y los porcentajes del público en cuanto salen. +18.")
    title = f"Quiniela jornada {j}: {titular} {t.replace('-', '/')} | QuiniAI"
    if estado == "previa" and not any(p.get("lae") for p in ps):
        desc = (f"Partidos y horarios de la jornada {j}, {corto}. Consulta las cuotas disponibles "
                "y los porcentajes del público cuando se publiquen. +18.")
    h1 = f"Quiniela jornada {j}: {titular}"
    pub = snap["publicada"]
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": h1, "description": desc, "inLanguage": "es-ES",
         "datePublished": pub, "dateModified": snap["actualizada"], "mainEntityOfPage": url,
         "image": f"{SITE}/assets/icon.png",
         "author": {"@type": "Organization", "name": "QuiniAI", "url": SITE + "/"},
         "publisher": {"@type": "Organization", "name": "QuiniAI", "logo": {"@type": "ImageObject", "url": f"{SITE}/assets/icon.png"}}},
        _miga([("QuiniAI", SITE + "/"), ("Pronósticos de la quiniela", f"{SITE}/{SECCION}/"), (f"Jornada {j}", url)]),
    ]}
    act_txt = _hora_txt(snap["actualizada"])
    out = [_head(title, desc, url, ld)]
    out.append(f"""<main>
<section class="hero"><div class="wrap">
  <nav class="miga" aria-label="Migas"><a href="/">Inicio</a> › <a href="/{SECCION}/">Pronósticos</a> › Jornada {j}</nav>
  <h1>{e(h1)}</h1>
  <p class="lede">Temporada {e(t.replace('-', '/'))} · {e(rango[0].upper() + rango[1:] if rango else '')}. {'Los resultados, los porcentajes del público y cuántos signos se acertaron' if estado == 'cerrada' else 'El signo más probable de cada partido, los porcentajes del público y las cuotas'}{', con la columna de la IA de QuiniAI' if col else ''}.</p>
  <p class="sello">Datos actualizados el {e(act_txt)} (hora de Madrid).</p>
</div></section>
""")
    nota = NOTAS / f"{slug(j, t)}.html"
    arriba = f'<section><div class="wrap">{_agenda(snap, todas)}{_bloque_pronostico(snap)}</div></section>'
    ia_primero = col and not pronostico(snap)["publicado"]
    if not ia_primero:
        out.append(arriba)
    vistazo = _resumen_auto(snap)
    if nota.exists():
        vistazo = '<h2>La previa original de la jornada</h2>\n<div class="nota">' + nota.read_text() + "</div>" + vistazo

    if col:
        out.append('<section class="alt"><div class="wrap"><h2>La columna de la IA</h2>')
        gen = _hora_txt(col.get("generada") or "")
        hilo = f' Es la que publicamos en <a href="{e(col["hilo"])}">el hilo de apertura de la jornada en X</a>.' if col.get("hilo") else ""
        out.append(f'<p class="sub">Generada por QuiniAI el {e(gen)} (hora de Madrid), antes del primer partido, con la quiniela avanzada de la app tal cual salió.{hilo}</p>')
        out.append('<div class="nota">' + _resumen_columna(snap) + "</div></div></section>")
        if ia_primero:
            out.append(arriba)
    elif estado == "previa":
        mercados = sum(bool(p.get("mercado")) for p in ps)
        out.append(f'<section class="alt"><div class="wrap"><h2>Cómo leer esta jornada</h2>'
                   f'<p>La fila de LAE muestra qué marca el público. En {mercados} de los 15 partidos '
                   'hay cuotas verificadas. La fila Mercado indica el peso de cada signo al descontar '
                   'el margen de las cuotas. Las cifras pueden cambiar antes del inicio.</p>'
                   '<p><a href="/porcentajes-quiniela/">Ver un ejemplo de cálculo</a> · '
                   '<a href="/quiniela-reducida/">Calcular una reducida</a> · '
                   '<a href="/quiniela-condicionada/">Probar una condicionada</a></p></div></section>')
    else:
        signos = [p.get("resultado") for p in ps[:14]]
        balance = " · ".join(f"{nombre} {signos.count(x)}" for x, nombre in
                            (("1", "Victorias locales"), ("X", "Empates"), ("2", "Victorias visitantes")))
        out.append(f'<section class="alt"><div class="wrap"><h2>Balance de los 14 signos</h2>'
                   f'<p>{balance}</p><p>El Pleno al 15 se indica por goles. M equivale a tres o más.</p>'
                   '<p><a href="/estadisticas-quiniela/">Comparar los signos con otras jornadas</a></p></div></section>')
    if vistazo:
        out.append(f'<section><div class="wrap">{vistazo}</div></section>')

    # partidos
    out.append('<section><div class="wrap"><h2>Los 15 partidos de la jornada</h2>')
    if estado == "previa":
        if any(p.get("lae") for p in ps):
            out.append('<p class="sub">Porcentaje de quinielas que marca cada signo según Loterías y Apuestas del Estado. Se mueve hasta el cierre del boleto.</p>')
        else:
            out.append('<p class="sub">Los porcentajes del público están pendientes de publicación. Las cifras de mercado proceden de las cuotas disponibles.</p>')
    else:
        out.append('<p class="sub">Reparto de quinielas de Loterías y Apuestas del Estado en nuestra última consulta guardada, que puede variar del definitivo, y los resultados confirmados hasta la última actualización.</p>')
    out.append('<ol class="partidos">')
    by_col = {s["n"]: s for s in (col or {}).get("signos", [])}
    for p in ps:
        f = _fecha(p.get("fecha"))
        cuando = f"{_fecha_larga(f)}, {p.get('hora')}" if f else ""
        res = ""
        if p.get("resultado"):
            res = f'<span class="res">{e(p.get("marcador") or "Solo signo")} <b>{e(p["resultado"])}</b></span>'
        elif p["n"] == 15 and p.get("marcador"):
            res = f'<span class="res">{e(p["marcador"])}</span>'
        out.append(f'<li class="partido" id="partido-{p["n"]}">')
        out.append(f'<div class="ph"><span class="num">{p["n"]}</span><h3>{e(_partido(p))}</h3>{res}</div>')
        out.append(f'<p class="cuando">{e(cuando[0].upper() + cuando[1:] if cuando else "")}{" · Pleno al 15" if p["n"] == 15 else ""}</p>')
        if p["n"] != 15:
            out.append(f'<div class="fila"><span class="et">Quinielas (LAE)</span>{_barra(p.get("lae"))}</div>')
        if p.get("cuotas"):
            c = p["cuotas"]
            out.append(f'<div class="fila"><span class="et">Cuotas</span><span class="pcs">' + "".join(
                f'<span class="pc"><b>{k}</b>{_cuota(c[k])}</span>' for k in ("1", "X", "2")) + "</span></div>")
        if p.get("mercado"):
            out.append(f'<div class="fila"><span class="et">Mercado 1X2</span>{_barra(p["mercado"])}</div>')
        elif estado == "previa":
            out.append('<p class="cuando">Cuotas de mercado pendientes</p>')
        datos = []
        tb = p.get("tabla") or {}
        if tb.get("local") or tb.get("visitante"):
            partes = []
            for k in ("local", "visitante"):
                if tb.get(k):
                    x = tb[k]
                    partes.append(f"{p[k]} {x['puesto']}.º en {x['liga']}" + (f" ({x['puntos']} pts)" if x.get("puntos") is not None else ""))
            datos.append("Clasificación: " + "; ".join(partes) + ".")
        for frase in _lectura_partido(p):
            datos.append(frase)
        if datos:
            out.append('<ul class="datos">' + "".join(f"<li>{e(x)}</li>" for x in datos) + "</ul>")
        s = by_col.get(p["n"])
        if s:
            out.append(f'<div class="ia"><span class="et">Columna de la IA</span>{_signo_html(s["signo"], p.get("resultado"))}</div>')
            if s.get("por_que"):
                out.append(f'<p class="porque"><span class="et2">Por qué, según la IA (con los datos de cuando la generó):</span> {e(s["por_que"])}</p>')
        elif p["n"] == 15 and col and col.get("pleno15"):
            out.append(f'<div class="ia"><span class="et">Pleno al 15 de la IA</span><b class="p15">{e(col["pleno15"])}</b></div>')
        out.append("</li>")
    out.append("</ol></div></section>")

    # otras jornadas
    candidatas = [s for s in todas if (s["jornada"], s["temporada"]) != (j, t)]
    cercanas = sorted((s for s in candidatas if s["temporada"] == t),
                      key=lambda s: abs(s["jornada"] - j))[:2]
    otras = (cercanas + [s for s in candidatas if s not in cercanas])[:6]
    if otras:
        out.append('<section class="alt"><div class="wrap"><h2>Otras jornadas</h2><ul class="lista">')
        for s in otras:
            out.append(f'<li><a href="/{SECCION}/{slug(s["jornada"], s["temporada"])}/">Quiniela jornada {s["jornada"]} ({s["temporada"]})</a> <span>{e(_rango_txt(s))}</span></li>')
        out.append("</ul></div></section>")
    out.append(f"""<section class="final"><div class="wrap">
  <h2>Prepara tu quiniela con la IA</h2>
  <p>En la app tienes los porcentajes, las cuotas y el análisis de cada partido, y la IA te arma la reducida, la condicionada o el Elige&nbsp;8 a tu presupuesto.</p>
  {CTA}
  <p class="fuentes">Calendario, resultados y reparto de Loterías y Apuestas del Estado. Las cuotas disponibles se recogen en el servidor de QuiniAI. Descarga gratuita con créditos para los análisis de IA.</p>
</div></section>
</main>
{PIE}
</body>
</html>
""")
    return "\n".join(out)


def _resumen_auto(snap) -> str:
    ps = [p for p in snap["partidos"] if p.get("lae")]
    if not ps:
        return ""
    abiertos = sorted(ps, key=lambda p: _fav(p["lae"])[1])[:3]
    claros = sorted(ps, key=lambda p: -_fav(p["lae"])[1])[:3]
    local = [p for p in ps if _fav(p["lae"])[0] == "1"]
    li = []
    li.append("<li><strong>Los más repartidos:</strong> " + e(", ".join(f"{_partido(p)} ({'/'.join(_num(p['lae'][k]) for k in '1X2')})" for p in abiertos)) + ".</li>")
    li.append("<li><strong>Los que el público ve más claros:</strong> " + e(", ".join(f"{_partido(p)} ({_num(_fav(p['lae'])[1])} % al {_fav(p['lae'])[0]})" for p in claros)) + ".</li>")
    li.append(f"<li><strong>El de casa, favorito del público en {len(local)} de {len(ps)} partidos</strong>" + (": " + e(", ".join(_partido(p) for p in local)) if 0 < len(local) <= 5 else "") + ".</li>")
    return '<h3>Los datos, de un vistazo</h3><ul class="vistazo">' + "".join(li) + "</ul><p class=\"sub\">Entre paréntesis, el porcentaje de quinielas que marca 1, X y 2.</p>"


def _iso(p) -> str | None:
    f = _fecha(p.get("fecha"))
    if not f:
        return None
    h = p.get("hora") or "00:00"
    return dt.datetime.fromisoformat(f"{f.isoformat()}T{h}:00").replace(tzinfo=MADRID).isoformat()


def _hora_txt(iso: str) -> str:
    try:
        d = dt.datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return iso
    return f"{d.day} de {MESES[d.month - 1]} de {d.year} a las {d.strftime('%H:%M')}"


def pagina_indice(todas: list[dict]) -> str:
    url = f"{SITE}/{SECCION}/"
    title = "Pronósticos de la quiniela por jornada | QuiniAI"
    desc = "El pronóstico de cada jornada y, después, cuántos signos se acertaron. Todo queda apuntado, también lo que falló. +18."
    items = [{"@type": "ListItem", "position": i + 1, "url": f"{SITE}/{SECCION}/{slug(s['jornada'], s['temporada'])}/",
              "name": f"Quiniela jornada {s['jornada']} ({s['temporada']})"} for i, s in enumerate(todas)]
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": "Pronósticos de la quiniela por jornada", "description": desc, "url": url,
         "inLanguage": "es-ES", "mainEntity": {"@type": "ItemList", "itemListElement": items}},
        _miga([("QuiniAI", SITE + "/"), ("Pronósticos de la quiniela", url)]),
    ]}
    out = [_head(title, desc, url, ld, og_type="website")]
    out.append(f"""<main>
<section class="hero"><div class="wrap">
  <nav class="miga" aria-label="Migas"><a href="/">Inicio</a> › Pronósticos</nav>
  <h1>Pronósticos de la quiniela, jornada a jornada</h1>
  <p class="lede">El pronóstico de cada jornada y, después, cuántos signos se acertaron. Todo queda apuntado, también lo que falló.</p>
</div></section>
<section><div class="wrap"><ul class="jornadas">""")
    for s in todas:
        est = {"previa": "Próxima", "en_juego": "En juego", "cerrada": "Jugada"}[_estado(s)]
        col = s.get("columna")
        extra = ""
        if col and col.get("jugados"):
            extra = f" · La IA cubrió {col['aciertos_cubiertos']} de {col['jugados']}"
        elif col:
            extra = " · Con columna de la IA"
        pr = pronostico(s)
        if pr["jugados"]:
            quien = "El pronóstico" if pr["publicado"] else "El favorito del público"
            extra += f" · {quien} {'acertó' if _estado(s) == 'cerrada' else 'lleva'} {pr['aciertos']} de {pr['jugados']}"
        out.append(f'<li><a href="/{SECCION}/{slug(s["jornada"], s["temporada"])}/"><span class="tag t-{_estado(s)}">{est}</span>'
                   f'<strong>Quiniela jornada {s["jornada"]}</strong><span>{e(_rango_txt(s))} · Temporada {e(s["temporada"].replace("-", "/"))}{e(extra)}</span></a></li>')
    out.append(f"""</ul><p><a href="/estadisticas-quiniela/">Estadísticas por jornada y distribución de signos 1, X y 2</a></p></div></section>
<section class="final"><div class="wrap">
  <h2>Tu quiniela, con la IA</h2>
  <p>Descarga QuiniAI y prepara cada jornada con datos.</p>
  {CTA}
</div></section>
</main>
{PIE}
</body>
</html>
""")
    return "\n".join(out)


def cmd_html(args) -> None:
    snaps = [json.loads(p.read_text()) for p in DATA.glob("jornada-*.json")]
    snaps.sort(key=lambda s: (s["temporada"], s["jornada"]), reverse=True)
    activas = sorted((s for s in snaps if _estado(s) != "cerrada"), key=lambda s: _rango(s)[0])
    snaps = activas + [s for s in snaps if _estado(s) == "cerrada"]
    base = ROOT / SECCION
    base.mkdir(exist_ok=True)
    for s in snaps:
        d = base / slug(s["jornada"], s["temporada"])
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(pagina_jornada(s, snaps))
    (base / "index.html").write_text(pagina_indice(snaps))
    _bloque_landing(snaps)
    # Las cuotas cambian a menudo sin que cambien las guías o la portada.
    # Omitimos lastmod cuando no conocemos la fecha de edición.
    urls = [(f"{SITE}/", None), (f"{SITE}/{SECCION}/", None)]
    urls.extend((f"{SITE}/{ruta}/", None) for ruta in GUIAS)
    for s in snaps:
        urls.append((f"{SITE}/{SECCION}/{slug(s['jornada'], s['temporada'])}/", s["actualizada"][:10]))
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    urls.append((PRIVACIDAD, None))
    for loc, lm in urls:
        fecha = f"<lastmod>{lm}</lastmod>" if lm else ""
        xml.append(f"  <url><loc>{e(loc)}</loc>{fecha}</url>")
    xml.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(xml) + "\n")
    (ROOT / "sitemap.txt").write_text("".join(loc + "\n" for loc, _ in urls), encoding="utf-8")
    print(f"ok {len(snaps)} jornadas")


def _bloque_landing(snaps) -> None:
    """Reescribe en la landing solo lo que hay entre las marcas JORNADAS."""
    idx = ROOT / "index.html"
    txt = idx.read_text()
    ini, fin = "<!-- JORNADAS:INICIO -->", "<!-- JORNADAS:FIN -->"
    if ini not in txt or fin not in txt:
        return
    li = "".join(
        f'\n      <li><a href="/{SECCION}/{slug(s["jornada"], s["temporada"])}/">Quiniela jornada {s["jornada"]}: '
        f'{"pronóstico y porcentajes" if _estado(s) == "previa" else "resultados y aciertos"}</a> <span>{e(_rango_txt(s))}</span></li>'
        for s in snaps[:max(3, sum(_estado(s) != "cerrada" for s in snaps))])
    nuevo = f'{ini}<ul class="jlist">{li}\n    </ul>\n    {fin}'
    a, b = txt.index(ini), txt.index(fin) + len(fin)
    idx.write_text(txt[:a] + nuevo + txt[b:])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("datos")
    a.add_argument("jornada", type=int)
    a.add_argument("--temporada", type=int, default=2026)
    a.add_argument("--quiniela", type=int, help="id de una avanzada ya guardada (solo lectura)")
    c = sub.add_parser("columna", help="columna desde copia local de una avanzada borrada")
    c.add_argument("jornada", type=int)
    c.add_argument("--json", required=True, help="volcado de /admin/quiniela/{id}")
    c.add_argument("--texto", required=True, help="PDF o texto (pdftotext -layout) del informe")
    c.add_argument("--hilo", help="URL del hilo de X donde se publicó")
    sub.add_parser("html")
    args = ap.parse_args()
    {"datos": cmd_datos, "html": cmd_html, "columna": cmd_columna}[args.cmd](args)


if __name__ == "__main__":
    main()
