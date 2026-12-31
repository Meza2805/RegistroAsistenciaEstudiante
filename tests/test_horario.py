"""Pruebas del horario de la escuela. Ejecutar con: python3 -m unittest discover -s tests -v"""
import copy
import os
import sys
import tempfile
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
from horario import datos as D  # noqa: E402
from horario.motor import PARTIBLE, SEGUIDOS, SENCILLA, Motor, repartir  # noqa: E402
import escuelas as E  # noqa: E402


def verificar(m, cargas, no=None):
    """Comprueba el resultado sin usar los índices del motor."""
    visto, bloques = set(), {}
    for c in m.clases:
        for i in range(c.largo):
            dia, b = m.lugar[c.t + i]
            assert dia == m.lugar[c.t][0], "cambia de día"
            for q in (("s", c.sec), ("d", c.doc)):
                assert (q, dia, b) not in visto, f"choque {q} {dia} {b}"
                visto.add((q, dia, b))
            assert (dia, b) not in (no or {}).get(c.doc, ()), "hora vetada"
        assert c.largo == 1 or m.lugar[c.t][1] not in (2, 5), "cruza el receso"
        bloques[c.sec, c.asig, c.doc] = bloques.get((c.sec, c.asig, c.doc), 0) + c.largo
    assert bloques == {(s, a, d): n for s, a, d, n, _ in cargas}, "bloques de más o de menos"


class TestMotor(unittest.TestCase):
    def resolver(self, cargas, seg=22, **k):
        m = Motor(E.NORMAL, cargas, **k)
        self.assertTrue(m.resolver(seg))
        verificar(m, cargas, k.get("no_puede"))
        return m

    def test_repartir(self):
        self.assertEqual((repartir(5, SEGUIDOS), repartir(3, SENCILLA), repartir(0, PARTIBLE)), ([2, 2, 1], [1, 1, 1], []))

    def test_un_docente_por_seccion(self):
        self.resolver(E.de_aula())

    def test_docentes_por_asignatura(self):
        self.resolver(E.por_asignatura())

    def test_sin_margen(self):
        self.resolver(E.completa())

    def test_horas_que_no_puede(self):
        cargas = E.por_asignatura(8)
        docs = sorted({c[2] for c in cargas})
        carga = {d: sum(c[3] for c in cargas if c[2] == d) for d in docs}
        no = {d: {(i % 5, 0), (i % 5, 1), ((i + 2) % 5, 5)} for i, d in enumerate(docs) if carga[d] <= 24}
        self.assertGreater(len(no), 3)
        self.resolver(cargas, no_puede=no)

    def test_seguidos_no_se_parten(self):
        cargas = E.de_aula(6, SEGUIDOS)
        m = self.resolver(cargas)
        self.assertFalse([c for c in m.clases if c.partida and c.asig in ("LyL", "Mat")])

    def test_respeta_las_fijas(self):
        cargas = E.de_aula(6)
        m = Motor(E.NORMAL, cargas, fijas=[(0, "Mat", "Guía0", 2, 0, 1)])
        self.assertTrue(m.resolver(20))
        verificar(m, cargas)
        self.assertEqual({m.lugar[c.t] for c in m.clases if c.fija}, {(0, 1), (0, 2)})

    def test_imposible_no_se_da_por_bueno(self):
        m = Motor(E.NORMAL, [("A", 1, "X", 20, SENCILLA), ("B", 1, "X", 20, SENCILLA)])
        self.assertFalse(m.resolver(1))
        self.assertTrue(m.sin_lugar)

    def test_se_puede_detener(self):
        m = Motor(E.NORMAL, E.por_asignatura(30))
        self.assertFalse(m.resolver(20, avisar=lambda a: False))


class TestDatos(unittest.TestCase):
    def setUp(self):
        self.d = D.ejemplo()

    def test_ejemplo_completo(self):
        d = self.d
        self.assertEqual(D.revisar(d)[0], [])
        self.assertEqual((D.capacidad(d), D.tramos(d)), (30, [[3, 3]] * 5))
        m = D.preparar(d)
        self.assertTrue(m.resolver(22))
        d["horario"] = D.resultado(d, m)
        self.assertEqual(D.choques(d), [])
        h = next(h for h in d["horario"] if h["largo"] == 2)
        h["fija"] = True
        antes = copy.deepcopy(h)
        m = D.preparar(d, 5)
        self.assertTrue(m.resolver(22))
        d["horario"] = D.resultado(d, m)
        self.assertIn(antes, d["horario"])
        self.assertEqual(D.choques(d), [])
        # Mover: todo cambio aceptado deja el horario sin choques
        si = no = 0
        for h in [x for x in d["horario"] if x["sec"] == "1A"]:
            for dia in range(5):
                for b in range(6):
                    nuevas, motivo = D.cambio(d, h, dia, b)
                    self.assertTrue((nuevas is None) == bool(motivo))
                    if nuevas:
                        si += 1
                        D.aplicar(nuevas)
                        self.assertEqual(D.choques(d), [])
                    else:
                        no += 1
        self.assertTrue(si and no, (si, no))
        h = next(h for h in d["horario"] if h["largo"] == 2)
        D.partir(d, h)
        self.assertEqual(D.choques(d), [])

    def test_choques_los_encuentra(self):
        d = self.d
        d["horario"] = [dict(sec=s, asig=1, doc=1, dia=0, ini=i, largo=l, fija=False) for s, i, l in (("1A", 0, 1), ("1B", 0, 1), ("2A", 2, 2))]
        t = " ".join(D.choques(d))
        for parte in ("ya tiene otra clase", "cruza el receso", "1 de 8 bloques"):
            self.assertIn(parte, t)

    def test_revision(self):
        def primero(cambiar):
            d = copy.deepcopy(self.d)
            cambiar(d)
            return D.revisar(d)
        self.assertIn("secciones", primero(lambda d: d.update(secciones=[]))[0][0][1])
        self.assertIn("solo hay 30", primero(lambda d: d["asignaturas"][0]["bloques"].update({"1": 9}))[0][0][1])
        self.assertIn("quedará 1 libre", primero(lambda d: d["asignaturas"][0]["bloques"].update({"1": 7}))[1][0][1])
        self.assertIn("Falta el docente de Inglés de 1A", primero(lambda d: d["da"].pop("1A|2"))[0][0][1])
        self.assertIn("solo puede en 25", primero(lambda d: d["docentes"][16].update(no=[[0, b] for b in range(5)]))[0][0][1])
        self.assertIn("no es una hora válida", primero(lambda d: d["jornadas"][0]["filas"][0].__setitem__(0, "siete"))[0][0][1])

        d = copy.deepcopy(self.d)
        for x in d["docentes"]:
            x["no"] = [[0, 0]]
        self.assertIn("lunes a las 7:15 hay 16 secciones con clase y solo 0", D._horas_sin_docentes(d, 30)[0][1])

        def todo_seguido(d):
            for a in d["asignaturas"]:
                a["modo"] = SEGUIDOS
        self.assertTrue(any("caben 10" in t for _, t in primero(todo_seguido)[0]))

    def test_cruzar_receso(self):
        self.d["cruza_receso"] = True
        self.assertEqual(D.tramos(self.d), [[6]] * 5)

    def test_limpiar(self):
        self.d["horario"] = [dict(sec="1A", asig=1, doc=1, dia=0, ini=0, largo=1, fija=True)]
        self.d["docentes"] = self.d["docentes"][1:]
        D.limpiar(self.d)
        self.assertEqual(self.d["horario"], [])
        self.assertNotIn("1A|1", self.d["da"])

    def test_turnos(self):
        t = D.copiar_turno(self.d, "Vespertino", ["12:30", "12:15"])
        self.assertEqual((D.titulo(t), D.horas(t, 0)[0], D.horas(t, 0)[-1]), ("Ejemplo · Vespertino", ("12:30", "13:15"), ("16:30", "17:15")))
        self.assertEqual([f[:2] for f in D.filas_del_dia(t, 2) if f[2] != D.CLASE], [["12:15", "13:00"], ["15:00", "15:15"]])
        self.assertEqual((t["secciones"], len(t["docentes"]), t["da"], t["guias"]), (self.d["secciones"], 20, {}, {}))
        self.assertIsNone(D.error_jornada(t["jornadas"][1]["filas"]))
        self.assertEqual(D.copiar_turno(t, "Matutino", ["7:15", "7:15"])["jornadas"], self.d["jornadas"])

    def test_secundaria(self):
        """Grados de dos cifras: se ordenan como números y cada uno toma sus bloques."""
        d = D.nuevo("Secundaria")
        d.update(grados=[7, 11], letras=7, secciones=["9A", "10A", "10G", "11B"])
        self.assertEqual(D.grados(d), ["9", "10", "11"])
        d["asignaturas"] = d["asignaturas"][:2]
        for a, n in zip(d["asignaturas"], (4, 2)):
            a["bloques"] = {"9": n, "10": n + 1, "11": n, "1": 9}
            d["docentes"].append({"id": a["id"], "nombre": a["corto"], "maximo": 30, "no": []})
            d["da"].update({f"{s}|{a['id']}": a["id"] for s in d["secciones"]})
        self.assertEqual((D.carga(d), D.revisar(d)[0]), ({1: 18, 2: 10}, []))
        m = D.preparar(d, 1)
        self.assertTrue(m.resolver(20))
        d["horario"] = D.resultado(d, m)
        self.assertEqual((D.choques(d), sum(h["largo"] for h in d["horario"] if h["sec"] == "10G")), ([], 8))

    def test_guia_e_inspectoria(self):
        self.assertEqual(D.poner_guia(self.d, "1B", 1), "1A")
        self.assertEqual((self.d["guias"]["1B"], "1A" in self.d["guias"]), (1, False))
        self.assertTrue(any("guía de 1A" in t for _, t in D.revisar(self.d)[1]))
        self.assertIsNone(D.poner_guia(self.d, "1B", 1))
        self.assertNotIn("1B", self.d["guias"])
        self.assertEqual((D.inspectoria(self.d)[1], D.inspectoria(self.d)[17]), (30 - D.carga(self.d)[1], 0))
        self.assertTrue(D.la_da_el_guia(self.d, "Habilidades para la Vida"))
        self.assertFalse(D.la_da_el_guia(self.d, "Receso"))
        self.d["docentes"] = [x for x in self.d["docentes"] if x["id"] != 5]
        D.limpiar(self.d)
        self.assertNotIn(5, self.d["guias"].values())

    def test_horario_de_la_version_anterior(self):
        viejo = {k: v for k, v in self.d.items() if k not in D.EXTRAS}
        d = D.completar(copy.deepcopy(viejo))
        self.assertEqual({k: d[k] for k in D.EXTRAS}, D.EXTRAS)
        self.assertEqual(({k: d[k] for k in viejo}, D.revisar(d)[0], D.inspectoria(d)[1], D.titulo(d)), (viejo, [], 0, "Ejemplo"))
        d["guias"]["1A"] = 1
        self.assertEqual(D.EXTRAS["guias"], {})

    def test_archivos(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = os.path.join(t, "copia.json")
            D.exportar(self.d, ruta)
            self.assertEqual(D.leer(ruta), self.d)
            for malo in ("{", "[]", '{"nombre": "x"}'):
                with open(ruta, "w") as f:
                    f.write(malo)
                self.assertRaises(ValueError, D.leer, ruta)
        n = D.copiar_semestre(self.d, "II")
        self.assertEqual((n["da"], n["horario"], len(n["docentes"])), ({}, [], 20))


if __name__ == "__main__":
    unittest.main()
