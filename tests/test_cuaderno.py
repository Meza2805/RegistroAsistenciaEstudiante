"""Pruebas del Cuaderno Docente: datos, calificaciones y Excel generado."""
import os
import sys
from datetime import date
import tempfile
import unittest
import zipfile

_TMP = tempfile.mkdtemp(prefix="spae_tests_cuaderno_")
os.environ["XDG_DATA_HOME"] = os.environ["APPDATA"] = _TMP  # Linux y Windows
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database as db  # noqa: E402
from cuaderno import instrumentos as ins
from cuaderno import fechas, generador, notas  # noqa: E402
from cuaderno.xlsx import Libro  # noqa: E402


class BaseCuaderno(unittest.TestCase):
    N_EST = 15     # más filas que la plantilla (13)
    FECHAS = [f"2026-07-{d:02d}" for d in (7, 9, 14, 16, 21, 23, 28, 30)] + \
             [f"2026-08-{d:02d}" for d in (4, 6, 11, 13, 18, 20)]  # 14 sesiones (> 12 columnas)

    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=_TMP)
        db.DB_NAME = os.path.join(self.dir, "test.db")
        db.PBKDF2_ITERACIONES = 1_000
        db.inicializar_db()
        self.u = db.crear_usuario_inicial("profe", "Clave#2026x", None, "Rafael", "Meza")
        db.insertar_centro("CI Nicaragua", "INATEC", self.u, genera_cuaderno=1)
        db.insertar_centro("Colegio", "Privado", self.u)
        db.insertar_anio("2026", self.u)
        db.insertar_asignatura("Backend con Java", "JAVA1", self.u)
        db.insertar_turno("Nocturno", "18:00", "20:00", self.u)
        self.g = db.insertar_grupo(1, 1, 1, 1, self.u)
        self.ests = []
        for i in range(1, self.N_EST + 1):
            e = db.insertar_estudiante(f"0010101{i:02d}0000A", f"NOMBRE{i:02d}", f"APELLIDO{i:02d}", "", "", "",
                                       self.u, sexo="F" if i % 3 == 0 else "M")
            db.inscribir_estudiante(self.g, e)
            db.asignar_carnet_centro(e, 1, f"ID{i:04d}")
            self.ests.append(e)
        for k, f in enumerate(self.FECHAS):
            db.registrar_asistencia(self.g, f, "", self.u,
                                    [(e, "A" if (k + i) % 5 == 0 else "P", "") for i, e in enumerate(self.ests)])
        # El último estudiante se retira
        ins = next(r[0] for r in db.obtener_estudiantes_de_grupo(self.g) if r[1] == self.ests[-1])
        db.desinscribir_estudiante(ins)

        db.guardar_unidad(self.g, 1, "Fundamentos")
        db.guardar_unidad(self.g, 2, "Backend")
        (self.u1, _, _), (self.u2, _, _) = db.obtener_unidades(self.g)
        db.guardar_actividad(self.u1, "A1. Entorno", 15, "2026-07-07", 1, None, None)
        db.guardar_actividad(self.u2, "A2. Spring", 15, "2026-07-09", 0, "Feriado", "Reposición")
        self.ev1 = db.guardar_evaluacion(self.u1, "Reto 1", 40)
        self.ev2 = db.guardar_evaluacion(self.u2, "Proyecto", 60)
        for e in self.ests[:-1]:
            db.guardar_calificacion(self.ev1, e, 35)
            db.guardar_calificacion(self.ev2, e, 50)
        db.guardar_calificacion(self.ev1, self.ests[-1], 10)
        datos = db.datos_sugeridos_cuaderno(self.g, self.u)
        datos.update(codigo_grupo="CCA-TEST", nivel_formacion="Especialización", carga_horaria=30,
                     fecha_inicio="2026-07-07", fecha_fin="2026-08-20", dias_clase="Martes,Jueves",
                     val_material=1, val_fungible=0, val_puntaje=9)
        db.guardar_cuaderno(self.g, datos, self.u)


class TestReglasInatec(BaseCuaderno):
    def test_retirado_sigue_contando_en_la_asistencia(self):
        antes = generador.resumen(db.obtener_datos_cuaderno(self.g))
        # Clase nueva: el retirado ya no aparece en la lista
        db.registrar_asistencia(self.g, "2026-08-25", "", self.u, [(e, "P", "") for e in self.ests[:-1]])
        datos = db.obtener_datos_cuaderno(self.g)
        r = generador.resumen(datos)
        self.assertEqual(r["asistencia_esperada"], self.N_EST * (len(self.FECHAS) + 1))
        self.assertEqual(r["asistencia_real"], antes["asistencia_real"] + self.N_EST - 1)
        self.assertEqual(r["asistencia_sin_marca"], 0)
        ruta = os.path.join(self.dir, "r.xlsx")
        generador.generar(datos, ruta)
        self.assertIn("❌", Libro(ruta).texto("Asistencia", f"AK{10 + self.N_EST}"))

    def test_horas_impartidas_no_superan_la_carga(self):
        db.guardar_cuaderno(self.g, {"carga_horaria": 20}, self.u)  # el plan suma 30 h, 15 impartidas
        self.assertEqual(generador.resumen(db.obtener_datos_cuaderno(self.g))["horas_impartidas"], 10)
        db.guardar_actividad(self.u2, "A3. Extra", 10, None, 1, None, None)
        r = generador.resumen(db.obtener_datos_cuaderno(self.g))
        self.assertLessEqual(r["horas_impartidas"], 20)

    def test_dias_de_clase_son_los_mismos_en_grupo_y_cuaderno(self):
        self.assertEqual(db.obtener_dias_clase(self.g), ["Martes", "Jueves"])
        db.actualizar_grupo(self.g, 1, 1, 1, 1, self.u, "CCA-TEST", dias_clase="Lunes")
        self.assertEqual(db.obtener_cuaderno(self.g)["dias_clase"], "Lunes")
        self.assertEqual(db.obtener_datos_cuaderno(self.g)["dias_clase"], ["Lunes"])
        db.guardar_cuaderno(self.g, {"aula": "Lab 1"}, self.u)  # Guardar otra parte no los cambia
        self.assertEqual(db.obtener_dias_clase(self.g), ["Lunes"])

    def test_codigo_es_el_mismo_en_grupo_y_cuaderno(self):
        self.assertEqual(db.obtener_todos_grupos()[0][18], "CCA-TEST")
        db.actualizar_grupo(self.g, 1, 1, 1, 1, self.u, "CCA-2", "XIV")
        datos = db.obtener_datos_cuaderno(self.g)
        self.assertEqual((datos["codigo_grupo"], datos["temporada"]), ("CCA-2", "XIV Temporada"))
        db.guardar_cuaderno(self.g, {"codigo_grupo": "CCA-3"}, self.u)
        self.assertEqual(db.obtener_todos_grupos()[0][18:20], ("CCA-3", "XIV"))
        otro = db.insertar_grupo(1, 1, 1, 1, self.u, "CCA-4")
        self.assertEqual(db.datos_sugeridos_cuaderno(otro, self.u)["codigo_grupo"], "CCA-4")


class TestFechas(unittest.TestCase):
    def test_feriados(self):
        self.assertIn(date(2026, 4, 2), fechas.feriados(2026))   # Jueves Santo
        self.assertIn(date(2027, 3, 26), fechas.feriados(2027))  # Viernes Santo

    def test_calendario_salta_feriados_y_dias_sin_clase(self):
        dias, omitidas = fechas.calendario(date(2026, 9, 8), ["Martes", "Jueves"], 4, {date(2026, 9, 10)})
        self.assertEqual(dias, [date(2026, 9, d) for d in (8, 17, 22, 24)])
        self.assertEqual(set(omitidas), {date(2026, 9, 10), date(2026, 9, 15)})
        con_feriado, _ = fechas.calendario(date(2026, 9, 8), ["Martes"], 2, saltar_feriados=False)
        self.assertEqual(con_feriado[-1], date(2026, 9, 15))
        self.assertEqual(fechas.calendario(date(2026, 9, 8), [], 4), ([], {}))

    def test_repartir_conserva_el_ritmo(self):
        d = [date(2026, 7, n) for n in (7, 9, 14, 16)]
        n = [date(2027, 1, x) for x in (5, 7, 12, 14)]
        periodo = (d[0], d[-1])
        # La segunda actividad dura dos clases (hubo sesión el 14 sin actividad nueva)
        self.assertEqual(fechas.repartir([d[0], d[1], d[3]], d, periodo, n), [n[0], n[1], n[3]])
        self.assertEqual(fechas.repartir([d[0], d[0], d[1]], [], periodo, n), [n[0], n[0], n[1]])
        # Fechas de otro año, faltantes o desordenadas: reparto parejo
        self.assertEqual(fechas.repartir([date(2025, 7, 1), d[1]], d, periodo, n), [n[0], n[2]])
        self.assertEqual(fechas.repartir([None, d[1], d[0], None], [], periodo, n), n)
        # Menos clases que antes: todo cabe
        self.assertEqual(fechas.repartir(d, d, periodo, n[:2]), [n[0], n[0], n[1], n[1]])
        self.assertEqual(fechas.repartir(d, d, periodo, []), [None] * 4)


class TestCopiarGrupo(BaseCuaderno):
    def copiar(self, codigo="CCA-XV", textos=True):
        plan = db.obtener_plan(self.g)
        return db.copiar_grupo(self.g, 1, 1, codigo, "XV", "2026-10-06", "2026-11-19", "Martes,Jueves",
                               {plan[0][0]: "2026-10-06", plan[1][0]: "2026-10-08"}, textos, self.u)

    def test_copia_plan_y_evaluaciones_sin_datos_de_la_temporada(self):
        db.guardar_cuaderno(self.g, {"propuestas_mejora": "Más práctica"}, self.u)
        antes = db.obtener_datos_cuaderno(self.g)
        n = db.obtener_datos_cuaderno(self.copiar())
        self.assertEqual([[(a["actividad"], a["horas"]) for a in u["actividades"]] for u in n["unidades"]],
                         [[(a["actividad"], a["horas"]) for a in u["actividades"]] for u in antes["unidades"]])
        self.assertEqual([[(e["nombre"], e["puntos"]) for e in u["evaluaciones"]] for u in n["unidades"]],
                         [[(e["nombre"], e["puntos"]) for e in u["evaluaciones"]] for u in antes["unidades"]])
        actividades = [a for u in n["unidades"] for a in u["actividades"]]
        self.assertEqual([a["fecha"] for a in actividades], [date(2026, 10, 6), date(2026, 10, 8)])
        self.assertTrue(all(a["impartida"] is a["incidencias"] is a["estrategia"] is None for a in actividades))
        self.assertEqual((n["estudiantes"], n["sesiones"], n["notas"]), ([], [], {}))
        self.assertEqual((n["codigo_grupo"], n["fecha_fin"], n["carga_horaria"]), ("CCA-XV", date(2026, 11, 19), 30))
        self.assertIsNone(n["val_material"])
        self.assertIsNone(n["val_puntaje"])
        self.assertEqual(n["textos_repetidos"], ["propuestas_mejora"])
        self.assertTrue(any("igual al de otro grupo" in a for a in generador.revisar(n)[1]))
        self.assertEqual({**db.obtener_datos_cuaderno(self.g), "textos_repetidos": []}, antes)  # origen intacto

    def test_sin_textos_y_con_codigo_repetido(self):
        db.guardar_cuaderno(self.g, {"propuestas_mejora": "Más práctica"}, self.u)
        self.assertIsNone(db.obtener_cuaderno(self.copiar(textos=False))["propuestas_mejora"])
        grupos, unidades = len(db.obtener_todos_grupos()), db.obtener_conexion()
        total = unidades.execute("SELECT COUNT(*) FROM UnidadesGrupo").fetchone()[0]
        with self.assertRaises(db.sqlite3.IntegrityError):
            self.copiar("cca-xv")
        self.assertEqual(len(db.obtener_todos_grupos()), grupos)
        self.assertEqual(unidades.execute("SELECT COUNT(*) FROM UnidadesGrupo").fetchone()[0], total)
        unidades.close()

    def test_otro_turno_actualiza_el_horario(self):
        db.insertar_turno("Sabatino", "08:00", "12:00", self.u)
        n = db.copiar_grupo(self.g, 1, 2, "", "", "2026-10-03", "2026-12-05", "Sábado", {}, True, self.u)
        self.assertEqual(db.obtener_cuaderno(n)["horario"], "08:00 - 12:00")


class TestDatosCuaderno(BaseCuaderno):
    def test_sede_marcada(self):
        self.assertTrue(db.grupo_genera_cuaderno(self.g))
        otro = db.insertar_grupo(1, 2, 1, 1, self.u)
        self.assertFalse(db.grupo_genera_cuaderno(otro))

    def test_sugeridos_reutilizan_cuaderno_previo_de_la_sede(self):
        db.guardar_cuaderno(self.g, {"sector": "Comercio y Servicio"}, self.u)
        db.insertar_asignatura("Python", "PY1", self.u)
        nuevo = db.insertar_grupo(2, 1, 1, 1, self.u)
        sug = db.datos_sugeridos_cuaderno(nuevo, self.u)
        self.assertEqual(sug["sector"], "Comercio y Servicio")
        self.assertEqual(sug["carrera_curso"], "Python")
        self.assertEqual(sug["docente"], "Rafael Meza")

    def test_guardado_parcial_no_borra_otros_campos(self):
        db.guardar_cuaderno(self.g, {"concl_programacion": "Bien"}, self.u)
        c = db.obtener_cuaderno(self.g)
        self.assertEqual(c["concl_programacion"], "Bien")
        self.assertEqual(c["codigo_grupo"], "CCA-TEST")

    def test_nota_fuera_de_rango_se_rechaza_y_vacia_se_borra(self):
        self.assertFalse(db.guardar_calificacion(self.ev1, self.ests[0], 41))
        self.assertFalse(db.guardar_calificacion(self.ev1, self.ests[0], -1))
        self.assertTrue(db.guardar_calificacion(self.ev1, self.ests[0], None))
        self.assertNotIn((self.ev1, self.ests[0]), db.obtener_calificaciones(self.g))

    def test_unidad_duplicada_y_eliminacion_en_cascada(self):
        self.assertFalse(db.guardar_unidad(self.g, 1, "Repetida"))
        db.eliminar_unidad(self.u2)
        self.assertEqual(len(db.obtener_plan(self.g)), 1)
        self.assertEqual([e[0] for e in db.obtener_evaluaciones(self.g)], [self.ev1])
        self.assertTrue(all(ev == self.ev1 for ev, _ in db.obtener_calificaciones(self.g)))

    def test_datos_para_el_generador(self):
        d = db.obtener_datos_cuaderno(self.g)
        self.assertEqual(len(d["estudiantes"]), self.N_EST)
        self.assertFalse(d["estudiantes"][-1]["activo"])
        self.assertEqual(d["estudiantes"][0]["carnet"], "ID0001")
        self.assertEqual(len(d["sesiones"]), len(self.FECHAS))
        self.assertEqual(d["dias_clase"], ["Martes", "Jueves"])
        self.assertEqual(d["turno"], "Nocturno")

    def test_resumen_y_revision(self):
        d = db.obtener_datos_cuaderno(self.g)
        r = generador.resumen(d)
        self.assertEqual(r["matricula_inicial"], {"F": 5, "M": 10, "total": 15})
        self.assertEqual(r["matricula_final"]["total"], 14)
        self.assertEqual(r["aprobados"]["total"], 14)  # el retirado tiene 10 puntos
        self.assertAlmostEqual(r["retencion"], 14 / 15)
        presentes = sum(1 for k in range(len(self.FECHAS)) for i in range(self.N_EST) if (k + i) % 5)
        self.assertEqual(r["asistencia_real"], presentes)
        faltan, avisos = generador.revisar(d)
        self.assertEqual(faltan, [])
        self.assertTrue(any("Informe Memoria" in a for a in avisos))

    def test_los_pendientes_dicen_donde_se_corrigen(self):
        d = db.obtener_datos_cuaderno(self.g)
        for e in d["estudiantes"]:
            e["sexo"], e["carnet"] = None, None
        d["docente"] = ""
        lista = generador.pendientes(d)
        self.assertLessEqual({p["paso"] for p in lista}, set(generador.LUGARES))
        self.assertEqual([p["paso"] for p in lista if p["obligatorio"]], ["datos"])
        sexo = [p for p in lista if p["paso"] == "sexo"]
        self.assertEqual([len(p["nombres"]) for p in sexo], [len(d["estudiantes"])])  # Un solo aviso para todos

    def test_revision_detecta_faltantes(self):
        db.guardar_cuaderno(self.g, {"codigo_grupo": None, "fecha_fin": "2026-01-01"}, self.u)
        faltan, _ = generador.revisar(db.obtener_datos_cuaderno(self.g))
        self.assertTrue(any("Código de grupo" in f for f in faltan))
        self.assertTrue(any("anterior a la de inicio" in f for f in faltan))
        with self.assertRaises(ValueError):
            generador.generar(db.obtener_datos_cuaderno(self.g), os.path.join(self.dir, "x.xlsx"))


class TestOpcionesDelGrupo(BaseCuaderno):
    """La hoja de asistencia y el proyecto de evaluación se eligen en cada grupo."""

    def generar(self, **opciones):
        if opciones:
            db.guardar_cuaderno(self.g, opciones, self.u)
        ruta = os.path.join(self.dir, "opciones.xlsx")
        generador.generar(db.obtener_datos_cuaderno(self.g), ruta)
        return Libro(ruta)

    def libro(self):
        with zipfile.ZipFile(os.path.join(self.dir, "opciones.xlsx")) as z:
            return z.read("xl/workbook.xml").decode("utf-8")

    def test_sin_tocar_nada_todo_sigue_igual(self):
        d = db.obtener_datos_cuaderno(self.g)
        self.assertEqual((d["con_asistencia"], d["con_proyecto"]), (1, 0))
        self.assertFalse([p for p in generador.pendientes(d) if p["paso"] == "proyecto"])
        lb = self.generar()
        self.assertNotIn("Proyecto", " ".join(lb.rutas))
        self.assertNotIn('<sheet name="Asistencia" sheetId="12" state', self.libro())

    def test_una_base_anterior_recibe_los_campos_sin_perder_datos(self):
        conn = db.obtener_conexion()
        with conn:
            for tabla, columna in (("CuadernoGrupo", "con_asistencia"), ("CuadernoGrupo", "con_proyecto"),
                                   ("UnidadesGrupo", "capacidad"), ("Evaluaciones", "instrumento"), ("Evaluaciones", "fecha")):
                conn.execute(f"ALTER TABLE {tabla} DROP COLUMN {columna}")
        conn.close()
        db.inicializar_db()
        d = db.obtener_datos_cuaderno(self.g)
        self.assertEqual((d["con_asistencia"], d["con_proyecto"], d["codigo_grupo"]), (1, 0, "CCA-TEST"))
        self.assertEqual([ev["puntos"] for u in d["unidades"] for ev in u["evaluaciones"]], [40, 60])

    def test_asistencia_aparte_conserva_los_promedios(self):
        lb = self.generar(con_asistencia=0)
        self.assertIn('<sheet name="Asistencia" sheetId="12" state="hidden"', self.libro())
        self.assertNotIn("Print_Area\" localSheetId=\"3\"", self.libro())  # LibreOffice la imprimiría
        self.assertNotIn("APELLIDO", lb.hoja("Asistencia").to_xml())  # Oculta y sin datos de nadie
        for hoja in lb.rutas:
            self.assertNotRegex(lb.hoja(hoja).to_xml(), r"<f>[^<]*Asistencia!")
        r = generador.resumen(db.obtener_datos_cuaderno(self.g))
        self.assertIn(f"<v>{self.N_EST}</v>", lb.hoja("Portada")._celda_xml("F9"))
        self.assertIn(f"<v>{r['asistencia']}</v>", lb.hoja("Informe Memoria")._celda_xml("A25"))
        self.assertIn(f"<v>{r['asistencia_real']}</v>", lb.hoja("Valoración del Curso")._celda_xml("G21"))

    def test_asistencia_aparte_y_sin_clases_registradas(self):
        conn = db.obtener_conexion()
        with conn:
            conn.execute("DELETE FROM DetalleAsistencia")
            conn.execute("DELETE FROM SesionesAsistencia")
        conn.close()
        faltan, avisos = generador.revisar(db.obtener_datos_cuaderno(self.g))
        self.assertEqual(faltan, [])  # La asistencia nunca fue obligatoria para generar
        self.assertTrue(any("No hay clases" in a for a in avisos))
        lb = self.generar(con_asistencia=0)
        self.assertFalse(any("No hay clases" in a for a in generador.revisar(db.obtener_datos_cuaderno(self.g))[1]))
        for hoja, celda in (("Informe Memoria", "A25"), ("Valoración del Curso", "B21"), ("Valoración del Curso", "G21")):
            self.assertNotIn("<v>", lb.hoja(hoja)._celda_xml(celda))

    def test_proyecto_de_evaluacion(self):
        import re
        import xml.dom.minidom
        db.guardar_capacidad(self.u1, "Prepara el entorno & escribe código")
        db.guardar_instrumento(self.ev1, "Lista de cotejo", "2026-07-16")
        lb = self.generar(con_proyecto=1)
        hojas = re.findall(r'<sheet name="([^"]+)"', self.libro())
        self.assertEqual(hojas[hojas.index("Calificaciones Detalle") - 2:][:2],
                         ["Proyecto Evaluación UD1", "Proyecto Evaluación UD2"])
        # Cada área de impresión sigue apuntando a su propia hoja
        areas = re.findall(r'localSheetId="(\d+)"[^>]*>\'?([^\'!]+)\'?!', self.libro())
        self.assertGreater(len(areas), 8)
        for i, hoja in areas:
            self.assertEqual(hojas[int(i)], hoja)
        h = "Proyecto Evaluación UD1"
        self.assertEqual([lb.texto(h, c) for c in ("D9", "D10", "I6", "A14", "E14", "I14")],
                         ["UD1. Fundamentos", "Prepara el entorno & escribe código", "16/07/2026", "Reto 1",
                          "Lista de cotejo", "40 pts"])
        with zipfile.ZipFile(os.path.join(self.dir, "opciones.xlsx")) as z:
            self.assertEqual(len(z.namelist()), len(set(z.namelist())))
            tipos = z.read("[Content_Types].xml").decode()
            for n in z.namelist():
                if n.endswith((".xml", ".rels")):
                    xml.dom.minidom.parseString(z.read(n))
                if n.startswith(("xl/worksheets/sheet", "xl/drawings/drawing")):
                    self.assertIn(f'PartName="/{n}"', tipos)
        x = lb.hoja(h).to_xml()
        pos = [x.index(f"<{b}") for b in ("sheetPr", "dimension", "sheetViews", "sheetFormatPr", "cols", "sheetData",
                                          "mergeCells", "printOptions", "pageMargins", "pageSetup", "headerFooter", "drawing")]
        self.assertEqual(pos, sorted(pos))

    def test_lo_que_falta_en_el_proyecto_no_impide_generar(self):
        db.guardar_cuaderno(self.g, {"con_proyecto": 1}, self.u)
        db.guardar_unidad(self.g, 3, "Sin evaluar")
        db.guardar_instrumento(self.ev2, "Rúbrica", "2027-01-15")
        lista = [p for p in generador.pendientes(db.obtener_datos_cuaderno(self.g))]
        self.assertFalse([p for p in lista if p["obligatorio"]])
        self.assertEqual([p["nombres"] for p in lista if p["paso"] == "proyecto"],
                         [["UD1. Fundamentos", "UD2. Backend"], ["Reto 1"], ["Reto 1"], ["Proyecto"]])
        self.assertIn(["UD3. Sin evaluar"], [p["nombres"] for p in lista])
        self.assertNotIn("Proyecto Evaluación UD3", self.generar().rutas)

    def test_copiar_grupo_lleva_las_opciones_y_no_las_fechas(self):
        db.guardar_cuaderno(self.g, {"con_asistencia": 0, "con_proyecto": 1}, self.u)
        db.guardar_capacidad(self.u1, "Programa")
        db.guardar_instrumento(self.ev1, "Rúbrica", "2026-07-16")
        n = db.obtener_datos_cuaderno(db.copiar_grupo(self.g, 1, 1, "OTRO", "", "2026-10-06", "2026-11-19", "Martes", {},
                                                      True, self.u))
        self.assertEqual((n["con_asistencia"], n["con_proyecto"], n["unidades"][0]["capacidad"]), (0, 1, "Programa"))
        ev = n["unidades"][0]["evaluaciones"][0]
        self.assertEqual((ev["instrumento"], ev["fecha"]), ("Rúbrica", None))
        # Un grupo nuevo de la misma sede no hereda las opciones
        otro = db.insertar_grupo(1, 1, 1, 1, self.u, "NUEVO")
        s = db.datos_sugeridos_cuaderno(otro, self.u)
        self.assertEqual((s["con_asistencia"], s["con_proyecto"]), (1, 0))


class TestInstrumentos(BaseCuaderno):
    """Lista de cotejo y escala estimativa: la nota sale de los criterios."""

    def usar(self, tipo, *textos, ev=None):
        ev = ev or self.ev1
        db.guardar_criterios(ev, tipo, "2026-07-16", "Saber", [(None, t) for t in textos])
        return [i for i, _ in db.obtener_instrumentos(self.g)[ev]["criterios"]]

    def nota(self, i=0, ev=None):
        return db.obtener_calificaciones(self.g).get((ev or self.ev1, self.ests[i]))

    def marcar(self, criterios, valores, i=0, ev=None):
        return db.guardar_marcas(ev or self.ev1, {(c, self.ests[i]): v for c, v in zip(criterios, valores)})

    def test_calculo(self):
        self.assertEqual(ins.nota(ins.COTEJO, [1, 0, 1, 1, 0], 25), 15)      # Igual que el formato de INATEC
        self.assertEqual(ins.nota(ins.ESCALA, [8, 8, 8, 8, 10], 50), 42)     # 5 criterios y 50 puntos: es la suma
        self.assertEqual(ins.nota(ins.ESCALA, [10, 5], 30), 22.5)
        self.assertEqual(ins.nota(ins.COTEJO, [1, 1, 0], 10), 6.67)
        self.assertIsNone(ins.nota(ins.COTEJO, [1, None], 10))
        self.assertIsNone(ins.nota(ins.COTEJO, [], 10))
        self.assertEqual([ins.NIVELES[ins.nivel(v)][0] for v in range(10, 0, -1)],
                         ["E", "MB", "MB", "MB", "B", "B", "B", "B", "B", "D"])

    def test_la_nota_se_calcula_y_queda_pendiente_si_falta_un_criterio(self):
        c = self.usar(ins.COTEJO, "A", "B", "C", "D")
        self.assertEqual(self.nota(), 35)  # Escribir criterios no toca las notas que ya había
        self.assertTrue(self.marcar(c, [1, 1, 1, 0]))
        self.assertEqual((self.nota(), self.nota(1)), (30, 35))
        self.marcar(c[3:], [None])
        self.assertIsNone(self.nota())
        self.marcar(c, [None] * 4)
        self.assertIsNone(self.nota())

    def test_valores_no_validos_no_guardan_nada(self):
        c = self.usar(ins.COTEJO, "A", "B")
        self.assertFalse(self.marcar(c, [1, 2]))
        self.assertFalse(db.guardar_marcas(self.ev2, {(c[0], self.ests[0]): 1}))  # Criterio de otra evaluación
        self.assertEqual(db.obtener_instrumentos(self.g)[self.ev1]["marcas"], {})
        e = self.usar(ins.ESCALA, "A", ev=self.ev2)
        self.assertFalse(self.marcar(e, [0], ev=self.ev2))
        self.assertFalse(self.marcar(e, [11], ev=self.ev2))

    def test_cambiar_puntos_o_criterios_recalcula(self):
        c = self.usar(ins.COTEJO, "A", "B")
        self.marcar(c, [1, 0])
        db.guardar_evaluacion(self.u1, "Reto 1", 30, self.ev1)
        self.assertEqual((self.nota(), self.nota(1)), (15, 35))
        db.guardar_criterios(self.ev1, ins.COTEJO, None, None, [(c[0], "A corregido")])
        self.assertEqual(self.nota(), 30)
        db.guardar_criterios(self.ev1, ins.COTEJO, None, None, [(c[0], "A corregido"), (None, "Nuevo")])
        self.assertIsNone(self.nota())
        db.guardar_criterios(self.ev1, ins.ESCALA, None, None, [(c[0], "A corregido")])
        self.assertEqual(db.obtener_instrumentos(self.g)[self.ev1]["marcas"], {})

    def test_volver_a_mano_conserva_las_notas(self):
        self.marcar(self.usar(ins.COTEJO, "A", "B"), [1, 0])
        db.quitar_criterios(self.ev1)
        self.assertEqual((self.nota(), db.obtener_instrumentos(self.g)), (20, {}))

    def test_copiar_grupo_lleva_los_criterios_sin_lo_marcado(self):
        self.marcar(self.usar(ins.ESCALA, "A", "B"), [10, 9])
        n = db.copiar_grupo(self.g, 1, 1, "OTRO", "", "2026-10-06", "2026-11-19", "Martes", {}, True, self.u)
        copia, = db.obtener_instrumentos(n).values()
        self.assertEqual((copia["tipo"], copia["saberes"], [t for _, t in copia["criterios"]], copia["marcas"], copia["fecha"]),
                         (ins.ESCALA, "Saber", ["A", "B"], {}, None))
        self.assertEqual(self.nota(), 38)

    def test_eliminar_la_evaluacion_elimina_sus_criterios(self):
        self.marcar(self.usar(ins.COTEJO, "A"), [1])
        db.eliminar_evaluacion(self.ev1)
        conn = db.obtener_conexion()
        self.assertEqual([conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                          for t in ("CriteriosEvaluacion", "MarcasCriterio")], [0, 0])
        conn.close()

    def test_hojas_del_excel(self):
        import re
        import xml.dom.minidom
        c = self.usar(ins.COTEJO, "Usa <etiquetas> & comillas", "B")
        e = self.usar(ins.ESCALA, *(f"Criterio {k}" for k in range(10)), ev=self.ev2)
        self.marcar(c, [1, 0])
        self.marcar(e, [10, 9, 8, 7, 6, 5, 4, 3, 2, 1], ev=self.ev2)
        ruta = os.path.join(self.dir, "ins.xlsx")
        generador.generar(db.obtener_datos_cuaderno(self.g), ruta)
        lb = Libro(ruta)
        self.assertNotIn("Proyecto Evaluación UD1", lb.rutas)  # Una opción no trae la otra
        self.assertEqual((lb.texto("UD1-ACT1", "C2"), lb.texto("UD2-ACT1", "C2")), ("LISTA DE COTEJO", "ESCALA ESTIMATIVA"))
        detalle = lb.hoja("Calificaciones Detalle").to_xml()
        self.assertEqual(re.findall(r"<f>('UD[^<]*)</f>", detalle), ["'UD1-ACT1'!I18", "'UD2-ACT1'!AQ18"])
        fila = lb.hoja("UD2-ACT1").filas[18]["celdas"]
        self.assertEqual([k for k in range(3, 43) if "<v>" in fila[k]],  # E, MB, MB, MB, B…, D
                         [3 + 4 * k + j for k, j in enumerate((0, 1, 1, 1, 2, 2, 2, 2, 2, 3))])
        with zipfile.ZipFile(ruta) as z:
            for n in z.namelist():
                if n.endswith((".xml", ".rels")):
                    xml.dom.minidom.parseString(z.read(n))


class TestPorcentajes(BaseCuaderno):
    """Unidades con porcentaje y logo del centro: opcionales, y sin ellos nada cambia."""

    def activar(self, p1, p2):
        db.guardar_cuaderno(self.g, {"con_ponderacion": 1}, self.u)
        u1, u2 = (u[0] for u in db.obtener_unidades(self.g))
        db.guardar_pesos({u1: p1, u2: p2})

    def generar(self):
        ruta = os.path.join(self.dir, "pesos.xlsx")
        generador.generar(db.obtener_datos_cuaderno(self.g), ruta)
        return ruta

    def test_apagado_de_fabrica(self):
        d = db.obtener_datos_cuaderno(self.g)
        self.assertEqual((d["con_ponderacion"], d["logo_innovacion"], d["unidades"][0]["peso"]), (0, 0, None))

    def test_sin_porcentajes_completos_no_se_genera(self):
        self.activar(40, None)
        self.assertTrue(any("porcentajes" in t for t in generador.revisar(db.obtener_datos_cuaderno(self.g))[0]))
        self.activar(40, 60)
        self.assertEqual(generador.revisar(db.obtener_datos_cuaderno(self.g))[0], [])

    def test_reprobar_una_unidad(self):
        antes = db.obtener_datos_cuaderno(self.g)
        self.assertTrue(generador.aprueba(antes, self.ests[0]))
        self.activar(40, 60)
        db.guardar_calificacion(self.ev1, self.ests[0], 20)   # 50 en la unidad I
        db.guardar_calificacion(self.ev2, self.ests[0], 60)   # 100 en la unidad II
        d = db.obtener_datos_cuaderno(self.g)
        self.assertEqual((generador.nota_final(d, self.ests[0]), generador.aprueba(d, self.ests[0])), (80, False))

    def test_avisa_si_una_unidad_no_llega_a_cien(self):
        self.activar(40, 60)
        db.guardar_evaluacion(db.obtener_unidades(self.g)[0][0], "Reto 1", 90, self.ev1)
        textos = [p["texto"] for p in generador.pendientes(db.obtener_datos_cuaderno(self.g))]
        self.assertIn("Las evaluaciones de la unidad I suman 90 puntos (se esperan 100).", textos)

    def test_hojas_del_excel(self):
        self.activar(40, 60)
        lb = Libro(self.generar())
        self.assertEqual((lb.texto("Calificaciones Detalle", "I2"), lb.texto("Calificaciones Detalle", "M2")),
                         ("Nota Unidad I (vale 40 %)", "Estado"))
        detalle, modulo = lb.hoja("Calificaciones Detalle").to_xml(), lb.hoja("Calif. por Módulo").to_xml()
        self.assertIn("ROUND(SUM(H3:H3)/40*100,2)", detalle)
        self.assertIn("ROUND(ROUND(N(I3)*40/100+N(K3)*60/100,4),0)", detalle)
        self.assertIn("'Calificaciones Detalle'!I3*F$13", modulo)

    def test_copiar_grupo_lleva_los_porcentajes(self):
        self.activar(40, 60)
        n = db.copiar_grupo(self.g, 1, 1, "OTRO", "", "2026-10-06", "2026-11-19", "Martes", {}, True, self.u)
        self.assertEqual((list(db.obtener_pesos(n).values()), db.obtener_cuaderno(n)["con_ponderacion"]), ([40, 60], 1))

    def test_el_logo_del_centro_solo_donde_se_activa(self):
        def logos():
            with zipfile.ZipFile(self.generar()) as z:
                return sum("media/" in n for n in z.namelist()), \
                    z.read(Libro(self.generar())._dibujo("Asistencia")).decode().count("r:embed")
        self.assertEqual(logos(), (5, 2))
        self.assertEqual(Libro(self.generar()).texto("Asistencia", "A2"), "INATEC - CI NICARAGUA")
        db.actualizar_centro(1, "CI Nicaragua", "INATEC", self.u, 1, 1)
        self.assertEqual(logos(), (6, 3))
        self.assertIn("FRANCISCO EL CHELE MORENO", Libro(self.generar()).texto("Asistencia", "A2"))


class TestReglasDeLaGuia(BaseCuaderno):
    """Reforzamiento, «Competencia en desarrollo» y 30 % de ausencias."""
    generar = TestPorcentajes.generar

    def test_reforzamiento(self):
        a = self.ests[0]
        db.guardar_calificacion(self.ev1, a, 10)
        self.assertFalse(db.guardar_reforzamiento(self.ev1, a, 10, 500))
        self.assertTrue(db.guardar_reforzamiento(self.ev1, a, 10, 25))
        self.assertTrue(db.guardar_reforzamiento(self.ev1, a, 25, 30))
        d = db.obtener_datos_cuaderno(self.g)
        self.assertEqual((d["notas"][self.ev1, a], d["reforzados"]), (30, {(self.ev1, a): 10}))
        lb = Libro(self.generar())
        self.assertTrue(lb.texto("Calificaciones Detalle", "I2").startswith("Reforzamiento de "))
        xml = lb.hoja("Calificaciones Detalle").to_xml()
        self.assertRegex(xml, r'<c r="H3"[^>]*><v>10(\.0)?</v>')
        self.assertRegex(xml, r'<c r="I3"[^>]*><v>30(\.0)?</v>')
        self.assertIn('IF(COUNT(H3:I3)=0,"",SUM(IF(I3="",H3,I3)))', xml.replace("&quot;", '"'))
        db.quitar_reforzamiento(self.ev1, a)
        self.assertEqual(db.obtener_calificaciones(self.g)[self.ev1, a], 25)
        db.guardar_calificacion(self.ev1, a, None)
        self.assertEqual(db.obtener_reforzamientos(self.g), {})

    def test_competencia_en_desarrollo(self):
        self.assertNotIn("Competencia en desarrollo", Libro(self.generar()).hoja("Calif. por Módulo").to_xml())
        db.guardar_cuaderno(self.g, {"con_cualitativa": 1}, self.u)
        xml = Libro(self.generar()).hoja("Calif. por Módulo").to_xml().replace("&quot;", '"').replace("&gt;", ">")
        self.assertIn('IF(COUNT(F15:K15)=0,"",IF(AND(SUM(F15:K15)>=60),SUM(F15:K15),"Competencia en desarrollo"))', xml)

    def test_ausencias(self):
        self.assertFalse(notas.demasiadas_ausencias(2, 4))   # Muy pocas clases para juzgar
        self.assertTrue(notas.demasiadas_ausencias(3, 10))
        self.assertFalse(notas.demasiadas_ausencias(2, 10))
        d = db.obtener_datos_cuaderno(self.g)
        a = self.ests[0]
        d["sesiones"] = [{"fecha": date(2026, 10, i + 6), "estados": {a: m}} for i, m in enumerate("PPJEA")]
        self.assertTrue(any("30 % o más de ausencias" in p["texto"] for p in generador.pendientes(d)))
        self.assertEqual(generador.revisar(d)[0], [])        # Avisa, pero deja generar


class TestExcelGenerado(BaseCuaderno):
    def setUp(self):
        super().setUp()
        self.ruta = os.path.join(self.dir, "cuaderno.xlsx")
        generador.generar(db.obtener_datos_cuaderno(self.g), self.ruta)
        self.lb = Libro(self.ruta)

    def texto(self, hoja, celda):
        return self.lb.texto(hoja, celda)

    def formula(self, hoja, celda):
        import re
        xml = self.lb.hoja(hoja)._celda_xml(celda) or ""
        m = re.search(r"<f>(.*?)</f>", xml)
        return m.group(1) if m else None

    def test_es_un_xlsx_valido_y_sin_datos_de_la_plantilla(self):
        with zipfile.ZipFile(self.ruta) as z:
            self.assertIsNone(z.testzip())
            self.assertNotIn("xl/calcChain.xml", z.namelist())
            self.assertIn('fullCalcOnLoad="1"', z.read("xl/workbook.xml").decode())
            self.assertNotIn("absPath", z.read("xl/workbook.xml").decode())

    def test_portada(self):
        self.assertEqual(self.texto("Portada", "C9"), "CCA-TEST")
        self.assertEqual(self.texto("Portada", "C13"), "Rafael Meza")
        self.assertEqual(self.formula("Portada", "F9"), f"Asistencia!H{10 + self.N_EST + 2}")

    def test_asistencia_crece_con_estudiantes_y_sesiones(self):
        fila_ultimo = 10 + self.N_EST
        self.assertEqual(self.texto("Asistencia", f"E{fila_ultimo}"), f"NOMBRE{self.N_EST:02d} APELLIDO{self.N_EST:02d}")
        self.assertEqual(self.texto("Asistencia", f"L{fila_ultimo}"), "Retirado")
        self.assertEqual(self.texto("Asistencia", "B11"), "ID0001")
        ultima_col = "AJ"  # W + 13 = 14 sesiones
        self.assertIn(self.texto("Asistencia", f"{ultima_col}11"), ("✅", "❌"))
        self.assertIn(f"{ultima_col}11:{ultima_col}{fila_ultimo}",
                      self.formula("Asistencia", f"{ultima_col}{fila_ultimo + 2}"))

    def test_calificaciones_y_estadisticas(self):
        self.assertEqual(self.texto("Calificaciones Detalle", "H1"), "Unidad I")
        self.assertEqual(self.texto("Calificaciones Detalle", "H2"), "Reto 1 (40 Puntos)")
        self.assertEqual(self.texto("Calificaciones Detalle", "J2"), "Proyecto (60 Puntos)")
        self.assertEqual(self.formula("Calificaciones Detalle", "L3"), 'IF(COUNT(I3,K3)=0,"",SUM(I3,K3))')
        fila_stats = 14 + self.N_EST + 2 + 2  # título + encabezado
        self.assertEqual(self.texto("Calif. por Módulo", f"A{fila_stats}"), "Matrícula Inicial")
        self.assertEqual(self.formula("Informe Memoria", "B14"), f"'Calif. por Módulo'!C{fila_stats}")
        self.assertEqual(self.formula("Valoración del Curso", "G25"), f"'Calif. por Módulo'!J{fila_stats}")

    def parte(self, hoja):
        with zipfile.ZipFile(self.ruta) as z:
            return z.read(self.lb.rutas[hoja]).decode("utf-8")

    def test_diseno_deja_un_archivo_que_excel_acepta(self):
        import re
        import xml.dom.minidom
        with zipfile.ZipFile(self.ruta) as z:
            for n in z.namelist():
                if n.endswith((".xml", ".rels")):
                    xml.dom.minidom.parseString(z.read(n))
            estilos = z.read("xl/styles.xml").decode("utf-8")
            libro = z.read("xl/workbook.xml").decode("utf-8")
        for tabla, elemento in (("fonts", "font"), ("fills", "fill"), ("cellXfs", "xf"), ("numFmts", "numFmt")):
            bloque = re.search(rf"<{tabla} [^>]*>.*?</{tabla}>", estilos, re.S).group(0)
            self.assertEqual(int(re.search(r'count="(\d+)"', bloque).group(1)),
                             len(re.findall(rf"<{elemento}[ >/]", bloque)), tabla)
        self.assertNotIn("activeTab", libro)
        # Excel repara (o rechaza) la hoja si los bloques no van en este orden
        orden = ["sheetPr", "dimension", "sheetViews", "sheetFormatPr", "cols", "sheetData", "mergeCells", "phoneticPr",
                 "conditionalFormatting", "dataValidations", "printOptions", "pageMargins", "pageSetup", "headerFooter",
                 "rowBreaks", "drawing", "extLst"]
        for hoja in ("Portada", "Plan Calendario", "Asistencia", "Calificaciones Detalle", "Calif. por Módulo",
                     "Informe Memoria", "Valoración del Curso"):
            x = self.parte(hoja)
            pos = [x.index(m.group(0)) for o in orden if (m := re.search(rf"<{o}[ >/]", x))]
            self.assertEqual(pos, sorted(pos), hoja)
            self.assertIn('horizontalCentered="1"', x)

    def test_color_de_la_nota_llega_a_todos_y_usa_la_nota_minima(self):
        datos = db.obtener_datos_cuaderno(self.g)
        x = self.parte("Calif. por Módulo")
        self.assertIn(f'sqref="L15:L{14 + self.N_EST}"', x)
        self.assertIn(f"L15&gt;={datos['nota_minima']:g}", x)  # Quien saca justo la mínima aprueba

    def test_plan_muestra_el_modulo_y_no_la_carrera(self):
        self.assertEqual(self.formula("Plan Calendario", "C7"), "Portada!C8")

    def test_puntaje_elegido_resaltado(self):
        h = self.lb.hoja("Valoración del Curso")
        self.assertNotEqual(h.estilo("L13"), h.estilo("M13"))
        self.assertEqual(h.estilo("M13"), h.estilo("K13"))

    def test_alto_crece_con_el_texto(self):
        from cuaderno.estilo import alto_texto
        self.assertEqual(alto_texto("", 40, 10, 30), 30)
        self.assertGreater(alto_texto("palabra " * 60, 40, 10), alto_texto("palabra " * 20, 40, 10))

    def test_valoracion(self):
        self.assertEqual(self.texto("Valoración del Curso", "J8"), "X")   # Sí
        self.assertEqual(self.texto("Valoración del Curso", "L9"), "X")   # No
        self.assertEqual(self.texto("Valoración del Curso", "L13"), "(9)")


if __name__ == "__main__":
    unittest.main()
