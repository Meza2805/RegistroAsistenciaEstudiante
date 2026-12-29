import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cuaderno import notas  # noqa: E402

EVS = [(1, 40), (2, 60)]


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
