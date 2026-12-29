"""Pruebas del reporte de asistencia en Excel (datos ficticios, sin base de datos)."""
import os
import re
import sys
import tempfile
import unittest
import xml.dom.minidom
import zipfile
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cuaderno import reporte  # noqa: E402


def grupo(marcas, retirados=()):
    """marcas: un texto por estudiante con una letra por clase; el punto es un día sin marca."""
    ests = [{"id": i, "nombre": f"Estudiante {i} <&>", "sexo": "F", "activo": i not in retirados, "carnet": f"C{i}"}
            for i in range(len(marcas))]
    n = len(marcas[0]) if marcas else 0
    return {"estudiantes": ests, "modulo_formativo": "=Curso & más", "codigo_grupo": "G-1", "notas": {}, "unidades": [],
            "sesiones": [{"fecha": date(2026, 3, 2) + timedelta(days=k),
                          "estados": {i: m[k] for i, m in enumerate(marcas) if m[k] != "."}} for k in range(n)]}


class TestReporte(unittest.TestCase):
    def generar(self, datos):
        with tempfile.TemporaryDirectory() as d:
            ruta = reporte.generar(datos, os.path.join(d, "r.xlsx"), date(2026, 4, 1))
            with zipfile.ZipFile(ruta) as z:
                partes = {n: z.read(n).decode("utf-8") for n in z.namelist()}
        for x in partes.values():
            xml.dom.minidom.parseString(x.encode("utf-8"))
        return partes["xl/worksheets/sheet1.xml"], partes["xl/worksheets/sheet2.xml"], partes["xl/styles.xml"]

    @staticmethod
    def valor(hoja, ref):
        celda = re.search(rf'<c r="{ref}"[^>]*?(?:/>|>(.*?)</c>)', hoja).group(1) or ""
        v = re.search(r"<v>(.*?)</v>|<t[^>]*>(.*?)</t>", celda)
        return v and (v.group(1) or v.group(2))

    def test_porcentajes_y_situacion(self):
        marcas = ["PPPPPPPPPP", "PPPPPPPAAA", "PPPPPPEEJ.", "TTPPPPPPAA", "PAAAAAAAAA"]
        r, c, _ = self.generar(grupo(marcas, retirados=[4]))
        self.assertEqual([self.valor(r, f"K{f}") for f in range(13, 18)],
                         [reporte.BIEN, reporte.RIESGO, reporte.BAJO, reporte.BIEN, reporte.RETIRADO])
        self.assertEqual([float(self.valor(r, f"I{f}")) for f in range(13, 18)], [1, .7, .6, .8, .1])
        self.assertEqual(float(self.valor(r, "A9")), 32 / 50)  # El retirado también cuenta
        self.assertEqual((self.valor(r, "E9"), self.valor(r, "H9")), ("4", "1"))
        self.assertEqual([self.valor(r, f"J{f}") for f in range(13, 18)], ["0", "3", "0", "2", "0"])
        self.assertEqual((self.valor(c, "E11"), self.valor(c, "N11"), self.valor(c, "N12")), ("5", "1", "4"))

    def test_limites_de_la_situacion(self):
        self.assertEqual(reporte.situacion(14 / 20, .7), reporte.RIESGO)
        self.assertEqual(reporte.situacion(15 / 20, .7), reporte.BIEN)
        self.assertEqual(reporte.situacion(13 / 20, .7), reporte.BAJO)

    def test_formulas_abarcan_todas_las_clases(self):
        r, c, _ = self.generar(grupo(["P" * 40, "A" * 40]))
        self.assertIn("COUNTIF('Por clase'!$E7:$AR7,\"P\")", r)
        self.assertIn('fitToWidth="2"', c)
        self.assertIn('r="AR5"', c)

    def test_textos_no_se_vuelven_formulas(self):
        r, _, _ = self.generar(grupo(["P"]))
        self.assertEqual(self.valor(r, "A2"), "=Curso &amp; más")

    def test_estilos_existen(self):
        r, c, estilos = self.generar(grupo(["PTAEJ"]))
        total = int(re.search(r'<cellXfs count="(\d+)"', estilos).group(1))
        self.assertLess(max(int(s) for s in re.findall(r' s="(\d+)"', r + c)), total)
        dxfs = int(re.search(r'<dxfs count="(\d+)"', estilos).group(1))
        self.assertLess(max(int(s) for s in re.findall(r'dxfId="(\d+)"', r + c)), dxfs)

    def test_sin_datos_lo_explica(self):
        with self.assertRaisesRegex(ValueError, "estudiantes"):
            reporte.generar(grupo([]), "no_se_crea.xlsx")
        with self.assertRaisesRegex(ValueError, "clases"):
            reporte.generar(grupo([""]), "no_se_crea.xlsx")
        self.assertFalse(os.path.exists("no_se_crea.xlsx"))


if __name__ == "__main__":
    unittest.main()
