"""
Reporte de asistencia de un grupo en Excel, para cualquier sede (no es un formato oficial).

Usa los datos de database.obtener_datos_cuaderno. Los totales son fórmulas: si se corrige una marca en la hoja
«Por clase» o se cambia el mínimo, el resumen se recalcula. Las reglas son las del Cuaderno Docente: la tardía
cuenta como asistencia, y un día sin marca, como inasistencia.
"""
import math
import re
import zipfile
from datetime import date
from xml.sax.saxutils import escape

from cuaderno.estilo import LETRA
from cuaderno.fechas import DIAS
from cuaderno.generador import AUSENTE, PRESENTE, resumen
from cuaderno.minimos import FALTAS_SEGUIDAS, MARGEN, MINIMOS
from cuaderno.xlsx import fecha_a_serial, num_a_col

MARCAS = {  # código: (nombre, color de la letra, fondo), con los colores de Pasar lista
    "P": ("Presente", "1E8449", "EAFAF1"), "T": ("Tardía", "B9770E", "FDEBD0"), "A": ("Ausente", "C0392B", "FADBD8"),
    "E": ("Excusa", "7D3C98", "EBDEF0"), "J": ("Justificada", "2471A3", "D6EAF8")}
BAJO, RIESGO, BIEN, RETIRADO = "Bajo el mínimo", "En riesgo", "Bien", "Retirado"
SITUACIONES = {BAJO: MARCAS["A"][1:], RIESGO: MARCAS["T"][1:], BIEN: MARCAS["P"][1:], RETIRADO: ("7F8C8D", "ECEFF1")}
AZUL, TINTA, GRIS, LINEA, CLARO = "1F6FA8", "1E272E", "57636C", "D5DBE1", "EAF2F8"
CLASES_POR_PAGINA = 32
RESUMEN, POR_CLASE = "Resumen", "Por clase"
F_RES, F_CLASE = 13, 6  # Primera fila de estudiantes en cada hoja
C_CLASE = 5             # Primera columna de clases (E)


def situacion(valor, minimo, activo=True):
    if not activo:
        return RETIRADO
    valor = round(valor, 6)
    return BAJO if valor < minimo else RIESGO if valor < round(minimo + MARGEN, 6) else BIEN


class _Estilos:
    """Reúne los estilos usados y entrega el índice de cada uno."""

    def __init__(self):
        self.fuentes, self.fondos, self.bordes, self.xfs, self.dxfs = [], [], [], [], []
        self.formatos = {}
        self._indice(self.fondos, '<fill><patternFill patternType="none"/></fill>')
        self._indice(self.fondos, '<fill><patternFill patternType="gray125"/></fill>')
        self()

    @staticmethod
    def _indice(lista, x):
        if x not in lista:
            lista.append(x)
        return lista.index(x)

    def __call__(self, tam=10, negrita=False, color=TINTA, fondo=None, borde=False, h="left", formato=None, ajustar=False):
        fuente = self._indice(self.fuentes, f'<font>{"<b/>" if negrita else ""}<sz val="{tam}"/><color rgb="FF{color}"/>'
                                            f'<name val="{LETRA}"/><family val="2"/></font>')
        relleno = self._indice(self.fondos, f'<fill><patternFill patternType="solid"><fgColor rgb="FF{fondo}"/>'
                                            '<bgColor indexed="64"/></patternFill></fill>') if fondo else 0
        lados = "".join(f'<{x} style="thin"><color rgb="FF{LINEA}"/></{x}>' if borde else f"<{x}/>"
                        for x in ("left", "right", "top", "bottom"))
        linea = self._indice(self.bordes, f"<border>{lados}<diagonal/></border>")
        num = 0
        if formato:
            num = self.formatos.setdefault(formato, 164 + len(self.formatos))
        return self._indice(self.xfs, (
            f'<xf numFmtId="{num}" fontId="{fuente}" fillId="{relleno}" borderId="{linea}" xfId="0" applyNumberFormat="1" '
            f'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="{h}" vertical="center"'
            f'{" indent=" + chr(34) + "1" + chr(34) if h == "left" else ""}'
            f'{" wrapText=" + chr(34) + "1" + chr(34) if ajustar else ""}/></xf>'))

    def condicional(self, color, fondo):
        return self._indice(self.dxfs, f'<dxf><font><color rgb="FF{color}"/></font><fill><patternFill patternType="solid">'
                                       f'<fgColor rgb="FF{fondo}"/><bgColor rgb="FF{fondo}"/></patternFill></fill></dxf>')

    def xml(self):
        def bloque(nombre, partes):
            return f'<{nombre} count="{len(partes)}">{"".join(partes)}</{nombre}>'
        formatos = [f'<numFmt numFmtId="{i}" formatCode="{escape(f, {chr(34): "&quot;"})}"/>'
                    for f, i in self.formatos.items()]
        return (_XML + f'<styleSheet xmlns="{_NS}">' + (bloque("numFmts", formatos) if formatos else "")
                + bloque("fonts", self.fuentes) + bloque("fills", self.fondos) + bloque("borders", self.bordes)
                + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                + bloque("cellXfs", self.xfs)
                + '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                + bloque("dxfs", self.dxfs) + "</styleSheet>")


class _Hoja:
    def __init__(self):
        self.celdas, self.altos, self.uniones, self.condiciones = {}, {}, [], []

    def poner(self, fila, col, valor=None, estilo=0, formula=None):
        self.celdas.setdefault(fila, {})[col] = (valor, estilo, formula)

    def unir(self, fila, c1, c2, valor=None, estilo=0, formula=None, hasta=None):
        for f in range(fila, (hasta or fila) + 1):
            for c in range(c1, c2 + 1):
                self.poner(f, c, None, estilo)
        self.poner(fila, c1, valor, estilo, formula)
        self.uniones.append(f"{num_a_col(c1)}{fila}:{num_a_col(c2)}{hasta or fila}")

    def condicion(self, rango, regla):
        """regla: XML de cfRule con {p} donde va la prioridad."""
        self.condiciones.append(f'<conditionalFormatting sqref="{rango}">'
                                f'{regla.replace("{p}", str(len(self.condiciones) + 1))}</conditionalFormatting>')

    @staticmethod
    def _celda(ref, valor, estilo, formula):
        f = f"<f>{escape(formula)}</f>" if formula else ""
        if valor is None:
            return f'<c r="{ref}" s="{estilo}">{f}</c>' if f else f'<c r="{ref}" s="{estilo}"/>'
        if isinstance(valor, date):
            valor = fecha_a_serial(valor)
        if isinstance(valor, (int, float)):
            return f'<c r="{ref}" s="{estilo}">{f}<v>{valor!r}</v></c>'
        texto = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(valor)))
        if f:
            return f'<c r="{ref}" s="{estilo}" t="str">{f}<v>{texto}</v></c>'
        return f'<c r="{ref}" s="{estilo}" t="inlineStr"><is><t xml:space="preserve">{texto}</t></is></c>'

    def xml(self, anchos, congelar, horizontal, paginas, color, filtro=None, activa=False):
        col, fila = re.match(r"([A-Z]+)(\d+)", congelar).groups()
        x = sum((ord(c) - 64) * 26 ** i for i, c in enumerate(reversed(col))) - 1
        zona = "bottomRight" if x else "bottomLeft"
        filas = "".join(
            f'<row r="{f}"' + (f' ht="{self.altos[f]}" customHeight="1"' if f in self.altos else "") + ">"
            + "".join(self._celda(f"{num_a_col(c)}{f}", *v) for c, v in sorted(cs.items())) + "</row>"
            for f, cs in sorted(self.celdas.items()))
        return (_XML + f'<worksheet xmlns="{_NS}"><sheetPr><tabColor rgb="FF{color}"/><pageSetUpPr fitToPage="1"/></sheetPr>'
                f'<sheetViews><sheetView showGridLines="0"{" tabSelected=" + chr(34) + "1" + chr(34) if activa else ""} '
                f'workbookViewId="0"><pane {f"xSplit={chr(34)}{x}{chr(34)} " if x else ""}ySplit="{int(fila) - 1}" '
                f'topLeftCell="{congelar}" activePane="{zona}" state="frozen"/><selection pane="{zona}" '
                f'activeCell="{congelar}" sqref="{congelar}"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
                "<cols>" + "".join(f'<col min="{i}" max="{i}" width="{a}" customWidth="1"/>' for i, a in enumerate(anchos, 1))
                + f"</cols><sheetData>{filas}</sheetData>" + (f'<autoFilter ref="{filtro}"/>' if filtro else "")
                + f'<mergeCells count="{len(self.uniones)}">' + "".join(f'<mergeCell ref="{u}"/>' for u in self.uniones)
                + "</mergeCells>" + "".join(self.condiciones)
                + '<printOptions horizontalCentered="1"/><pageMargins left="0.4" right="0.4" top="0.5" bottom="0.6" '
                f'header="0.3" footer="0.3"/><pageSetup paperSize="1" orientation="{"landscape" if horizontal else "portrait"}" '
                f'fitToWidth="{paginas}" fitToHeight="0"/><headerFooter><oddFooter>&amp;L&amp;8Reporte de asistencia'
                "&amp;R&amp;8Página &amp;P de &amp;N</oddFooter></headerFooter></worksheet>")


def _faltas_al_final(datos, id_est):
    n = 0
    for s in reversed(datos["sesiones"]):
        if s["estados"].get(id_est) not in AUSENTE:
            break
        n += 1
    return n if n >= FALTAS_SEGUIDAS else 0


def _es_igual(texto, dxf):
    return f'<cfRule type="cellIs" dxfId="{dxf}" priority="{{p}}" operator="equal"><formula>"{texto}"</formula></cfRule>'


def _hoja_resumen(d, st, hoy):
    h, ests, n = _Hoja(), d["estudiantes"], len(d["sesiones"])
    ultima, minimo = F_RES + len(ests) - 1, MINIMOS["asistencia"]
    fin_clase, ult_clase = F_CLASE + len(ests) - 1, num_a_col(C_CLASE + n - 1)

    h.unir(1, 1, 11, "REPORTE DE ASISTENCIA", st(16, True, "FFFFFF", AZUL))
    curso = d.get("modulo_formativo") or d.get("carrera_curso") or ""
    h.unir(2, 1, 11, curso, st(12, True, "FFFFFF", AZUL, ajustar=True))
    fechas = [s["fecha"] for s in d["sesiones"]]
    datos = [(("Centro", d.get("centro_tecnologico")), ("Código de grupo", d.get("codigo_grupo"))),
             (("Docente", d.get("docente")), ("Turno", " · ".join(x for x in (d.get("turno"), d.get("horario")) if x))),
             (("Clases", f"Del {fechas[0]:%d/%m/%Y} al {fechas[-1]:%d/%m/%Y}"), ("Generado", f"{hoy:%d/%m/%Y}"))]
    for f, (izq, der) in enumerate(datos, 4):
        h.unir(f, 1, 2, izq[0], st(9, True, GRIS))
        h.unir(f, 3, 6, izq[1] or "—", st(10, ajustar=True))
        h.unir(f, 7, 8, der[0], st(9, True, GRIS))
        h.unir(f, 9, 11, der[1] or "—", st(10, ajustar=True))
        h.altos[f] = 28 if len(izq[1] or "") > 38 or len(der[1] or "") > 34 else 17

    r = resumen(d)
    cuenta = {e["id"]: {c: sum(s["estados"].get(e["id"]) == c for s in d["sesiones"]) for c in MARCAS} for e in ests}
    valor = {i: (c["P"] + c["T"]) / n for i, c in cuenta.items()}
    estado = {e["id"]: situacion(valor[e["id"]], minimo, e["activo"]) for e in ests}
    activos = r["matricula_final"]["total"]
    cajas = [(1, 2, "Asistencia del grupo", r["asistencia"], f"SUM(D{F_RES}:E{ultima})/({len(ests)}*C9)", "0.0%"),
             (3, 4, "Clases", n, f"COUNT('{POR_CLASE}'!E5:{ult_clase}5)", None),
             (5, 7, "Activos" if activos == len(ests) else f"Activos de {len(ests)} inscritos", activos,
              f'COUNTA(K{F_RES}:K{ultima})-COUNTIF(K{F_RES}:K{ultima},"{RETIRADO}")', None),
             (8, 9, "Bajo el mínimo", list(estado.values()).count(BAJO), f'COUNTIF(K{F_RES}:K{ultima},"{BAJO}")', None),
             (10, 11, "Mínimo (editable)", minimo, None, "0%")]
    for c1, c2, titulo, v, formula, formato in cajas:
        fondo = "FFF7DA" if formula is None else CLARO  # El mínimo es lo único que se escribe
        h.unir(8, c1, c2, titulo, st(9, True, GRIS, fondo, True, "center"))
        h.unir(9, c1, c2, v, st(18, True, AZUL, fondo, True, "center", formato), formula)
    h.altos.update({1: 28, 2: 32 if len(curso) > 75 else 21, 3: 8, 7: 8, 8: 18, 9: 32, 10: 8, 11: 18, 12: 30})
    h.condicion("H9", f'<cfRule type="cellIs" dxfId="{st.condicional(*SITUACIONES[BAJO])}" priority="{{p}}" '
                       'operator="greaterThan"><formula>0</formula></cfRule>')

    cab = st(9, True, "FFFFFF", AZUL, True, "center", ajustar=True)
    h.unir(11, 1, 11, "Asistencia por estudiante", st(11, True))
    for c, t in enumerate(["N.º", "Estudiante", "Carnet", *(m[0] for m in MARCAS.values()), "Asistencia",
                           "Faltas seguidas", "Situación"], 1):
        h.poner(12, c, t, cab)
    for k, e in enumerate(ests):
        f, i, cf = F_RES + k, e["id"], F_CLASE + k
        letra = TINTA if e["activo"] else "7F8C8D"
        centro = st(10, color=letra, borde=True, h="center")
        h.poner(f, 1, k + 1, centro)
        h.poner(f, 2, e["nombre"], st(10, color=letra, borde=True, ajustar=True))
        h.poner(f, 3, e.get("carnet") or "", st(9, color=letra, borde=True, h="center", ajustar=True))
        discreto = st(10, color=letra, borde=True, h="center", formato='0;-0;"–"')
        for c, m in enumerate(MARCAS, 4):
            h.poner(f, c, cuenta[i][m], discreto, f"COUNTIF('{POR_CLASE}'!$E{cf}:${ult_clase}{cf},\"{m}\")")
        h.poner(f, 9, valor[i], st(10, True, letra, borde=True, h="center", formato="0%"), f"(D{f}+E{f})/$C$9")
        h.poner(f, 10, _faltas_al_final(d, i) if e["activo"] else 0, discreto)
        h.poner(f, 11, estado[i], st(10, True, borde=True, h="center"), None if not e["activo"] else
                f'IF(ROUND(I{f},6)<$J$9,"{BAJO}",IF(ROUND(I{f},6)<ROUND($J$9+{MARGEN},6),"{RIESGO}","{BIEN}"))')
        h.altos[f] = 28 if len(e["nombre"]) > 37 else 17
    h.condicion(f"I{F_RES}:I{ultima}", '<cfRule type="dataBar" priority="{p}"><dataBar><cfvo type="num" val="0"/>'
                                       '<cfvo type="num" val="1"/><color rgb="FF9CC9E8"/></dataBar></cfRule>')
    for texto, colores in SITUACIONES.items():
        h.condicion(f"K{F_RES}:K{ultima}", _es_igual(texto, st.condicional(*colores)))
    notas = ["La tardía cuenta como asistencia. La excusa, la justificada y los días sin marca cuentan como inasistencia.",
             "La asistencia del grupo incluye a los estudiantes retirados, igual que en el Cuaderno Docente.",
             f"«{RIESGO}»: a menos de {MARGEN * 100:.0f} puntos del mínimo. «Faltas seguidas»: {FALTAS_SEGUIDAS} o más hasta la "
             "última clase registrada."]
    for f, t in enumerate(notas, ultima + 2):
        h.unir(f, 1, 11, t, st(8, color=GRIS))
    return h.xml([5, 33, 13, 9.5, 8, 9, 8.5, 11, 11, 10, 16], f"A{F_RES}", False, 1, AZUL, f"A12:K{ultima}", True)


def _hoja_clases(d, st):
    h, ests, sesiones = _Hoja(), d["estudiantes"], d["sesiones"]
    n, fin = len(sesiones), F_CLASE + len(d["estudiantes"]) - 1
    ult = num_a_col(C_CLASE + n - 1)
    ancho = max(C_CLASE + n - 1, C_CLASE + 9)
    h.unir(1, 1, ancho, "ASISTENCIA POR CLASE", st(14, True, "FFFFFF", AZUL))
    curso = d.get("modulo_formativo") or d.get("carrera_curso") or ""
    h.unir(2, 1, ancho, " · ".join(x for x in (curso, d.get("codigo_grupo")) if x), st(10, True, "FFFFFF", AZUL))
    h.unir(3, 1, ancho, "     ".join(f"{c} = {m[0]}" for c, m in MARCAS.items()), st(9, color=GRIS))
    cab = st(9, True, "FFFFFF", AZUL, True, "center", ajustar=True)
    for c, t in enumerate(["N.º", "Estudiante", "Asistió", "%"], 1):
        h.unir(4, c, c, t, cab, hasta=5)
    dia, fecha = st(8, True, "FFFFFF", AZUL, True, "center"), st(8, True, "FFFFFF", AZUL, True, "center", "dd/mm")
    for c, s in enumerate(sesiones, C_CLASE):
        h.poner(4, c, DIAS[s["fecha"].weekday()][:3].lower(), dia)
        h.poner(5, c, s["fecha"], fecha)
    marca = st(9, True, borde=True, h="center")
    for f, e in enumerate(ests, F_CLASE):
        letra = TINTA if e["activo"] else "7F8C8D"
        si = sum(s["estados"].get(e["id"]) in PRESENTE for s in sesiones)
        rango = f"E{f}:{ult}{f}"
        h.poner(f, 1, f - F_CLASE + 1, st(9, color=letra, borde=True, h="center"))
        h.poner(f, 2, e["nombre"] + ("" if e["activo"] else " (retirado)"), st(9, color=letra, borde=True, ajustar=True))
        h.poner(f, 3, si, st(9, color=letra, borde=True, h="center"), f'COUNTIF({rango},"P")+COUNTIF({rango},"T")')
        h.poner(f, 4, si / n, st(9, True, letra, borde=True, h="center", formato="0%"), f"C{f}/COUNT($E$5:${ult}$5)")
        for c, s in enumerate(sesiones, C_CLASE):
            h.poner(f, c, s["estados"].get(e["id"]), marca)
        h.altos[f] = 25 if len(e["nombre"]) + (0 if e["activo"] else 11) > 44 else 16
    pie = st(9, True, GRIS, CLARO, True, "center")
    pct = st(8, True, AZUL, CLARO, True, "center", "0%")
    for f, titulo in enumerate(("Asistieron", "No asistieron", "% de la clase"), fin + 1):
        h.unir(f, 1, 4, titulo, st(9, True, GRIS, CLARO, True, "right"))
        h.altos[f] = 16
    for c, s in enumerate(sesiones, C_CLASE):
        k = num_a_col(c)
        si = sum(s["estados"].get(e["id"]) in PRESENTE for e in ests)
        rango = f"{k}{F_CLASE}:{k}{fin}"
        h.poner(fin + 1, c, si, pie, f'COUNTIF({rango},"P")+COUNTIF({rango},"T")')
        h.poner(fin + 2, c, len(ests) - si, pie, f"{len(ests)}-{k}{fin + 1}")
        h.poner(fin + 3, c, si / len(ests), pct, f"{k}{fin + 1}/{len(ests)}")
    for c, (_, *colores) in MARCAS.items():
        h.condicion(f"E{F_CLASE}:{ult}{fin}", _es_igual(c, st.condicional(*colores)))
    h.altos.update({1: 25, 2: 18, 3: 18, 4: 14, 5: 14})
    return h.xml([5, 35, 8, 7] + [6.3] * (ancho - 4), f"E{F_CLASE}", True, math.ceil(n / CLASES_POR_PAGINA), "1E8449")


def generar(datos, ruta, hoy=None):
    """Escribe el reporte en `ruta`. Lanza ValueError si todavía no hay nada que reportar."""
    if not datos["estudiantes"]:
        raise ValueError("El grupo no tiene estudiantes inscritos.")
    if not datos["sesiones"]:
        raise ValueError("El grupo todavía no tiene clases registradas.")
    st = _Estilos()
    hojas = [_hoja_resumen(datos, st, hoy or date.today()), _hoja_clases(datos, st)]
    ultima = F_RES + len(datos["estudiantes"]) - 1
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    partes = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{tipo}sheet.main+xml"/>'
            f'<Override PartName="/xl/styles.xml" ContentType="{tipo}styles+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{tipo}worksheet+xml"/>'
                      for i in (1, 2)) + "</Types>",
        "_rels/.rels": f'<Relationships xmlns="{_REL}"><Relationship Id="rId1" Type="{ns_r}/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{_REL}">' + "".join(
            f'<Relationship Id="rId{i}" Type="{ns_r}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in (1, 2))
            + f'<Relationship Id="rId3" Type="{ns_r}/styles" Target="styles.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{_NS}" xmlns:r="{ns_r}"><bookViews><workbookView activeTab="0"/></bookViews>'
            f'<sheets><sheet name="{RESUMEN}" sheetId="1" r:id="rId1"/><sheet name="{POR_CLASE}" sheetId="2" r:id="rId2"/>'
            '</sheets><definedNames>'
            f'<definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">{RESUMEN}!$A$12:$K${ultima}</definedName>'
            f'<definedName name="_xlnm.Print_Titles" localSheetId="0">{RESUMEN}!$12:$12</definedName>'
            f"<definedName name=\"_xlnm.Print_Titles\" localSheetId=\"1\">'{POR_CLASE}'!$A:$D,'{POR_CLASE}'!$4:$5</definedName>"
            "</definedNames></workbook>",
    }
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, x in partes.items():
            z.writestr(nombre, _XML + x)
        z.writestr("xl/styles.xml", st.xml())
        for i, x in enumerate(hojas, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", x)
    return ruta


_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
