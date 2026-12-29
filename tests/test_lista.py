"""Pruebas de la importación de estudiantes desde Excel (datos ficticios)."""
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from xml.sax.saxutils import escape

_TMP = tempfile.mkdtemp(prefix="spae_tests_lista_")
os.environ["XDG_DATA_HOME"] = os.environ["APPDATA"] = _TMP  # Linux y Windows
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database as db  # noqa: E402
from cuaderno import generador, lista  # noqa: E402
from cuaderno.xlsx import num_a_col  # noqa: E402

M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def crear_xlsx(ruta, filas):
    """Excel mínimo de una hoja. filas: {número: [valores]}; los números se escriben como números."""
    def celda(c, n, v):
        r = f"{num_a_col(c)}{n}"
        if isinstance(v, (int, float)):
            return f'<c r="{r}"><v>{v}</v></c>'
        return f'<c r="{r}" t="inlineStr"><is><t>{escape(v)}</t></is></c>'
    datos = "".join(f'<row r="{n}">' + "".join(celda(c, n, v) for c, v in enumerate(vs, 1) if v != "") + "</row>"
                    for n, vs in filas.items())
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{M}" xmlns:r="{R}"><sheets>'
                                      '<sheet name="Asistencia" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId1" '
                                                 'Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{M}"><sheetData>{datos}</sheetData></worksheet>')
    return ruta


REPORTE = {
    1: ["REPORTE GENERAL DE ASISTENCIA"], 2: ["Curso:", "Curso Demo"], 3: ["Código:", "CCA-0001-01-2026"],
    7: ["Generado:", "23/01/2026 10:21"],
    9: ["N°", "Nombre completo", "Cédula", "Teléfono", "Sexo", "Estado estudiante", "18/12", "13/01", "Presentes"],
    10: ["1", "ANA MARIA PEREZ LOPEZ", "001-010190-0001A", "88880001", "F", "Activa", "P", "A", 1],
    11: ["2", "LUIS GOMEZ RUIZ", "001-010190-0002B", 88880002, "M", "Baja", "A", "A", 0],
    12: ["3", "JOSE DE LA CRUZ SOTO MORA", "001-0101-0003C", "", "M", "Activa", "P", "P", 2],
    14: ["P = Presente, A = Ausente."],
}


class TestLeerLista(unittest.TestCase):
    def leer(self, filas):
        return lista.leer(crear_xlsx(os.path.join(tempfile.mkdtemp(dir=_TMP), "l.xlsx"), filas), date(2026, 6, 1))

    def test_reporte_de_inatec(self):
        r = self.leer(REPORTE)
        self.assertEqual(r["codigo"], "CCA-0001-01-2026")
        self.assertEqual(r["fechas"], [date(2025, 12, 18), date(2026, 1, 13)])  # el año sale de «Generado»
        ana, luis, jose = r["estudiantes"]
        self.assertEqual((ana["nombres"], ana["apellidos"], ana["cedula"]), ("ANA MARIA", "PEREZ LOPEZ", "0010101900001A"))
        self.assertEqual((ana["sexo"], ana["activo"], ana["marcas"][date(2026, 1, 13)]), ("F", True, "A"))
        self.assertEqual((luis["telefono"], luis["activo"]), ("88880002", False))
        self.assertEqual((jose["cedula"], jose["cedula_original"]), ("", "001-0101-0003C"))  # mal escrita

    def test_separar_nombre(self):
        for completo, esperado in {
                "ANA PEREZ": ("ANA", "PEREZ"), "ANA PEREZ LOPEZ": ("ANA", "PEREZ LOPEZ"),
                "MARIA DE LOS ANGELES PEREZ LOPEZ": ("MARIA DE LOS ANGELES", "PEREZ LOPEZ"),
                "Jose Luis De La Cruz Mora": ("JOSE LUIS", "DE LA CRUZ MORA"), "ANA": ("ANA", "")}.items():
            self.assertEqual(lista.separar_nombre(completo), esperado)

    def test_columnas_separadas_en_otro_orden(self):
        r = self.leer({1: ["Cédula", "Apellidos", "Nombres", "Género"], 2: ["0010101900001A", "Pérez", "Ana", "M"],
                       3: ["0010101900002B", "Ruiz", "Luis", "H"]})
        self.assertEqual([(e["nombres"], e["apellidos"], e["sexo"]) for e in r["estudiantes"]],
                         [("ANA", "PÉREZ", "F"), ("LUIS", "RUIZ", "M")])  # M/H: mujer y hombre
        self.assertEqual(r["fechas"], [])

    def test_archivos_que_no_sirven(self):
        ruta = os.path.join(_TMP, "malo.xlsx")
        with open(ruta, "w") as f:
            f.write("no es un excel")
        with self.assertRaises(lista.ListaInvalida):
            lista.leer(ruta)
        with self.assertRaises(lista.ListaInvalida):
            self.leer({1: ["Producto", "Precio"], 2: ["Pan", 5]})


class TestImportar(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=_TMP)
        db.DB_NAME = os.path.join(self.dir, "test.db")
        db.PBKDF2_ITERACIONES = 1_000
        db.inicializar_db()
        self.u = db.crear_usuario_inicial("profe", "Clave#2026x", None, "Docente", "Demo")
        db.insertar_centro("CI", "INATEC", self.u, genera_cuaderno=1)
        db.insertar_anio("2026", self.u)
        db.insertar_asignatura("Curso", "C1", self.u)
        db.insertar_turno("Nocturno", "18:00", "20:00", self.u)
        self.g = db.insertar_grupo(1, 1, 1, 1, self.u)
        self.lista = lista.leer(crear_xlsx(os.path.join(self.dir, "l.xlsx"), REPORTE), date(2026, 6, 1))
        self.validos = [e for e in self.lista["estudiantes"] if e["cedula"]]

    def test_importa_estudiantes_y_asistencia(self):
        r = db.importar_estudiantes(self.g, self.validos, self.lista["fechas"], self.u)
        self.assertEqual(r, {"inscritos": 2, "nuevos": 2, "retirados": 1, "sesiones": 2})
        res = generador.resumen(db.obtener_datos_cuaderno(self.g))
        self.assertEqual((res["matricula_inicial"]["total"], res["matricula_final"]["total"]), (2, 1))
        self.assertEqual((res["asistencia_real"], res["asistencia_esperada"]), (1, 4))
        # Repetir la importación no duplica ni cambia nada
        r = db.importar_estudiantes(self.g, self.validos, self.lista["fechas"], self.u)
        self.assertEqual(r, {"inscritos": 0, "nuevos": 0, "retirados": 0, "sesiones": 0})

    def test_no_pisa_datos_existentes(self):
        est = db.insertar_estudiante("0010101900001A", "Ana", "Pérez", "", "Managua", "77770000", self.u)
        db.inscribir_estudiante(self.g, est)
        db.registrar_asistencia(self.g, "2026-01-13", "", self.u, [(est, "P", "")])
        db.importar_estudiantes(self.g, self.validos, self.lista["fechas"], self.u)
        fila = next(r for r in db.obtener_estudiantes_de_grupo(self.g) if r[1] == est)
        self.assertEqual((fila[3], fila[4], fila[5]), ("Ana", "Pérez", "77770000"))
        self.assertEqual(db.obtener_datos_cuaderno(self.g)["estudiantes"][1]["sexo"], "F")  # faltaba: se completa
        self.assertEqual([d[5] for d in db.obtener_detalle_sesion(db.obtener_sesion(self.g, "2026-01-13")[0])], ["P"])

    def test_si_falla_no_guarda_nada(self):
        malo = dict(self.validos[1], nombres=None)
        with self.assertRaises(db.sqlite3.IntegrityError):
            db.importar_estudiantes(self.g, [self.validos[0], malo], [], self.u)
        self.assertEqual(len(db.obtener_todos_estudiantes()), 0)

    def test_lee_un_cuaderno_docente(self):
        db.importar_estudiantes(self.g, [dict(e, carnet=f"ID{i}") for i, e in enumerate(self.validos)],
                                self.lista["fechas"], self.u)
        db.guardar_unidad(self.g, 1, "U1")
        db.guardar_cuaderno(self.g, dict(centro_tecnologico="C", nivel_formacion="E", carrera_curso="C",
                                         modulo_formativo="M", codigo_grupo="CCA-1", carga_horaria=30,
                                         fecha_inicio="2025-12-18", fecha_fin="2026-01-13", docente="D"), self.u)
        ruta = os.path.join(self.dir, "c.xlsx")
        generador.generar(db.obtener_datos_cuaderno(self.g), ruta)
        r = lista.leer(ruta)
        self.assertEqual({(e["cedula"], e["activo"], e["carnet"]) for e in r["estudiantes"]},
                         {("0010101900001A", True, "ID0"), ("0010101900002B", False, "ID1")})
        self.assertEqual(r["fechas"], self.lista["fechas"])


if __name__ == "__main__":
    unittest.main()
