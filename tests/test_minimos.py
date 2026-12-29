"""Pruebas de los mínimos de INATEC y del borrador de conclusiones (datos ficticios, sin base de datos)."""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cuaderno import fechas, minimos  # noqa: E402

INICIO = date(2026, 10, 13)
CLASES, _ = fechas.calendario(INICIO, ["Martes", "Jueves"], 12)
FIN = CLASES[-1]


def curso(asistencia, retirados=(), notas=None, impartida=1, puntos=(40, 60)):
    """asistencia: por clase, conjunto de estudiantes presentes. 10 estudiantes."""
    ests = [{"id": i, "nombre": f"E{i}", "sexo": "F" if i < 4 else "M", "activo": i not in retirados,
             "carnet": "", "cedula": ""} for i in range(10)]
    return {"estudiantes": ests, "fecha_inicio": INICIO, "fecha_fin": FIN, "dias_clase": ["Martes", "Jueves"],
            "carga_horaria": 30, "nota_minima": 60, "notas": notas or {},
            "sesiones": [{"fecha": f, "estados": {e["id"]: "P" if e["id"] in p else "A" for e in ests}}
                         for f, p in zip(CLASES, asistencia)],
            "unidades": [{"numero": 1, "nombre": "Fundamentos", "actividades": [
                {"actividad": f"A{k}", "horas": 2.5, "fecha": f, "impartida": impartida if k < len(asistencia) else None,
                 "incidencias": None, "estrategia": None} for k, f in enumerate(CLASES)],
                "evaluaciones": [{"id": k, "nombre": f"V{k}", "puntos": p} for k, p in enumerate(puntos)]}]}


def indicador(datos, clave, hoy):
    return next(i for i in minimos.evaluar(datos, hoy) if i["clave"] == clave)


class TestMinimos(unittest.TestCase):
    def test_asistencia_a_mitad_de_curso(self):
        d = curso([set(range(6))] * 6)  # 36 de 60; para 84 de 120 faltan 48 en 6 clases = 8 por clase
        i = indicador(d, "asistencia", CLASES[5])
        self.assertEqual((i["nivel"], i["valor"]), ("bajo", 0.6))
        self.assertIn("8 de 10 en las 6 clases", i["detalle"])
        # Con 5 retirados ya no alcanza: 36 + 5 × 6 = 66 de 120
        i = indicador(curso([set(range(6))] * 6, retirados=range(5, 10)), "asistencia", CLASES[5])
        self.assertIn("lo máximo posible es 55 %", i["detalle"])

    def test_ultima_clase_y_curso_terminado(self):
        d = curso([set(range(7))] * 11)  # 77; faltan 7 en la última
        self.assertIn("deben asistir 7 de 10 en la última clase", indicador(d, "asistencia", CLASES[10])["detalle"])
        d = curso([set(range(5))] * 12)
        i = indicador(d, "asistencia", FIN + timedelta(days=1))
        self.assertEqual((i["nivel"], i["detalle"]), ("bajo", "60 de 120 asistencias."))

    def test_retencion(self):
        hoy = CLASES[0]
        self.assertEqual(indicador(curso([], retirados=[9]), "retencion", hoy)["nivel"], "ok")
        self.assertEqual(indicador(curso([], retirados=[8, 9]), "retencion", hoy)["nivel"], "riesgo")
        self.assertEqual(indicador(curso([], retirados=[7, 8, 9]), "retencion", hoy)["nivel"], "bajo")

        terminado = indicador(curso([], retirados=[8, 9]), "retencion", FIN + timedelta(days=1))
        self.assertEqual((terminado["nivel"], terminado["detalle"]), ("ok", "8 de 10 estudiantes."))

    def test_rendimiento_provisional_no_exige_los_100_puntos(self):
        d = curso([set(range(10))] * 3, notas={(0, e): 30 for e in range(10)})  # 30 de 40
        i = indicador(d, "rendimiento", CLASES[2])
        self.assertEqual((i["valor"], i["nivel"]), (1, "ok"))
        self.assertIn("40 de 100 puntos", i["detalle"])
        d["notas"].update({(1, e): 10 for e in range(10)})  # evaluado todo: 40 de 100
        self.assertEqual(indicador(d, "rendimiento", CLASES[2])["valor"], 0)

    def test_horas(self):
        d = curso([set(range(10))] * 4)
        self.assertEqual(indicador(d, "horas", CLASES[3])["valor"], 1)
        self.assertIn("1 actividad sin indicar", indicador(d, "horas", CLASES[4])["detalle"])
        self.assertAlmostEqual(indicador(d, "horas", FIN + timedelta(days=1))["valor"], 10 / 30)
        self.assertEqual(indicador(curso([]), "horas", INICIO - timedelta(days=5))["nivel"], "sin_datos")

    def test_curso_vacio(self):
        d = curso([])
        d.update(estudiantes=[], unidades=[], fecha_inicio=None, fecha_fin=None, carga_horaria=None)
        self.assertEqual({i["nivel"] for i in minimos.evaluar(d)}, {"sin_datos"})
        self.assertTrue(all("[" in t or "No se registraron" in t for t in minimos.borrador(d).values()))

    def test_faltas_seguidas(self):
        d = curso([{0, 1, 2}, {0, 1}, {0, 3}], retirados=[9])
        faltas = {e["nombre"]: n for e, n in minimos.por_contactar(d)}
        self.assertNotIn("E1", faltas)       # una sola falta
        self.assertEqual(faltas["E2"], 2)
        self.assertEqual(faltas["E4"], 3)
        self.assertNotIn("E3", faltas)       # volvió
        self.assertNotIn("E9", faltas)       # retirado


class TestAgenda(unittest.TestCase):
    """Curso de martes y jueves desde el 13/10/2026."""

    def test_clase_de_hoy_y_listas_olvidadas(self):
        d = curso([set(range(10))] * 2)  # 13 y 15 de octubre
        a = fechas.agenda(d, date(2026, 10, 22))
        self.assertEqual((a["hoy"], a["tomada"], a["proxima"]), (True, False, date(2026, 10, 27)))
        self.assertEqual(a["sin_lista"], [date(2026, 10, 20)])
        self.assertTrue(fechas.agenda(d, date(2026, 10, 15))["tomada"])

    def test_fuera_del_curso_y_sin_dias(self):
        d = curso([])
        antes = fechas.agenda(d, date(2026, 10, 1))
        self.assertEqual((antes["hoy"], antes["proxima"], antes["sin_lista"]), (False, INICIO, []))
        self.assertIsNone(fechas.agenda(d, FIN)["proxima"])
        self.assertFalse(fechas.agenda(d, FIN + timedelta(days=7))["hoy"])
        self.assertIsNone(fechas.agenda({**d, "dias_clase": []}, INICIO))

    def test_sin_fechas_del_curso_cuenta_desde_la_primera_lista(self):
        d = {**curso([set(range(10))]), "fecha_inicio": None, "fecha_fin": None}  # Una lista, el 13
        self.assertEqual(fechas.agenda(d, date(2026, 10, 17))["sin_lista"], [date(2026, 10, 15)])
        self.assertEqual(fechas.agenda({**d, "sesiones": []}, date(2026, 10, 17))["sin_lista"], [])
        self.assertEqual(fechas.agenda({**d, "sesiones": []}, date(2026, 10, 17))["proxima"], date(2026, 10, 20))

    def test_un_feriado_no_es_una_lista_olvidada(self):
        d = {**curso([]), "fecha_inicio": date(2026, 12, 1), "fecha_fin": date(2026, 12, 31)}
        a = fechas.agenda(d, date(2026, 12, 8))  # Martes, Inmaculada Concepción
        self.assertEqual((a["hoy"], a["proxima"]), (False, date(2026, 12, 10)))
        self.assertNotIn(date(2026, 12, 8), fechas.agenda(d, date(2026, 12, 10))["sin_lista"])


class TestBorrador(unittest.TestCase):
    def test_usa_las_cifras_del_grupo(self):
        notas = {(ev, e): 40 for ev in (0, 1) for e in range(6)}
        d = curso([set(range(6))] * 12, retirados=[7, 8, 9], notas=notas)
        b = minimos.borrador(d)
        self.assertIn("30 de las 30 horas del módulo (100 %)", b["concl_programacion"])
        self.assertIn("De los 10 estudiantes matriculados (4 mujeres y 6 varones), 3 causaron baja y 7 finalizaron "
                      "el curso, para una retención del 70 %.", b["concl_asistencia"])
        self.assertIn("60 %: 72 de 120 asistencias esperadas en 12 clases", b["concl_asistencia"])
        self.assertIn("3 de los estudiantes que causaron baja no asistieron", b["concl_asistencia"])
        self.assertIn("La asistencia y la retención quedaron por debajo de los mínimos de INATEC (70 % y 80 %)",
                      b["concl_asistencia"])
        self.assertIn("De 6 estudiantes evaluados, 6 aprobaron el módulo, para un rendimiento del 100 % y una nota "
                      "promedio de 80.", b["concl_rendimiento"])
        self.assertIn("1 estudiante activo no fue evaluado", b["concl_rendimiento"])
        self.assertIn("segunda inasistencia", b["propuestas_mejora"])

    def test_incidencias_del_plan(self):
        d = curso([set(range(10))] * 12)
        d["unidades"][0]["actividades"][2].update(impartida=0, incidencias="Corte de luz.", estrategia="Clase extra.")
        b = minimos.borrador(d)
        self.assertIn("«A2»", b["concl_programacion"])
        self.assertIn("- A2 (20/10/2026): Corte de luz. Recuperación: Clase extra.", b["concl_incidencias"])
        self.assertNotIn("por debajo", b["concl_asistencia"])


if __name__ == "__main__":
    unittest.main()
