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
