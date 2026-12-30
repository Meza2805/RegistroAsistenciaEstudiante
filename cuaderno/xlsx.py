"""
Motor mínimo para llenar plantillas .xlsx usando solo la librería estándar.

Edita el XML de las hojas directamente, así conserva todo lo que la plantilla trae
(logos, estilos, celdas combinadas, formato condicional, validaciones, impresión),
cosa que librerías como openpyxl no garantizan.

Al guardar:
- se eliminan los valores en caché de las fórmulas y se pide recálculo completo al abrir,
  para que Excel y LibreOffice muestren siempre resultados actualizados;
- se elimina calcChain.xml (Excel lo reconstruye solo).
"""
import re
import zipfile
from datetime import date, datetime
from xml.sax.saxutils import escape, unescape

_RE_CELDA = re.compile(r'<c r="([A-Z]+)(\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)
_RE_FILA = re.compile(r'<row r="(\d+)"([^>]*?)(?:/>|>(.*?)</row>)', re.S)
_RE_MERGE = re.compile(r'<mergeCell ref="([^"]+)"\s*/>')
_EPOCA_EXCEL = date(1899, 12, 30)


# ---------------------------------------------------------------------------
# Utilidades de referencias
# ---------------------------------------------------------------------------

def col_a_num(col):
    n = 0
    for ch in col:
        n = n * 26 + (ord(ch) - 64)
    return n


def num_a_col(n):
    col = ""
    while n:
        n, r = divmod(n - 1, 26)
        col = chr(65 + r) + col
    return col


def separar(ref):
    m = re.fullmatch(r"([A-Z]+)(\d+)", ref)
    return m.group(1), int(m.group(2))


def ref(col, fila):
    return f"{num_a_col(col) if isinstance(col, int) else col}{fila}"


def fecha_a_serial(valor):
    if isinstance(valor, datetime):
        valor = valor.date()
    return (valor - _EPOCA_EXCEL).days


def _rango_filas(rango):
    partes = rango.split(":")
    filas = [separar(p)[1] for p in partes]
    return min(filas), max(filas)


# ---------------------------------------------------------------------------
# Hoja
# ---------------------------------------------------------------------------

class Hoja:
    def __init__(self, xml):
        inicio = xml.index("<sheetData")
        fin_tag = xml.find("</sheetData>")
        if fin_tag == -1:  # <sheetData/> vacío
            fin_vacio = xml.index("/>", inicio) + 2
            self._cabeza, cuerpo, self._cola = xml[:inicio], "", xml[fin_vacio:]
        else:
            apertura = xml.index(">", inicio) + 1
            self._cabeza, cuerpo, self._cola = xml[:inicio], xml[apertura:fin_tag], xml[fin_tag + len("</sheetData>"):]

        self.filas = {}  # fila -> {"attrs": str, "celdas": {col_num: xml}}
        for m in _RE_FILA.finditer(cuerpo):
            r = int(m.group(1))
            attrs = re.sub(r'\s*spans="[^"]*"', "", m.group(2))
            celdas = {}
            for c in _RE_CELDA.finditer(m.group(3) or ""):
                celdas[col_a_num(c.group(1))] = c.group(0)
            self.filas[r] = {"attrs": attrs, "celdas": celdas}

        self.merges = _RE_MERGE.findall(self._cola)
        self._cola = re.sub(r"<mergeCells[^>]*?(?:/>|>.*?</mergeCells>)", "<!--MERGES-->", self._cola, flags=re.S)
        if "<!--MERGES-->" not in self._cola:
            # La hoja no tenía celdas combinadas: el bloque va justo después de sheetData
            self._cola = "<!--MERGES-->" + self._cola

    # --- lectura -----------------------------------------------------------
    def _celda_xml(self, r):
        col, fila = separar(r)
        return self.filas.get(fila, {}).get("celdas", {}).get(col_a_num(col))

    def estilo(self, r):
        x = self._celda_xml(r)
        m = re.search(r'\ss="(\d+)"', x or "")
        return int(m.group(1)) if m else None

    def estilos_fila(self, fila):
        """{col_num: estilo} de una fila (para clonar su formato)."""
        res = {}
        for col, x in self.filas.get(fila, {}).get("celdas", {}).items():
            m = re.search(r'\ss="(\d+)"', x)
            res[col] = int(m.group(1)) if m else None
        return res

    def attrs_fila(self, fila):
        return self.filas.get(fila, {}).get("attrs", "")

    # --- escritura ---------------------------------------------------------
    def set(self, r, valor=None, estilo=None, formula=None):
        """
        Escribe una celda conservando su estilo (salvo que se indique otro).
        valor: str | int | float | date | None.  formula: texto sin '='.
        """
        col, fila = separar(r)
        if estilo is None:
            estilo = self.estilo(r)
        s = f' s="{estilo}"' if estilo is not None else ""

        if formula is not None:
            t = ' t="str"' if isinstance(valor, str) else ""
            xml = f'<c r="{r}"{s}{t}><f>{escape(formula)}</f></c>'
        elif valor is None or valor == "":
            xml = f'<c r="{r}"{s}/>'
        elif isinstance(valor, (date, datetime)):
            xml = f'<c r="{r}"{s}><v>{fecha_a_serial(valor)}</v></c>'
        elif isinstance(valor, bool):
            xml = f'<c r="{r}"{s} t="b"><v>{int(valor)}</v></c>'
        elif isinstance(valor, (int, float)):
            v = int(valor) if float(valor).is_integer() else valor
            xml = f'<c r="{r}"{s}><v>{v}</v></c>'
        else:
            texto = escape(str(valor)).replace("\n", "&#10;")
            xml = f'<c r="{r}"{s} t="inlineStr"><is><t xml:space="preserve">{texto}</t></is></c>'

        self.filas.setdefault(fila, {"attrs": "", "celdas": {}})["celdas"][col_a_num(col)] = xml

    def limpiar(self, *refs):
        for r in refs:
            if self._celda_xml(r) is not None:
                self.set(r, None)

    def limpiar_rango(self, rango):
        (c1, f1), (c2, f2) = (separar(p) for p in rango.split(":"))
        for fila in range(f1, f2 + 1):
            for col in range(col_a_num(c1), col_a_num(c2) + 1):
                self.limpiar(ref(col, fila))

    def fila(self, fila, attrs=None, estilos=None):
        """Crea/reinicia una fila con atributos (alto, etc.) y celdas vacías con estilo."""
        self.filas[fila] = {"attrs": attrs or "", "celdas": {}}
        for col, est in (estilos or {}).items():
            self.set(ref(col, fila), None, estilo=est)

    def borrar_filas_desde(self, fila0):
        """Elimina las filas >= fila0 y las celdas combinadas que las tocan."""
        for r in [r for r in self.filas if r >= fila0]:
            del self.filas[r]
        self.merges = [m for m in self.merges if _rango_filas(m)[1] < fila0]

    def combinar(self, rango):
        if ":" in rango and rango not in self.merges:
            self.merges.append(rango)

    def recombinar(self, viejo, nuevo):
        self.merges = [nuevo if m == viejo else m for m in self.merges]

    # --- presentación --------------------------------------------------------
    def alto(self, fila, puntos):
        d = self.filas.setdefault(fila, {"attrs": "", "celdas": {}})
        attrs = re.sub(r'\s*(?:ht|customHeight)="[^"]*"', "", d["attrs"])
        d["attrs"] = f'{attrs} ht="{puntos:g}" customHeight="1"'

    def alto_de(self, fila):
        m = re.search(r'\sht="([\d.]+)"', self.attrs_fila(fila))
        return float(m.group(1)) if m else 15.0

    def anchos(self, anchos):
        """Cambia el ancho de algunas columnas ({número: ancho}); conserva su estilo y las que están ocultas."""
        columnas = []
        for m in re.finditer(r"<col ([^>]*)/>", self._cabeza):
            a = dict(re.findall(r'([\w:]+)="([^"]*)"', m.group(1)))
            columnas.append((int(a.pop("min")), int(a.pop("max")), a))
        cortes = sorted({c for n in anchos for c in (n, n + 1)} | {a for a, _, _ in columnas} |
                        {b + 1 for _, b, _ in columnas})
        partes = []
        for ini, sig in zip(cortes, cortes[1:]):
            a = next((dict(a) for lo, hi, a in columnas if lo <= ini <= hi), None)
            if ini in anchos:
                a = a or {}
                a.pop("bestFit", None)
                a.update(width=f"{anchos[ini]:g}", customWidth="1")
            if a is not None:
                partes.append(f'<col min="{ini}" max="{sig - 1}" ' + " ".join(f'{k}="{v}"' for k, v in a.items()) + "/>")
        cols = f"<cols>{''.join(partes)}</cols>"
        if "<cols>" in self._cabeza:
            self._cabeza = re.sub(r"<cols>.*?</cols>", cols, self._cabeza, flags=re.S)
        else:
            self._cabeza += cols

    def vista(self, zoom, congelar=None, activa=False):
        """Vista normal desde la celda A1, sin cuadrícula; congelar: primera celda que se desplaza."""
        panel = ""
        if congelar:
            col, fila = separar(congelar)
            x, y = col_a_num(col) - 1, fila - 1
            lado = "bottomRight" if x and y else "bottomLeft" if y else "topRight"
            panel = ("<pane" + (f' xSplit="{x}"' if x else "") + (f' ySplit="{y}"' if y else "") +
                     f' topLeftCell="{congelar}" activePane="{lado}" state="frozen"/><selection pane="{lado}"/>')
        elegida = ' tabSelected="1"' if activa else ""
        nueva = (f'<sheetViews><sheetView showGridLines="0"{elegida} '
                 f'zoomScale="{zoom}" zoomScaleNormal="{zoom}" workbookViewId="0">{panel}</sheetView></sheetViews>')
        self._cabeza = re.sub(r"<sheetViews>.*?</sheetViews>", lambda m: nueva, self._cabeza, flags=re.S)

    def pagina(self, orientacion, escala=None, alto=0, pie="", margenes=(0.25, 0.75), cortes=()):
        """
        Tamaño legal, centrado. Sin escala se ajusta al ancho de una página (alto: páginas de alto, 0 = las necesarias).
        margenes: (izquierdo y derecho, superior e inferior) en pulgadas. cortes: filas tras las que empieza otra
        página; solo valen con escala, Excel los ignora al ajustar.
        """
        ajuste = "" if escala else '<pageSetUpPr fitToPage="1"/>'
        cab = re.sub(r"<pageSetUpPr[^>]*/>", "", self._cabeza)
        if "</sheetPr>" in cab:
            cab = cab.replace("</sheetPr>", ajuste + "</sheetPr>")
        elif re.search(r"<sheetPr[^>]*/>", cab):
            cab = re.sub(r"<sheetPr([^>]*)/>", lambda m: f"<sheetPr{m.group(1)}>{ajuste}</sheetPr>", cab)
        else:
            cab = cab.replace("<dimension", f"<sheetPr>{ajuste}</sheetPr><dimension", 1)
        self._cabeza = cab
        lado, borde = margenes
        medida = f'scale="{escala}"' if escala else f'fitToWidth="1" fitToHeight="{alto}"'
        bloque = (f'<printOptions horizontalCentered="1"/><pageMargins left="{lado}" right="{lado}" top="{borde}" '
                  f'bottom="{borde}" header="0.2" footer="0.2"/><pageSetup paperSize="5" {medida} '
                  f'orientation="{orientacion}"/><headerFooter scaleWithDoc="0"><oddFooter>{escape(pie)}</oddFooter></headerFooter>')
        if cortes:
            bloque += (f'<rowBreaks count="{len(cortes)}" manualBreakCount="{len(cortes)}">' + "".join(
                f'<brk id="{f}" max="16383" man="1"/>' for f in cortes) + "</rowBreaks>")
        cola = re.sub(r"<printOptions[^>]*/>|<pageSetup [^>]*/>|<headerFooter.*?</headerFooter>", "", self._cola,
                      flags=re.S)
        self._cola = re.sub(r"<pageMargins[^>]*/>", lambda m: bloque, cola)

    def formato_condicional(self, rango, reglas):
        """Sustituye los formatos condicionales de la hoja. reglas: [(fórmula, índice dxf)]"""
        nuevo = f'<conditionalFormatting sqref="{rango}">' + "".join(
            f'<cfRule type="expression" dxfId="{dxf}" priority="{i}"><formula>{escape(f)}</formula></cfRule>'
            for i, (f, dxf) in enumerate(reglas, 1)) + "</conditionalFormatting>"
        cola = re.sub(r"<conditionalFormatting.*?</conditionalFormatting>", "", self._cola, flags=re.S)
        self._cola = re.sub(r"<(?:dataValidations|printOptions|pageMargins)", lambda m: nuevo + m.group(0), cola, count=1)

    def reemplazar(self, viejo, nuevo, en="cola"):
        """Reemplazo textual fuera de sheetData (sqref de validaciones, formatos, columnas...)."""
        if en == "cola":
            self._cola = self._cola.replace(viejo, nuevo)
        else:
            self._cabeza = self._cabeza.replace(viejo, nuevo)

    # --- serialización -------------------------------------------------------
    def max_fila_col(self):
        filas = [r for r, d in self.filas.items() if d["celdas"]] or [1]
        cols = [c for d in self.filas.values() for c in d["celdas"]] or [1]
        return max(filas), max(cols)

    def to_xml(self):
        partes = []
        for r in sorted(self.filas):
            d = self.filas[r]
            celdas = "".join(d["celdas"][c] for c in sorted(d["celdas"]))
            if celdas:
                partes.append(f'<row r="{r}"{d["attrs"]}>{celdas}</row>')
            else:
                partes.append(f'<row r="{r}"{d["attrs"]}/>')
        mf, mc = self.max_fila_col()
        cabeza = re.sub(r'<dimension ref="[^"]*"/>', f'<dimension ref="A1:{num_a_col(mc)}{mf}"/>', self._cabeza)
        if self.merges:
            bloque = f'<mergeCells count="{len(self.merges)}">' + "".join(
                f'<mergeCell ref="{m}"/>' for m in self.merges) + "</mergeCells>"
        else:
            bloque = ""
        cola = self._cola.replace("<!--MERGES-->", bloque)
        return f"{cabeza}<sheetData>{''.join(partes)}</sheetData>{cola}"


# ---------------------------------------------------------------------------
# Libro
# ---------------------------------------------------------------------------

class Libro:
    def __init__(self, ruta):
        with zipfile.ZipFile(ruta) as z:
            self._orden = [i.filename for i in z.infolist()]
            self._partes = {n: z.read(n) for n in self._orden}
        self._hojas = {}

        rels = self._texto("xl/_rels/workbook.xml.rels")
        destinos = {}
        for m in re.finditer(r"<Relationship ([^>]*)/>", rels):
            a = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
            destinos[a["Id"]] = a["Target"]
        self.rutas = {}  # nombre de hoja -> ruta dentro del zip
        self.indices = {}  # nombre de hoja -> localSheetId
        for i, m in enumerate(re.finditer(r"<sheet ([^>]*)/>", self._texto("xl/workbook.xml"))):
            a = dict(re.findall(r'([\w:]+)="([^"]*)"', m.group(1)))
            destino = destinos[a["r:id"]].lstrip("/")
            self.rutas[a["name"]] = destino if destino.startswith("xl/") else "xl/" + destino
            self.indices[a["name"]] = i

    def _texto(self, nombre):
        return self._partes[nombre].decode("utf-8")

    def hoja(self, nombre):
        if nombre not in self._hojas:
            self._hojas[nombre] = Hoja(self._texto(self.rutas[nombre]))
        return self._hojas[nombre]

    def texto(self, nombre_hoja, r):
        """Texto mostrado en una celda de texto (compartido o en línea); '' si no hay."""
        if not hasattr(self, "_compartidas"):
            ss = self._partes.get("xl/sharedStrings.xml", b"").decode("utf-8")
            self._compartidas = [
                "".join(re.findall(r"<t[^>]*>([^<]*)</t>", si))
                for si in re.findall(r"<si>(.*?)</si>|<si/>", ss, re.S)]
        x = self.hoja(nombre_hoja)._celda_xml(r) or ""
        if 't="s"' in x:
            return unescape(self._compartidas[int(re.search(r"<v>(\d+)</v>", x).group(1))])
        m = re.search(r"<t[^>]*>([^<]*)</t>", x)
        if m:
            return unescape(m.group(1))
        return ""

    def nombre_definido(self, nombre, hoja, valor):
        """Cambia (o crea) un nombre definido local a una hoja, p. ej. el área de impresión."""
        wb = self._texto("xl/workbook.xml")
        local = self.indices[hoja]
        patron = re.compile(r'<definedName name="%s" localSheetId="%d"([^>]*)>[^<]*</definedName>'
                            % (re.escape(nombre), local))
        nuevo = f'<definedName name="{nombre}" localSheetId="{local}">{escape(valor)}</definedName>'
        if patron.search(wb):
            wb = patron.sub(lambda m: nuevo, wb)
        elif "<definedNames>" in wb:
            wb = wb.replace("<definedNames>", "<definedNames>" + nuevo, 1)
        else:
            wb = wb.replace("</sheets>", "</sheets><definedNames>" + nuevo + "</definedNames>", 1)
        self._partes["xl/workbook.xml"] = wb.encode("utf-8")

    # --- estilos ---------------------------------------------------------------
    def _bloque(self, etiqueta, elemento):
        """(texto del bloque, lista de elementos) de una tabla de styles.xml."""
        bloque = re.search(rf"<{etiqueta}[ >].*?</{etiqueta}>", self._texto("xl/styles.xml"), re.S).group(0)
        patron = rf"<{elemento}(?:\s[^>]*)?/>|<{elemento}(?:\s[^>]*[^/])?>.*?</{elemento}>"
        return bloque, re.findall(patron, bloque, re.S)

    def _guardar_bloque(self, etiqueta, bloque, elementos):
        apertura = re.sub(r'count="\d+"', f'count="{len(elementos)}"', re.match(r"<[^>]*>", bloque).group(0))
        nuevo = apertura + "".join(elementos) + f"</{etiqueta}>"
        self._partes["xl/styles.xml"] = self._texto("xl/styles.xml").replace(bloque, nuevo, 1).encode("utf-8")

    def _agregar(self, etiqueta, elemento, xml):
        bloque, elementos = self._bloque(etiqueta, elemento)
        if xml not in elementos:
            elementos.append(xml)
            self._guardar_bloque(etiqueta, bloque, elementos)
        return elementos.index(xml)

    def letra(self, nombre):
        """Una sola letra, en negro. La fuente 0 no se toca: Excel mide con ella el ancho de las columnas."""
        bloque, fuentes = self._bloque("fonts", "font")
        for i, f in enumerate(fuentes[1:], 1):
            f = re.sub(r"<scheme [^>]*/>", "", re.sub(r'<name val="[^"]*"/>', f'<name val="{nombre}"/>', f))
            fuentes[i] = f.replace('rgb="FF9C6500"', 'rgb="FF000000"')
        self._guardar_bloque("fonts", bloque, fuentes)
        bloque, xfs = self._bloque("cellXfs", "xf")
        # Los textos a la izquierda no deben tocar el borde
        xfs = [re.sub(r'<alignment (?=[^>]*wrapText="1")(?=[^>]*vertical="center")(?![^>]*horizontal)',
                      '<alignment horizontal="left" ', x) for x in xfs]
        self._guardar_bloque("cellXfs", bloque, [
            re.sub(r'horizontal="left"(?![^>]*indent)', 'horizontal="left" indent="1"', x) for x in xfs])

    def estilos_con_formato(self, num_fmt):
        return [i for i, x in enumerate(self._bloque("cellXfs", "xf")[1]) if f'numFmtId="{num_fmt}"' in x]

    def cambiar_estilo(self, indice, formato=None, fondo=None, tam=None, alinear=None):
        """Cambia un estilo de celda de la plantilla, en todas las celdas que lo usan."""
        cambios = {}
        if formato is not None:
            st = self._texto("xl/styles.xml")
            codigo = escape(formato, {'"': "&quot;"})
            m = re.search(rf'<numFmt numFmtId="(\d+)" formatCode="{re.escape(codigo)}"/>', st)
            if m:
                cambios["numFmtId"] = m.group(1)
            else:
                nuevo = max([163] + [int(n) for n in re.findall(r'<numFmt numFmtId="(\d+)"', st)]) + 1
                self._agregar("numFmts", "numFmt", f'<numFmt numFmtId="{nuevo}" formatCode="{codigo}"/>')
                cambios["numFmtId"] = nuevo
            cambios["applyNumberFormat"] = 1
        if fondo is not None:
            cambios["fillId"] = self._agregar("fills", "fill", '<fill><patternFill patternType="solid"><fgColor rgb="'
                                              f'{fondo}"/><bgColor indexed="64"/></patternFill></fill>')
            cambios["applyFill"] = 1
        bloque, xfs = self._bloque("cellXfs", "xf")
        x = xfs[indice]
        if tam is not None:
            fuente = self._bloque("fonts", "font")[1][int(re.search(r'fontId="(\d+)"', x).group(1))]
            cambios["fontId"] = self._agregar("fonts", "font", re.sub(r'<sz val="[^"]*"/>', f'<sz val="{tam}"/>', fuente))
        apertura = re.match(r"<xf[^>]*?(?=/?>)", x).group(0)
        for k, v in cambios.items():
            apertura = re.sub(rf'\s{k}="[^"]*"', "", apertura) + f' {k}="{v}"'
        alineacion = re.search(r"<alignment[^>]*/>", x)
        alineacion = alineacion.group(0) if alineacion else ""
        if alinear is not None:
            alineacion = "<alignment " + " ".join(f'{k}="{v}"' for k, v in alinear.items()) + "/>"
            apertura = re.sub(r'\sapplyAlignment="[^"]*"', "", apertura) + ' applyAlignment="1"'
        xfs[indice] = f"{apertura}>{alineacion}</xf>" if alineacion else f"{apertura}/>"
        self._guardar_bloque("cellXfs", bloque, xfs)

    def estilo_nuevo(self, letra, tam, negrita=False, fondo=None, borde=False, alinear=None):
        """Agrega un estilo de celda propio y devuelve su índice."""
        fuente = self._agregar("fonts", "font", f"<font>{'<b/>' if negrita else ''}<sz val=\"{tam}\"/>"
                               f'<color rgb="FF000000"/><name val="{letra}"/></font>')
        relleno = 0 if fondo is None else self._agregar(
            "fills", "fill", f'<fill><patternFill patternType="solid"><fgColor rgb="{fondo}"/>'
            '<bgColor indexed="64"/></patternFill></fill>')
        lados = "".join(f'<{k} style="thin"><color rgb="FF000000"/></{k}>' for k in ("left", "right", "top", "bottom"))
        marco = self._agregar("borders", "border", f"<border>{lados}<diagonal/></border>") if borde else 0
        alineacion = " ".join(f'{k}="{v}"' for k, v in (alinear or {}).items())
        return self._agregar("cellXfs", "xf", f'<xf numFmtId="0" fontId="{fuente}" fillId="{relleno}" borderId="{marco}" '
                             'xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
                             f"<alignment {alineacion}/></xf>")

    # --- hojas del libro -----------------------------------------------------------
    def ocultar(self, nombre):
        """La hoja queda fuera de la vista y de la impresión, como las que la plantilla ya trae ocultas."""
        wb = re.sub(rf'(<sheet name="{re.escape(escape(nombre))}" sheetId="\d+")(?: state="\w+")?',
                    r'\1 state="hidden"', self._texto("xl/workbook.xml"))
        # LibreOffice imprime las hojas ocultas que tienen área de impresión
        wb = re.sub(rf'<definedName name="_xlnm.Print_Area" localSheetId="{self.indices[nombre]}"[^>]*>[^<]*</definedName>',
                    "", wb)
        self._partes["xl/workbook.xml"] = wb.encode("utf-8")

    def agregar_hoja(self, nombre, antes_de, logo_de):
        """Hoja en blanco delante de `antes_de`, con las mismas imágenes que la hoja `logo_de`."""
        n = 1 + max(int(x) for p in self._orden for x in re.findall(r"xl/worksheets/sheet(\d+)\.xml$", p))
        k = 1 + max(int(x) for p in self._orden for x in re.findall(r"xl/drawings/drawing(\d+)\.xml$", p))
        hoja, dibujo, origen = f"xl/worksheets/sheet{n}.xml", f"xl/drawings/drawing{k}.xml", self._dibujo(logo_de)
        rels = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        encabezado = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        nuevas = {
            hoja: f'{encabezado}<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{rels}">'
                  '<dimension ref="A1"/><sheetViews><sheetView workbookViewId="0"/></sheetViews>'
                  '<sheetFormatPr defaultRowHeight="15"/><sheetData/><pageMargins left="0.25" right="0.25" top="0.75" '
                  'bottom="0.75" header="0.2" footer="0.2"/><drawing r:id="rId1"/></worksheet>',
            f"xl/worksheets/_rels/sheet{n}.xml.rels":
                f'{encabezado}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{rels}/drawing" Target="../drawings/drawing{k}.xml"/></Relationships>',
            dibujo: self._texto(origen),
            f"xl/drawings/_rels/drawing{k}.xml.rels":
                self._texto(origen.replace("drawings/", "drawings/_rels/") + ".rels")}
        for parte, xml in nuevas.items():
            self._partes[parte] = xml.encode("utf-8")
            self._orden.append(parte)
        tipos = "application/vnd.openxmlformats-officedocument."
        self._partes["[Content_Types].xml"] = self._texto("[Content_Types].xml").replace(
            "</Types>", f'<Override PartName="/{hoja}" ContentType="{tipos}spreadsheetml.worksheet+xml"/>'
            f'<Override PartName="/{dibujo}" ContentType="{tipos}drawing+xml"/></Types>').encode("utf-8")
        self._partes["xl/_rels/workbook.xml.rels"] = self._texto("xl/_rels/workbook.xml.rels").replace(
            "</Relationships>", f'<Relationship Id="rIdHoja{n}" Type="{rels}/worksheet" '
            f'Target="worksheets/sheet{n}.xml"/></Relationships>').encode("utf-8")

        wb, lugar = self._texto("xl/workbook.xml"), self.indices[antes_de]
        # Los nombres definidos señalan su hoja por posición: los de las siguientes se corren una
        wb = re.sub(r'localSheetId="(\d+)"',
                    lambda m: f'localSheetId="{int(m.group(1)) + (int(m.group(1)) >= lugar)}"', wb)
        libre = 1 + max(int(x) for x in re.findall(r'sheetId="(\d+)"', wb))
        siguiente = f'<sheet name="{escape(antes_de)}"'
        wb = wb.replace(siguiente, f'<sheet name="{escape(nombre)}" sheetId="{libre}" r:id="rIdHoja{n}"/>{siguiente}', 1)
        self._partes["xl/workbook.xml"] = wb.encode("utf-8")
        self.indices = {h: i + (i >= lugar) for h, i in self.indices.items()}
        self.indices[nombre], self.rutas[nombre] = lugar, hoja
        # El resumen del archivo lista las hojas de la plantilla: Excel lo vuelve a escribir al guardar
        self._partes["docProps/app.xml"] = re.sub(r"<(HeadingPairs|TitlesOfParts)>.*?</\1>", "",
                                                  self._texto("docProps/app.xml"), flags=re.S).encode("utf-8")
        return self.hoja(nombre)

    # --- imágenes y vista del libro ----------------------------------------------
    def _dibujo(self, hoja):
        ruta = self.rutas[hoja]
        rels = self._texto(ruta.replace("worksheets/", "worksheets/_rels/") + ".rels")
        return "xl/drawings/" + re.search(r"drawings/(drawing\d+\.xml)", rels).group(1)

    def anclar_imagenes(self, hoja, imagenes):
        """
        Fija cada imagen a una celda con su tamaño propio, sin deformarla.
        {rId: (columna desde 0, fila desde 0, dx, dy, ancho, alto, recorte)}, medidas en puntos;
        recorte: (izquierda, arriba, derecha, abajo) en % de la imagen, o None.
        """
        parte = self._dibujo(hoja)

        def fijar(m):
            r_id = re.search(r'r:embed="(\w+)"', m.group(0))
            if not r_id or r_id.group(1) not in imagenes:
                return m.group(0)
            col, fila, dx, dy, ancho, alto, recorte = imagenes[r_id.group(1)]
            dx, dy, ancho, alto = (round(p * 12700) for p in (dx, dy, ancho, alto))
            cuerpo = re.sub(r"<xdr:from>.*?</xdr:from>\s*(?:<xdr:to>.*?</xdr:to>|<xdr:ext [^>]*/>)", "", m.group(2),
                            flags=re.S)
            cuerpo = re.sub(r'<a:ext cx="\d+" cy="\d+"', f'<a:ext cx="{ancho}" cy="{alto}"', cuerpo)
            if recorte:
                lados = " ".join(f'{k}="{v * 1000}"' for k, v in zip("ltrb", recorte))
                cuerpo = re.sub(r"<a:srcRect[^>]*/>", "", cuerpo)
                cuerpo = cuerpo.replace("<a:stretch>", f"<a:srcRect {lados}/><a:stretch>", 1)
            return (f"<xdr:oneCellAnchor><xdr:from><xdr:col>{col}</xdr:col><xdr:colOff>{dx}</xdr:colOff><xdr:row>{fila}"
                    f'</xdr:row><xdr:rowOff>{dy}</xdr:rowOff></xdr:from><xdr:ext cx="{ancho}" cy="{alto}"/>{cuerpo}'
                    "</xdr:oneCellAnchor>")
        self._partes[parte] = re.sub(r"<xdr:(oneCellAnchor|twoCellAnchor)[^>]*>(.*?)</xdr:\1>", fijar,
                                     self._texto(parte), flags=re.S).encode("utf-8")

    def quitar_imagen(self, hoja, r_id):
        """Quita una imagen de la hoja y su archivo, si ninguna otra lo usa."""
        parte = self._dibujo(hoja)
        rels = parte.replace("drawings/", "drawings/_rels/") + ".rels"
        archivo = re.search(rf'<Relationship [^>]*Id="{r_id}"[^>]*Target="\.\./([^"]+)"[^>]*/>', self._texto(rels))
        self._partes[parte] = re.sub(
            r"<xdr:(oneCellAnchor|twoCellAnchor)[^>]*>.*?</xdr:\1>",
            lambda m: "" if f'r:embed="{r_id}"' in m.group(0) else m.group(0), self._texto(parte), flags=re.S).encode("utf-8")
        self._partes[rels] = self._texto(rels).replace(archivo.group(0), "").encode("utf-8")
        media = archivo.group(1)
        if not any(f'"../{media}"' in self._texto(p) for p in self._orden if p.endswith(".rels")):
            self._orden.remove(f"xl/{media}")
            del self._partes[f"xl/{media}"]

    def abrir_en_la_primera_hoja(self):
        wb = re.sub(r'\s(?:activeTab|firstSheet)="\d+"', "", self._texto("xl/workbook.xml"))
        self._partes["xl/workbook.xml"] = wb.encode("utf-8")

    def propiedades(self, **campos):
        """Ajusta docProps/core.xml (p. ej. lastModifiedBy='SPAE')."""
        core = self._texto("docProps/core.xml")
        for campo, valor in campos.items():
            etiqueta = {"lastModifiedBy": "cp:lastModifiedBy", "creator": "dc:creator"}[campo]
            core = re.sub(rf"<{etiqueta}>[^<]*</{etiqueta}>", f"<{etiqueta}>{escape(valor)}</{etiqueta}>", core)
        core = re.sub(r"<cp:lastPrinted>[^<]*</cp:lastPrinted>", "", core)
        self._partes["docProps/core.xml"] = core.encode("utf-8")

    def cadenas_compartidas_sin_uso(self):
        """Vacía los textos de sharedStrings que ninguna celda usa (pueden contener datos viejos)."""
        nombre = "xl/sharedStrings.xml"
        if nombre not in self._partes:
            return 0
        usados = set()
        for hoja_nombre, ruta in self.rutas.items():
            xml = self._hojas[hoja_nombre].to_xml() if hoja_nombre in self._hojas else self._texto(ruta)
            for m in re.finditer(r'<c [^>]*t="s"[^>]*>\s*<v>(\d+)</v>', xml):
                usados.add(int(m.group(1)))
        ss = self._texto(nombre)
        contador = iter(range(10 ** 9))
        vaciados = []

        def vaciar(m):
            i = next(contador)
            if i in usados:
                return m.group(0)
            vaciados.append(i)
            return "<si><t></t></si>"
        ss = re.sub(r"<si>.*?</si>|<si/>", vaciar, ss, flags=re.S)
        self._partes[nombre] = ss.encode("utf-8")
        return len(vaciados)

    def guardar(self, ruta):
        for nombre, hoja in self._hojas.items():
            self._partes[self.rutas[nombre]] = hoja.to_xml().encode("utf-8")

        # Recalcular al abrir: sin valores en caché y con fullCalcOnLoad
        for nombre in self.rutas.values():
            xml = self._partes[nombre].decode("utf-8")
            xml = re.sub(r"(</f>|<f [^>]*/>)<v>[^<]*</v>", r"\1", xml)
            self._partes[nombre] = xml.encode("utf-8")
        wb = self._texto("xl/workbook.xml")
        # Excel guarda la carpeta donde estaba el archivo: no debe viajar en los documentos generados
        wb = re.sub(r"<mc:AlternateContent[^>]*>\s*<mc:Choice[^>]*>\s*<x15ac:absPath[^>]*/>\s*"
                    r"</mc:Choice>\s*</mc:AlternateContent>", "", wb)
        if "<calcPr" in wb:
            wb = re.sub(r"<calcPr([^>]*?)/>", lambda m: "<calcPr" + re.sub(r'\s*fullCalcOnLoad="[^"]*"', "", m.group(1))
                        + ' fullCalcOnLoad="1"/>', wb)
        else:
            wb = wb.replace("</workbook>", '<calcPr fullCalcOnLoad="1"/></workbook>')
        self._partes["xl/workbook.xml"] = wb.encode("utf-8")

        # calcChain.xml queda desactualizado: se elimina junto con sus referencias
        if "xl/calcChain.xml" in self._partes:
            del self._partes["xl/calcChain.xml"]
            self._orden.remove("xl/calcChain.xml")
            for parte, patron in (("[Content_Types].xml", r'<Override PartName="/xl/calcChain.xml"[^>]*/>'),
                                  ("xl/_rels/workbook.xml.rels", r'<Relationship [^>]*Target="[^"]*calcChain.xml"[^>]*/>')):
                self._partes[parte] = re.sub(patron, "", self._texto(parte)).encode("utf-8")

        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            for nombre in self._orden:
                z.writestr(nombre, self._partes[nombre])
