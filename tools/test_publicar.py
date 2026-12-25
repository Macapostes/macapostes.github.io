import datetime as dt
import unittest
import json
import re
import tempfile
from pathlib import Path
from unittest.mock import patch
import publicar
from copy import deepcopy
import guias
from publicar import combinar, j, mismo_cruce, mismo_equipo, previa, resultado


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.ahora = dt.datetime(2026, 12, 14, tzinfo=j.MADRID)
        self.ps = [dict(id=i, local=f"Local {i}", visitante=f"Visita {i}", fecha="15/12/2026",
                        hora="21:00", pct_1=45, pct_x=25, pct_2=30) for i in range(1, 16)]
        self.home = dict(jornada=30, temporada=2026, partidos=deepcopy(self.ps))
        self.home["partidos"][0].update(cuota_1=2, cuota_x=4, cuota_2=4, market_pct_source="cuotas")

    def snapshot(self, previo=None):
        return combinar(30, self.ps, self.home, previo or {}, self.ahora)

    def test_sin_ruido_y_con_previa_inmutable(self):
        inicial = self.snapshot()
        self.ahora += dt.timedelta(minutes=30)
        self.assertEqual(inicial, self.snapshot(inicial))
        self.ps[0].update(resultado="1", marcador="2-1", pct_1=55, pct_2=20)
        self.home["partidos"][0]["cuota_1"] = 1.8
        final = self.snapshot(inicial)
        self.assertEqual(final["partidos"][0]["mercado"]["1"], 50)
        self.assertEqual(final["partidos"][0]["lae"]["1"], 45)
        self.assertEqual(j._estado(final), "en_juego")
        self.ps[0].pop("resultado")
        self.assertEqual(self.snapshot(final)["partidos"][0]["resultado"], "1")

    def test_fecha_erronea_pasajera_no_congela_la_jornada(self):
        """J32: el 19/12/2026 llegó un rato con la fecha de la J31 y se quedó «empezada» sin jugarse."""
        ps, home = deepcopy(self.ps), deepcopy(self.home)
        for lista in (ps, home["partidos"]):
            for p in lista:
                p["fecha"] = "13/12/2026"
        congelada = combinar(30, ps, home, {}, self.ahora)
        self.assertTrue(congelada["iniciada"])
        for p in (self.ps[0], self.home["partidos"][0]):
            p.update(pct_1=60, pct_x=20, pct_2=20)
        arreglada = self.snapshot(congelada)
        self.assertFalse(arreglada["iniciada"])
        self.assertEqual(j._estado(arreglada), "previa")
        self.assertEqual(arreglada["partidos"][0]["lae"]["1"], 60)
        self.assertEqual(arreglada["partidos"][0]["fecha"], "15/12/2026")

    def test_empezada_con_resultados_sigue_empezada(self):
        inicial = self.snapshot()
        self.ahora += dt.timedelta(days=1, hours=23)
        self.ps[0].update(resultado="1", marcador="1-0")
        jugada = self.snapshot(inicial)
        self.assertTrue(jugada["iniciada"])
        self.ahora = dt.datetime(2026, 12, 14, tzinfo=j.MADRID)
        self.assertTrue(self.snapshot(jugada)["iniciada"])

    def test_historico_sin_cuotas_posteriores(self):
        self.ahora += dt.timedelta(days=2)
        self.assertNotIn("mercado", self.snapshot()["partidos"][0])
        self.assertEqual(j._estado(self.snapshot()), "en_juego")

    def test_no_inventar_mercados(self):
        p = self.home["partidos"][0]
        self.assertFalse(previa(dict(p, cuotas_estimadas=True)))
        self.assertFalse(previa(dict(p, market_pct_source="lae_official")))
        self.assertFalse(previa(dict(p, cuota_x=None)))

    def test_rechazar_mezcla(self):
        self.home["partidos"][0]["visitante"] = "Otro"
        with self.assertRaises(ValueError):
            self.snapshot()
        self.ps.pop()
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_pleno(self):
        self.assertEqual(resultado(dict(id=15, resultado="1", marcador="5-0")), ("M-0", "5-0"))
        self.assertEqual(resultado(dict(id=15, marcador="5-0")), (None, None))

    def test_horario_de_verano(self):
        self.assertTrue(j._iso(dict(fecha="15/05/2027", hora="19:00")).endswith("+02:00"))

    def test_la_jornada_empieza_con_otros_nombres_y_otra_fecha(self):
        """J30: al empezar llegó «R. ZARAGOZA (M)» y «2026-12-15 21:00:00» y la web se quedó parada."""
        for ps in (self.ps, self.home["partidos"]):
            ps[0].update(local="R.ZARAGOZA", visitante="NAPOLI")
            ps[1].update(local="AVILA", visitante="R.MADRID")
        inicial = self.snapshot()
        for ps in (self.ps, self.home["partidos"]):
            for p in ps:
                p.update(local=p["local"] + " (M)", visitante=p["visitante"] + " (M)", fecha="2026-12-15 21:00:00")
            ps[0].update(local="R. ZARAGOZA (M)", visitante="NÁPOLES (M)")
            ps[1].update(local="R. ÁVILA (M)", visitante="REAL MADRID (M)")
        self.ps[0].update(resultado="1", marcador="2 - 1")
        self.ahora += dt.timedelta(days=2)
        final = self.snapshot(inicial)
        for antes, luego in zip(inicial["partidos"], final["partidos"]):
            for k in ("local", "visitante", "fecha", "hora", "lae", "mercado", "cuotas"):
                self.assertEqual(antes.get(k), luego.get(k))
        self.assertEqual((final["partidos"][0]["resultado"], final["partidos"][0]["marcador"]), ("1", "2-1"))

    def test_sin_previa_tambien_lee_la_fecha_nueva(self):
        for ps in (self.ps, self.home["partidos"]):
            for p in ps:
                p.update(local=p["local"] + " (M)", fecha="2026-12-15 21:00:00")
        fila = self.snapshot()["partidos"][0]
        self.assertEqual((fila["local"], fila["fecha"]), ("Local 1", "15/12/2026"))

    def test_equipos(self):
        for a, b in (("R.MADRID", "REAL MADRID (M)"), ("ATH.CLUB", "ATHLETIC CLUB (M)"), ("AT.MADRID", "AT. MADRID (M)"),
                     ("R.MAJADAHONDA", "CF RAYO MAJADAHONDA (M)"), ("CARTAGENA", "FC CARTAGENA (M)"),
                     ("MAN.UNITED", "MANCHESTER UNITED (M)"), ("B.DORTMUND", "BORUSSIA DORTMUND (M)")):
            self.assertTrue(mismo_equipo(a, b), (a, b))
        for a, b in (("R.MADRID", "AT. MADRID (M)"), ("MAN.CITY", "MANCHESTER UNITED (M)"), ("ALAVÉS (F)", "ALAVÉS (M)"),
                     ("SEVILLA", "BETIS")):
            self.assertFalse(mismo_equipo(a, b), (a, b))
        ida = dict(local="GETAFE", visitante="SEVILLA", fecha="15/12/2026", hora="21:00")
        self.assertFalse(mismo_cruce(ida, dict(ida, visitante="BETIS", fecha="16/12/2026")))

    def test_nombres(self):
        for a, b in (("R.SOCIEDAD (F)", "Real Sociedad (fem.)"), ("AT. MADRID (M)", "Atlético de Madrid"),
                     ("CÁDIZ (M)", "Cádiz"), ("R. ZARAGOZA (M)", "Real Zaragoza")):
            self.assertEqual(j.nombre(a), b)

    def test_cruce_distinto_con_la_jornada_empezada(self):
        inicial = self.snapshot()
        for ps in (self.ps, self.home["partidos"]):
            ps[0].update(local="Otro", visitante="Distinto")
        self.assertEqual(self.snapshot(inicial)["partidos"][0]["local"], "Otro")
        self.ahora += dt.timedelta(days=2)
        with self.assertRaises(ValueError):
            self.snapshot(inicial)

    def test_pronostico(self):
        for p in self.home["partidos"][:13]:
            p.update(cuota_1=2, cuota_x=4, cuota_2=4, market_pct_source="cuotas")
        inicial = self.snapshot()
        pr = j.pronostico(inicial)
        self.assertEqual([f["origen"] for f in pr["filas"][:14]], ["cuotas"] * 13 + ["publico"])
        self.assertIn("Sin cuotas: el más jugado por el público", j._bloque_pronostico(inicial))
        for i, r in enumerate("1X2"):
            self.ps[i].update(resultado=r, marcador="1-1")
        self.ps[14].update(resultado="1", marcador="1-0")
        pr = j.pronostico(self.snapshot(inicial))
        self.assertEqual((pr["aciertos"], pr["jugados"]), (1, 3))

    def test_jornada_recuperada_no_presume_de_pronostico(self):
        self.ahora += dt.timedelta(days=2)
        for p in self.ps:
            p.update(resultado="1", marcador="1-0")
        snap = self.snapshot()
        self.assertFalse(j.pronostico(snap)["publicado"])
        self.assertIn("no publicamos un pronóstico", j._bloque_pronostico(snap))
        self.assertNotIn("cuántos acertamos", j.pagina_jornada(snap, [snap]))

    def test_sin_datos_lo_dice(self):
        for ps in (self.ps, self.home["partidos"]):
            for p in ps:
                for k in ("pct_1", "pct_x", "pct_2", "cuota_1"):
                    p.pop(k, None)
        html = j._bloque_pronostico(self.snapshot())
        self.assertIn("Todavía no hay cuotas ni porcentajes", html)
        self.assertNotIn("<table", html)

    def test_porcentajes_de_la_jornada_en_curso(self):
        con = self.snapshot()
        sin = deepcopy(con)
        sin["jornada"] = 31
        for p in sin["partidos"]:
            p.pop("lae", None)
            p["fecha"] = "19/12/2026"
        self.assertEqual(guias.elegir([sin, con])[0]["jornada"], 30)
        con["iniciada"] = True
        elegida, pendiente = guias.elegir([sin, con])
        self.assertEqual((elegida["jornada"], pendiente["jornada"]), (30, 31))
        self.assertIn("Loterías todavía no ha publicado el reparto", guias.porcentajes([sin, con]))

    def test_historico_solo_cerradas_y_sin_pleno(self):
        anterior = self.snapshot()
        for i, p in enumerate(self.ps):
            p.update(resultado="1X2"[i % 3], marcador="1-0")
        final = self.snapshot(anterior)
        texto = guias.estadisticas([anterior, final])
        self.assertIn("14 partidos de 1 jornada completa", texto)
        self.assertIn("<td>5</td><td>5</td><td>4</td><td>9</td>", texto)
        self.assertNotIn("<table", guias.estadisticas([anterior]))

    def test_horario_sigue_fechas_no_orden_boleto(self):
        s = self.snapshot()
        s["partidos"][5]["hora"] = "9:30"
        s["partidos"][7]["hora"] = "23:00"
        sig = deepcopy(s)
        sig["jornada"] = 31
        for p in sig["partidos"]:
            p["fecha"] = "19/12/2026"
        texto = j._agenda(s, [sig, s])
        self.assertIn('href="#partido-6"', texto)
        self.assertIn('href="#partido-8"', texto)
        self.assertIn("Pronóstico de la jornada 31", texto)
        self.assertNotIn("Pronóstico de la jornada 30", j._agenda(sig, [s, sig]))

    def test_sitio_completo(self):
        with tempfile.TemporaryDirectory() as carpeta, patch.object(j, "ROOT", Path(carpeta)):
            (j.ROOT / "index.html").write_text((Path(__file__).resolve().parents[1] / "index.html").read_text())
            j.cmd_html(None)
            guias.generar()
            publicar.comprobar()
            titulos = set()
            for path in j.ROOT.rglob("index.html"):
                html = path.read_text()
                titulo = re.search(r"<title>(.*?)</title>", html).group(1)
                self.assertNotIn(titulo, titulos)
                titulos.add(titulo)
                bloques = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
                self.assertTrue(bloques)
                for bloque in bloques:
                    self.assertIn("@context", json.loads(bloque))
                for ancla in re.findall(r'href="#(partido-\d+)"', html):
                    self.assertIn(f'id="{ancla}"', html)
                for ruta in re.findall(r'href="(/[^"#?]*/)"', html):
                    self.assertTrue((j.ROOT / ruta[1:] / "index.html").is_file(), ruta)
