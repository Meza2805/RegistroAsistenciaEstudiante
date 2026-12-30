"""El horario en Excel: una página por sección, una por docente y un cuadro general. Sin librerías externas."""
import re
import zipfile
from xml.sax.saxutils import escape

from cuaderno.xlsx import num_a_col as columna
from horario import datos as D

LETRA, AZUL, TINTA, GRIS, LINEA = "Arial", "1F6FA8", "1E272E", "57636C", "C5CED6"
COLORES = ["D6E9F8", "E2F3E6", "FDECCB", "F3E1F5", "FBDCD7", "DFF1F0", "ECE8D8", "E3E3F7", "F7E3EC", "E6EED2", "DDE5EA", "FBE6D4"]
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


class _Estilos:
    """Reúne los estilos usados y entrega el índice de cada uno."""

    def __init__(self):
        self.fuentes, self.bordes, self.xfs = [], [], []
        self.fondos = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>']
        self()

    @staticmethod
    def _indice(lista, x):
        if x not in lista:
            lista.append(x)
        return lista.index(x)

    def __call__(self, tam=10, negrita=False, color=TINTA, fondo=None, borde=False, h="center"):
        fuente = self._indice(self.fuentes, f'<font>{"<b/>" if negrita else ""}<sz val="{tam}"/><color rgb="FF{color}"/><name val="{LETRA}"/>'
                                            '<family val="2"/></font>')
        relleno = self._indice(self.fondos, f'<fill><patternFill patternType="solid"><fgColor rgb="FF{fondo}"/><bgColor indexed="64"/>'
                                            '</patternFill></fill>') if fondo else 0
        lados = "".join(f'<{x} style="thin"><color rgb="FF{LINEA}"/></{x}>' if borde else f"<{x}/>" for x in ("left", "right", "top", "bottom"))
        linea = self._indice(self.bordes, f"<border>{lados}<diagonal/></border>")
        return self._indice(self.xfs, f'<xf numFmtId="0" fontId="{fuente}" fillId="{relleno}" borderId="{linea}" xfId="0" applyFont="1" '
                                      f'applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="{h}" vertical="center" '
                                      'wrapText="1"/></xf>')

    def xml(self):
        def bloque(nombre, partes):
            return f'<{nombre} count="{len(partes)}">{"".join(partes)}</{nombre}>'
        return (_XML + f'<styleSheet xmlns="{_NS}">' + bloque("fonts", self.fuentes) + bloque("fills", self.fondos)
                + bloque("borders", self.bordes) + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                + bloque("cellXfs", self.xfs) + '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


class _Hoja:
    def __init__(self):
        self.celdas, self.altos, self.uniones, self.saltos = {}, {}, [], []

    def poner(self, f, c, valor, estilo):
        self.celdas.setdefault(f, {})[c] = valor, estilo

    def unir(self, f1, c1, f2, c2, valor, estilo):
        for f in range(f1, f2 + 1):
            for c in range(c1, c2 + 1):
                self.poner(f, c, None, estilo)
        self.poner(f1, c1, valor, estilo)
        if (f1, c1) != (f2, c2):
            self.uniones.append(f"{columna(c1)}{f1}:{columna(c2)}{f2}")

    @staticmethod
    def _celda(ref, valor, estilo):
        if valor is None:
            return f'<c r="{ref}" s="{estilo}"/>'
        if isinstance(valor, int):
            return f'<c r="{ref}" s="{estilo}"><v>{valor}</v></c>'
        texto = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(valor)))
        return f'<c r="{ref}" s="{estilo}" t="inlineStr"><is><t xml:space="preserve">{texto}</t></is></c>'

    def xml(self, anchos, color, activa, congelar=None):
        filas = "".join(f'<row r="{f}"' + (f' ht="{self.altos[f]}" customHeight="1"' if f in self.altos else "") + ">"
                        + "".join(self._celda(f"{columna(c)}{f}", *v) for c, v in sorted(cs.items())) + "</row>"
                        for f, cs in sorted(self.celdas.items()))
        panel = ""
        if congelar:
            f, c = congelar
            panel = (f'<pane xSplit="{c}" ySplit="{f}" topLeftCell="{columna(c + 1)}{f + 1}" activePane="bottomRight" state="frozen"/>'
                     '<selection pane="bottomRight"/>')
        return (_XML + f'<worksheet xmlns="{_NS}"><sheetPr><tabColor rgb="FF{color}"/><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews>'
                f'<sheetView showGridLines="0"{" tabSelected=" + chr(34) + "1" + chr(34) if activa else ""} workbookViewId="0">{panel}</sheetView>'
                '</sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>'
                + "".join(f'<col min="{i}" max="{i}" width="{a}" customWidth="1"/>' for i, a in enumerate(anchos, 1))
                + f"</cols><sheetData>{filas}</sheetData>"
                + (f'<mergeCells count="{len(self.uniones)}">' + "".join(f'<mergeCell ref="{u}"/>' for u in self.uniones) + "</mergeCells>"
                   if self.uniones else "")
                + '<printOptions horizontalCentered="1"/><pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>'
                '<pageSetup paperSize="1" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
                + (f'<rowBreaks count="{len(self.saltos)}" manualBreakCount="{len(self.saltos)}">'
                   + "".join(f'<brk id="{f}" max="16383" man="1"/>' for f in self.saltos) + "</rowBreaks>" if self.saltos else "")
                + "</worksheet>")


def _columnas(d):
    """[día o None]: None es una columna de horas; cada día con otra jornada lleva la suya antes."""
    salida, jornada = [], None
    for dia, j in enumerate(d["dias"]):
        if j != jornada:
            salida.append((None, dia))
            jornada = j
        salida.append((dia, dia))
    return salida


def _cuadro(d, h, st, f, titulo, nota, clases, abajo, guia):
    """Un horario semanal desde la fila f. abajo(clase): segunda línea de la celda. guia: la de la hora del docente guía, o None. Devuelve la siguiente fila libre."""
    cols, asig = _columnas(d), D.por_id(d["asignaturas"])
    orden = {a["id"]: i for i, a in enumerate(d["asignaturas"])}
    h.unir(f, 1, f, len(cols), d["escuela"] or d["nombre"], st(10, color=GRIS))
    h.unir(f + 1, 1, f + 1, len(cols), titulo, st(16, True, AZUL))
    h.unir(f + 2, 1, f + 2, len(cols), nota, st(9, color=GRIS))
    h.altos.update({f: 16, f + 1: 26, f + 2: 18, f + 3: 22})
    cab, hora = st(10, True, "FFFFFF", AZUL, True), st(8, color=GRIS, fondo="F1F3F5", borde=True)
    libre, otra = st(9, borde=True), st(9, color=GRIS, fondo="F1F3F5", borde=True)
    filas = max(len(D.filas_del_dia(d, i)) for i in range(5))
    for i in range(filas):
        h.altos[f + 4 + i] = 44 if any(i < len(D.filas_del_dia(d, k)) and D.filas_del_dia(d, k)[i][2] == D.CLASE for k in range(5)) else 22
    for c, (dia, ref) in enumerate(cols, 1):
        h.poner(f + 3, c, "Hora" if dia is None else D.DIAS[dia], cab)
        jornada, fila_de, b = D.filas_del_dia(d, ref), [], 0
        for i in range(filas):
            if i >= len(jornada):
                h.poner(f + 4 + i, c, None, libre)
                continue
            ini, fin, tipo = jornada[i]
            h.poner(f + 4 + i, c, f"{ini} - {fin}" if dia is None else None if tipo == D.CLASE else
                    f"{tipo}\n{guia}" if guia and D.la_da_el_guia(d, tipo) else tipo,
                    hora if dia is None else libre if tipo == D.CLASE else otra)
            if tipo == D.CLASE:
                fila_de.append(f + 4 + i)
        if dia is None:
            continue
        for x in clases:
            if x["dia"] == dia:
                a, z = fila_de[x["ini"]], fila_de[x["ini"] + x["largo"] - 1]
                texto = f"{asig[x['asig']]['nombre']}\n{abajo(x)}"
                estilo = st(9, True, fondo=COLORES[orden[x["asig"]] % len(COLORES)], borde=True)
                if z - a == x["largo"] - 1:
                    h.unir(a, c, z, c, texto, estilo)
                else:  # La clase sigue después del receso
                    h.poner(a, c, texto, estilo)
                    h.poner(z, c, texto, estilo)
    return f + 4 + filas


def _pagina_por(d, st, grupos, abajo, color, activa):
    h, f = _Hoja(), 1
    for titulo, nota, clases, guia in grupos:
        if f > 1:
            h.saltos.append(f - 1)
        f = _cuadro(d, h, st, f, titulo, nota, clases, abajo, guia)
    return h.xml([13 if dia is None else 23 for dia, _ in _columnas(d)], color, activa)


def _general(d, st):
    """Días y horas hacia abajo, secciones hacia la derecha: para ver toda la escuela de un vistazo."""
    h, asig, nom = _Hoja(), D.por_id(d["asignaturas"]), D.por_id(d["docentes"])
    orden = {a["id"]: i for i, a in enumerate(d["asignaturas"])}
    secs = d["secciones"]
    h.unir(1, 1, 1, len(secs) + 2, f"{d['escuela'] or 'Horario general'} · {D.titulo(d)}", st(14, True, AZUL, h="left"))
    h.altos[1] = 26
    cab, hora = st(9, True, "FFFFFF", AZUL, True), st(8, color=GRIS, fondo="F1F3F5", borde=True)
    for c, t in enumerate(["Día", "Hora"] + secs, 1):
        h.poner(2, c, t, cab)
    en = {(x["sec"], x["dia"], b): x for x in d["horario"] for b in range(x["ini"], x["ini"] + x["largo"])}
    f = 3
    for dia in range(5):
        jornada, b, inicio = D.filas_del_dia(d, dia), 0, f
        for ini, fin, tipo in jornada:
            h.poner(f, 2, f"{ini} - {fin}", hora)
            if D.la_da_el_guia(d, tipo):
                h.altos[f] = 27
                for c, s in enumerate(secs, 3):
                    h.poner(f, c, f"{tipo}\n{nom[d['guias'][s]]['nombre']}" if s in d["guias"] else tipo,
                            st(7, color=GRIS, fondo="F1F3F5", borde=True))
            elif tipo != D.CLASE:
                h.unir(f, 3, f, len(secs) + 2, tipo, st(8, color=GRIS, fondo="F1F3F5", borde=True))
            else:
                h.altos[f] = 27
                for c, s in enumerate(secs, 3):
                    x = en.get((s, dia, b))
                    h.poner(f, c, f"{asig[x['asig']]['corto']}\n{nom[x['doc']]['nombre']}" if x else None,
                            st(7, fondo=COLORES[orden[x["asig"]] % len(COLORES)] if x else None, borde=True))
                b += 1
            f += 1
        h.unir(inicio, 1, f - 1, 1, D.DIAS[dia], cab)
    return h.xml([11, 13] + [17] * len(secs), "57636C", False, (2, 2))


def generar(d, ruta):
    """Escribe el libro en `ruta`. Lanza ValueError si no hay horario o si tiene choques."""
    if not d["horario"]:
        raise ValueError("Todavía no se ha generado el horario.")
    choques = D.choques(d)
    if choques:
        raise ValueError("El horario tiene choques: " + choques[0])
    st, nom, n, ins = _Estilos(), D.por_id(d["docentes"]), D.carga(d), D.inspectoria(d)
    guia_de = {doc: s for s, doc in d["guias"].items()}
    por = {}
    for x in d["horario"]:
        por.setdefault(("s", x["sec"]), []).append(x)
        por.setdefault(("d", x["doc"]), []).append(x)
    docentes = sorted((x for x in d["docentes"] if ("d", x["id"]) in por), key=lambda x: x["nombre"].lower())
    hojas = [("Por sección", _pagina_por(d, st, [(f"Sección {s}", D.titulo(d), por.get(("s", s), []),
                                                   nom[d["guias"][s]]["nombre"] if s in d["guias"] else None) for s in d["secciones"]],
                                         lambda x: nom[x["doc"]]["nombre"], AZUL, True)),
             ("Por docente", _pagina_por(d, st, [(x["nombre"], f"{D.titulo(d)} · {n[x['id']]} bloques por semana"
                                                  + (f" y {ins[x['id']]} de inspectoría" if ins[x["id"]] else ""), por["d", x["id"]],
                                                  f"Sección {guia_de[x['id']]}" if x["id"] in guia_de else None)
                                                 for x in docentes], lambda x: f"Sección {x['sec']}", "1E8449", False)),
             ("General", _general(d, st))]
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    num = range(1, len(hojas) + 1)
    partes = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{tipo}sheet.main+xml"/>'
            f'<Override PartName="/xl/styles.xml" ContentType="{tipo}styles+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{tipo}worksheet+xml"/>' for i in num) + "</Types>",
        "_rels/.rels": f'<Relationships xmlns="{_REL}"><Relationship Id="rId1" Type="{ns_r}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{_REL}">'
            + "".join(f'<Relationship Id="rId{i}" Type="{ns_r}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in num)
            + f'<Relationship Id="rId99" Type="{ns_r}/styles" Target="styles.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{_NS}" xmlns:r="{ns_r}"><bookViews><workbookView activeTab="0"/></bookViews><sheets>'
            + "".join(f'<sheet name="{t}" sheetId="{i}" r:id="rId{i}"/>' for i, (t, _) in enumerate(hojas, 1)) + "</sheets><definedNames>"
            "<definedName name=\"_xlnm.Print_Titles\" localSheetId=\"2\">General!$A:$B,General!$1:$2</definedName></definedNames></workbook>",
    }
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, x in partes.items():
            z.writestr(nombre, _XML + x)
        z.writestr("xl/styles.xml", st.xml())
        for i, (_, x) in enumerate(hojas, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", x)
    return ruta
