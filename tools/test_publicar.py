import datetime as dt
import unittest
from copy import deepcopy
from publicar import combinar, j, previa, resultado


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
