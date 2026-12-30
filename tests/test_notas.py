import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cuaderno import notas  # noqa: E402

EVS = [(1, 40), (2, 60)]


class TestPorcentajes(unittest.TestCase):
    """Unidades calificadas sobre 100, cada una con su porcentaje de la nota final."""

    def analizar(self, notas_, pesos=(25, 25, 25, 25), puntos=(100, 100, 100, 100)):
        evs = list(enumerate(puntos, 1))
        return notas.analizar_con_pesos(evs, [(10, True)], {(ev, 10): n for ev, n in notas_.items()}, 60,
                                        {u: (p, [u]) for u, p in enumerate(pesos, 1)})

    def test_una_unidad_reprobada_reprueba_aunque_el_promedio_alcance(self):
        r = self.analizar({1: 50, 2: 100, 3: 100, 4: 100})
        self.assertTrue(r["completo"])
        self.assertEqual((r["filas"][10]["obtenido"], r["filas"][10]["aprueba"], r["filas"][10]["bajas"]), (88, False, [1]))

    def test_los_porcentajes_distintos_pesan(self):
        r = self.analizar({1: 72, 2: 61, 3: 76, 4: 100}, (20, 30, 35, 15))
        self.assertEqual((r["filas"][10]["obtenido"], r["filas"][10]["aprueba"]), (74, True))  # 14.4 + 18.3 + 26.6 + 15

    def test_la_mitad_sube(self):
        self.assertEqual([notas.redondear(x) for x in (87.5, 86.5, 59.5, 59.49, 0.5, 59.499999999)], [88, 87, 60, 59, 1, 60])

    def test_a_mitad_de_curso_se_proyecta(self):
        r = self.analizar({1: 80})
        self.assertFalse(r["completo"])
        self.assertEqual((r["aplicados"], r["filas"][10]["obtenido"], r["filas"][10]["aprueba"]), (25, 20, True))
        self.assertEqual(self.analizar({1: 80, 2: 40})["filas"][10]["bajas"], [2])

    def test_curso_que_ya_sumaba_cien(self):
        """40 + 60 con porcentajes 40 y 60: la misma nota final que sin porcentajes."""
        r = self.analizar({1: 35, 2: 50}, (40, 60), (40, 60))
        self.assertTrue(r["completo"])
        self.assertEqual(r["filas"][10]["obtenido"], 85)

    def test_unidad_incompleta_no_infla_la_nota(self):
        r = self.analizar({1: 80, 2: 100}, (50, 50), (80, 100))
        self.assertFalse(r["completo"])
        self.assertEqual(r["filas"][10]["obtenido"], 90)

    def test_sin_porcentajes_no_hay_nota_final(self):
        r = self.analizar({1: 80}, (None, None), (100, 100))
        self.assertEqual((r["evaluados"], r["filas"][10]["obtenido"]), (0, None))
        self.assertEqual([notas.pesos_completos(p) for p in ([], [None, 100], [50, 40], [33.33, 33.33, 33.34])],
                         [False, False, False, True])


class TestAnalizar(unittest.TestCase):
    def test_pendientes_solo_de_evaluaciones_aplicadas_y_activos(self):
        r = notas.analizar(EVS, [(10, True), (11, True), (12, False)], {(1, 10): 30}, 60)
        self.assertEqual(r["pendientes"], [(1, 11)])
        self.assertEqual((r["aplicados"], r["n_aplicadas"], r["completo"]), (40, 1, False))
        self.assertTrue(r["filas"][10]["aprueba"])
        self.assertIsNone(r["filas"][11]["aprueba"])

    def test_una_nota_pendiente_no_baja_el_promedio(self):
        r = notas.analizar(EVS, [(10, True), (11, True)], {(1, 10): 20, (2, 10): 30, (1, 11): 30}, 60)
        self.assertEqual((r["filas"][11]["proporcion"], r["filas"][11]["faltan"], r["promedio"]), (.75, 1, .625))

    def test_justo_la_minima_aprueba(self):
        r = notas.analizar(EVS, [(10, True), (11, True)], {(1, 10): 24, (2, 10): 36, (1, 11): 24, (2, 11): 35.5}, 60)
        self.assertTrue(r["completo"])
        self.assertEqual((r["filas"][10]["aprueba"], r["filas"][11]["aprueba"], r["aprueban"]), (True, False, 1))

    def test_cero_es_una_nota(self):
        r = notas.analizar(EVS, [(10, True)], {(1, 10): 0}, 60)
        self.assertEqual((r["filas"][10]["obtenido"], r["pendientes"], r["evaluados"]), (0, [], 1))

    def test_con_evaluaciones_por_crear_se_proyecta_sobre_cien(self):
        r = notas.analizar([(1, 40)], [(10, True)], {(1, 10): 34}, 60)
        self.assertFalse(r["completo"])
        self.assertTrue(r["filas"][10]["aprueba"])

    def test_sin_datos(self):
        r = notas.analizar([], [], {}, 60)
        self.assertEqual((r["promedio"], r["evaluados"], r["completo"]), (None, 0, False))


class TestLeerColumna(unittest.TestCase):
    def test_coma_vacias_y_salto_final(self):
        self.assertEqual(notas.leer_columna("34,5\r\n\r\n0\r\n", 40), [34.5, None, 0])

    def test_rechaza(self):
        for texto in ("34\n41", "34\nNSP", "Ana\t34", "\n\n", "-1", "nan"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                notas.leer_columna(texto, 40)


if __name__ == "__main__":
    unittest.main()
