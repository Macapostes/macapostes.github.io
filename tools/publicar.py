"""Sincroniza solo información pública. No necesita cuenta de cliente ni clave de administración."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
import unicodedata
import urllib.request
from xml.etree import ElementTree

import guias
import jornadas as j


INTENTOS = 15  # GitHub Pages puede tardar varios minutos en servir lo último


def carga(ruta):
    return j._get(j.BACKEND + ruta)


def clave(p):
    return tuple(str(p.get(k) or "").strip().casefold() for k in ("local", "visitante"))


GENERICAS = {"cf", "fc", "sc", "cd", "ud", "sd", "ad", "rc", "rcd", "club", "real", "de", "del"}
ATLETICO = {"at", "atl", "atco", "atletico"}


def _palabras(equipo):
    s = unicodedata.normalize("NFKD", str(equipo or "")).encode("ascii", "ignore").decode().lower()
    femenino = bool(re.search(r"\(f\)|\bw\.?$", s))
    todas = re.findall(r"[a-z0-9]+", re.sub(r"\([mf]\)", " ", s))
    propias = [x for x in todas if len(x) > 2 and x not in GENERICAS | ATLETICO]
    return propias, femenino, bool(ATLETICO & set(todas))


def mismo_equipo(a, b):
    """«R.MADRID» y «REAL MADRID (M)» son el mismo. «AT.MADRID», no."""
    (pa, *marcas_a), (pb, *marcas_b) = _palabras(a), _palabras(b)
    if not pa or not pb or marcas_a != marcas_b:
        return str(a).strip().casefold() == str(b).strip().casefold()
    corto, largo = sorted((pa, pb), key=len)
    return all(any(x.startswith(y) or y.startswith(x) for y in largo) for x in corto)


def mismo_cruce(a, b):
    """Al empezar la jornada, el boleto llega con otros nombres y otro formato de fecha.

    Basta un equipo si coinciden día y hora, porque nadie juega dos partidos a la vez
    (cubre traducciones como «NAPOLI» y «NÁPOLES (M)»). Si cambia el horario, los dos.
    """
    iguales = [mismo_equipo(a[k], b[k]) for k in ("local", "visitante")]
    return all(iguales) or (any(iguales) and j._iso(a) == j._iso(b))


def verificar(filas):
    if len(filas) != 15 or sorted(p.get("id", 0) for p in filas) != list(range(1, 16)):
        raise ValueError("Se necesitan 15 posiciones distintas")
    cruces = set()
    for p in filas:
        equipos = clave(p)
        if (equipos[0] == equipos[1] or equipos in cruces or any(
                not x or len(x) > 90 or re.search(r"[<>]|pendiente|por definir|por determinar|^tbd$|^\?+$", x)
                for x in equipos)):
            raise ValueError("Equipos sin confirmar")
        cruces.add(equipos)
        if not j._fecha(p.get("fecha")) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", p.get("hora") or ""):
            raise ValueError("Calendario no verificado")


def previa(p):
    out = {}
    if p.get("cuotas_estimadas") or p.get("cuotas_estimadas_fuente") or "estimad" in str(p.get("odds_source")).lower():
        return out
    if p.get("market_pct_source") != "cuotas":
        return out
    try:
        cuotas = {k: float(p["cuota_" + k.lower()]) for k in "1X2"}
    except (TypeError, KeyError, ValueError):
        return out
    if not all(1.01 <= v <= 100 for v in cuotas.values()):
        return out
    suma = sum(1 / v for v in cuotas.values())
    if not 0.85 <= suma <= 1.4:
        return out
    out["cuotas"] = dict(cuotas, casa="Mercado")
    out["mercado"] = {k: round(100 / (v * suma), 1) for k, v in cuotas.items()}
    return out


def resultado(p):
    res = str(p.get("resultado") or "").upper()
    goles = re.fullmatch(r"\s*(\d+)\s*[-:]\s*(\d+)\s*", str(p.get("marcador") or ""))
    if not res:
        return None, None
    if p["id"] == 15:
        if goles:
            res = "-".join("M" if int(x) >= 3 else x for x in goles.groups())
        elif not re.fullmatch(r"[012M]-[012M]", res):
            return None, None
    elif res not in ("1", "X", "2"):
        raise ValueError("Signo desconocido")
    return res, "-".join(goles.groups()) if goles else None


def combinar(n, partidos, home, anterior, momento):
    verificar(partidos)
    verificar(home["partidos"])
    if int(home["jornada"]) != n:
        raise ValueError("Jornada distinta")
    por_id = {p["id"]: p for p in home["partidos"]}
    originales = {p["n"]: p for p in anterior.get("partidos", [])}
    sello = momento.isoformat(timespec="seconds")
    temporada = j.temporada_label(int(home["temporada"]))
    fechas = [dt.datetime.fromisoformat(j._iso(p)) for p in partidos]
    if min(fechas).year not in (int(home["temporada"]), int(home["temporada"]) + 1):
        raise ValueError("Temporada distinta")
    # La marca de «empezada» solo se arrastra si ya hay algún resultado guardado. El 19/12/2026
    # el servidor dio un rato la fecha de la J31 a los partidos de la J32: la J32 quedó «empezada»
    # para siempre, con el pronóstico congelado y sin los porcentajes de Loterías.
    iniciada = (min(fechas) <= momento or any(p.get("resultado") or p.get("en_juego") for p in partidos)
                or (anterior.get("iniciada", False)
                    and any(a.get("resultado") for a in anterior.get("partidos", []))))
    filas = []
    for p in sorted(partidos, key=lambda x: x["id"]):
        i = p["id"]
        hp = por_id[i]
        if not all(mismo_equipo(hp[k], p[k]) for k in ("local", "visitante")) or j._iso(hp) != j._iso(p):
            raise ValueError(f"Cruce o fecha en transición en posición {i}")
        ant = originales.get(i) or {}
        if ant and not mismo_cruce(dict(ant, local=ant["local_lae"], visitante=ant["visitante_lae"]), p):
            if iniciada or anterior.get("columna") or ant.get("resultado"):
                raise ValueError("Cambio de cruce con histórico protegido")
            ant = {}
        res, marcador = resultado(p)
        if ant.get("resultado") and not res:
            res, marcador = ant["resultado"], ant.get("marcador")
        local, visitante = (ant.get(k + "_lae") or p[k] for k in ("local", "visitante"))
        fila = dict(n=i, local=j.nombre(local), visitante=j.nombre(visitante),
                    local_lae=local, visitante_lae=visitante, fecha=j._fecha(p["fecha"]).strftime("%d/%m/%Y"),
                    hora=p["hora"], resultado=res, marcador=marcador)
        if iniciada and ant:
            for k in ("lae", "quinielistas", "cuotas", "mercado", "tabla", "datos_de"):
                if k in ant:
                    fila[k] = ant[k]
        else:
            if i != 15:
                for origen in (p, hp):
                    lae = j._pct(*(origen.get("pct_" + k) for k in "1x2"))
                    if lae and all(0 <= v <= 100 for v in lae.values()):
                        fila["lae"] = lae
                        break
            if not iniciada:
                fila.update(previa(hp))
            fila["datos_de"] = ant.get("datos_de", sello)
            if ant and any(fila.get(k) != ant.get(k) for k in ("lae", "cuotas", "mercado")):
                fila["datos_de"] = sello
        filas.append(fila)
    snap = dict(jornada=n, temporada=temporada, publicada=anterior.get("publicada", sello[:10]),
                actualizada=anterior.get("actualizada", sello), iniciada=iniciada,
                fuente="Calendario y resultados de la jornada, reparto LAE y mercado cuando esté disponible.",
                partidos=filas, columna=anterior.get("columna"))
    if snap["columna"]:
        j._puntuar(snap)
    if snap != anterior:
        snap["actualizada"] = sello
    return snap


def sincronizar(n, momento):
    partidos = carga(f"/partidos?jornada={n}")["partidos"]
    home = carga(f"/home/jornada/{n}")
    temporada = j.temporada_label(int(home["temporada"]))
    ruta = j.DATA / (j.slug(n, temporada) + ".json")
    previo = json.loads(ruta.read_text()) if ruta.exists() else {}
    snap = combinar(n, partidos, home, previo, momento)
    if previo != snap:
        ruta.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n")
    print(f"J{n} · {j._estado(snap)} · 15 partidos")


def comprobar(remoto=False):
    raiz = j.ROOT
    def leer(path):
        if remoto:
            url = j.SITE + "/" + path.removesuffix("index.html")
            with urllib.request.urlopen(url, timeout=16) as resp:
                return resp.read().decode()
        return (raiz / path).read_text()
    indice = leer(j.SECCION + "/index.html")
    portada = leer("index.html")
    mapa = leer("sitemap.xml")
    urls = [n.text for n in ElementTree.fromstring(mapa).findall(".//{*}loc")]
    if not urls or len(set(urls)) != len(urls) or urls != leer("sitemap.txt").splitlines():
        raise ValueError("Los mapas XML y de texto no coinciden o hay URL repetidas")
    for guia in j.GUIAS:
        ruta = f"/{guia}/"
        if ruta not in portada or ruta not in mapa or ruta not in indice:
            raise ValueError("Guía sin enlazar " + ruta)
        html = leer(guia + "/index.html")
        if (f'rel="canonical" href="{j.SITE}{ruta}"' not in html or "noindex" in html
                or html.count("<h1>") != 1):
            raise ValueError("Guía incompleta " + ruta)
    for archivo in j.DATA.glob("jornada-*.json"):
        snap = json.loads(archivo.read_text())
        ruta = f"/{j.SECCION}/{archivo.stem}/"
        if ruta not in indice or ruta not in mapa:
            raise ValueError("Falta en índice o mapa " + ruta)
        if remoto and j._estado(snap) == "cerrada" and snap["actualizada"][:10] != dt.datetime.now(j.MADRID).date().isoformat():
            continue
        if j._estado(snap) == "previa" and ruta not in portada:
            raise ValueError("Falta en portada " + ruta)
        html = leer(ruta[1:] + "index.html")
        if (html.count('class="partido"') != 15 or ('class="prono"' not in html and "Todavía no hay cuotas ni porcentajes" not in html)
                or 'rel="canonical" href="' + j.SITE + ruta + '"' not in html
                or snap["actualizada"] not in html or "noindex" in html):
            raise ValueError("Página incompleta o antigua " + ruta)


def main():
    if "--verificar-web" in sys.argv:
        for intento in range(INTENTOS):
            try:
                comprobar(True)
                return
            except Exception:
                if intento == INTENTOS - 1:
                    raise
                time.sleep(20)
    ahora = dt.datetime.now(j.MADRID)
    if sys.argv[1:]:
        numeros = {int(x) for x in sys.argv[1:]}
    else:
        actual = carga("/jornada/actual")
        estado = carga("/estado-jornadas")
        numeros = {int(actual["jornada"])}
        numeros.update(int(p["jornada"]) for p in estado["jornadas"])
        for path in j.DATA.glob("jornada-*.json"):
            s = json.loads(path.read_text())
            fin = j._rango(s)[1]
            if fin and -24 <= (ahora.date() - fin).days <= (2 if j._estado(s) == "cerrada" else 30):
                numeros.add(s["jornada"])
    errores = []
    for n in sorted(numeros):
        try:
            if not 1 <= n <= 99:
                raise ValueError("Número de jornada fuera de rango")
            sincronizar(n, ahora)
        except Exception as exc:
            errores.append(n)
            print(f"::error::J{n} conserva su versión anterior. {type(exc).__name__} {exc}")
    j.cmd_html(None)
    guias.generar()
    comprobar()
    if errores:
        sys.exit(2)


if __name__ == "__main__":
    main()
