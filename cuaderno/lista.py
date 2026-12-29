"""
Lee la lista de estudiantes de un Excel (.xlsx): el «Reporte general de asistencia» de INATEC, la hoja
Asistencia de un Cuaderno Docente o cualquier tabla con columnas de nombre y cédula. No modifica el archivo.
"""
import re
import unicodedata
import zipfile
from datetime import date, timedelta
from xml.etree import ElementTree

from cuaderno.xlsx import separar

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_BYTES = 30_000_000
PARTICULAS = {"DE", "DEL", "LA", "LAS", "LOS", "SAN", "SANTA", "Y"}
MARCAS = {"P": "P", "✅": "P", "A": "A", "❌": "A", "T": "T", "E": "E", "J": "J"}


class ListaInvalida(Exception):
    """El archivo no se puede leer o no contiene una lista de estudiantes."""


def _llano(texto):
    """Minúsculas, sin tildes ni signos: 'N° ÚNICO' -> 'n unico'."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", str(texto or "").lower())
                         if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9ñ ]", " ", sin_tildes).split())


def _leer_xml(z, nombre):
    if z.getinfo(nombre).file_size > MAX_BYTES:
        raise ListaInvalida("El archivo es demasiado grande para ser una lista de estudiantes.")
    contenido = z.read(nombre)
    if b"<!DOCTYPE" in contenido[:2000]:
        raise ListaInvalida("El archivo no es un Excel válido.")
    return ElementTree.fromstring(contenido)


def _hojas(ruta):
    """[(nombre, {fila: {columna: texto}})] de las hojas visibles."""
    def texto(nodo):
        return "".join(t.text or "" for t in nodo.iter(_M + "t"))
    with zipfile.ZipFile(ruta) as z:
        nombres = z.namelist()
        cadenas = [texto(si) for si in _leer_xml(z, "xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in nombres else []
        destinos = {r.get("Id"): r.get("Target") for r in _leer_xml(z, "xl/_rels/workbook.xml.rels")}
        salida = []
        for hoja in _leer_xml(z, "xl/workbook.xml").iter(_M + "sheet"):
            destino = destinos.get(hoja.get(_R), "")
            destino = destino[1:] if destino.startswith("/") else "xl/" + destino
            if hoja.get("state") in ("hidden", "veryHidden") or destino not in nombres:
                continue
            filas = {}
            for c in _leer_xml(z, destino).iter(_M + "c"):
                v, en_linea = c.find(_M + "v"), c.find(_M + "is")
                if en_linea is not None:
                    valor = texto(en_linea)
                elif v is None or v.text is None:
                    continue
                else:
                    valor = cadenas[int(v.text)] if c.get("t") == "s" else v.text
                if valor.strip() and c.get("r"):
                    col, fila = separar(c.get("r"))
                    filas.setdefault(fila, {})[col] = valor.strip()
            salida.append((hoja.get("name"), filas))
        return salida


def _columnas(fila):
    """{campo: columna} según los títulos, o None si la fila no es el encabezado de una lista."""
    campos = {}
    for col, titulo in sorted(fila.items()):
        t = _llano(titulo)
        campo = ("carnet" if "unico" in t or "carnet" in t or "carne" in t.split() else
                 "cedula" if "cedula" in t or t in ("dni", "identificacion", "no de identidad") else
                 "apellidos" if t.startswith("apellido") else
                 "nombres" if t in ("nombres", "nombre") else
                 "completo" if "nombre" in t or t in ("estudiante", "participante", "alumno") else
                 "telefono" if t.startswith(("telefono", "celular", "movil")) else
                 "sexo" if t in ("sexo", "genero") else
                 "estado" if t.startswith("estado") else None)
        if campo:
            campos.setdefault(campo, col)
    if "nombres" in campos and "apellidos" not in campos:
        campos.setdefault("completo", campos.pop("nombres"))
    tiene_nombre = "completo" in campos or "nombres" in campos
    return campos if tiene_nombre and "cedula" in campos else None


def _fecha_titulo(texto, referencia):
    """Fecha de una columna de asistencia. '13/10' no trae año: se toma el más cercano antes de la referencia."""
    try:
        if re.fullmatch(r"\d{5}(\.0+)?", texto) and 40000 < float(texto) < 70000:
            return date(1899, 12, 30) + timedelta(days=int(float(texto)))
        if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", texto):
            return date(*map(int, m.groups()))
        if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", texto):
            dia, mes, anio = int(m[1]), int(m[2]), m[3]
            if anio:
                return date(int(anio), mes, dia)
            f = date(referencia.year, mes, dia)
            return f if f <= referencia else date(referencia.year - 1, mes, dia)
    except ValueError:
        pass
    return None


def separar_nombre(completo):
    """
    'MARIA DE LOS ANGELES LOPEZ RUIZ' -> ('MARIA DE LOS ANGELES', 'LOPEZ RUIZ').
    Es una estimación: dos apellidos (uno si solo hay dos palabras), con «de», «la»... unidas a la que sigue.
    """
    partes, pendiente = [], []
    for palabra in completo.upper().split():
        pendiente.append(palabra)
        if palabra not in PARTICULAS:
            partes.append(" ".join(pendiente))
            pendiente = []
    if pendiente:
        partes.append(" ".join(pendiente))
    corte = 1 if len(partes) <= 3 else len(partes) - 2
    return " ".join(partes[:corte]), " ".join(partes[corte:])


def limpiar_cedula(texto):
    """Sin guiones ni espacios, como la guarda la base. '' si no parece una cédula ni una partida."""
    original = str(texto or "").strip().upper()
    t = re.sub(r"[\s-]", "", original)
    if re.fullmatch(r"\d{13}[A-Z]", t):
        return t
    # Con forma de cédula pero dígitos de más o de menos: está mal escrita, no es una partida
    if re.fullmatch(r"\d+[A-Z]", t) or re.fullmatch(r"\d+-\d+-\w+", original):
        return ""
    return t if 8 <= len(t) <= 15 and t.isalnum() and t.isascii() else ""


def leer(ruta, hoy=None):
    """
    {"codigo": str, "fechas": [date], "estudiantes": [dict]}. Cada estudiante: cedula, nombres, apellidos,
    telefono, sexo ('F', 'M' o None), activo, carnet y marcas {date: 'P'|'A'|'T'|'E'|'J'}.
    """
    try:
        hojas = _hojas(ruta)
    except ListaInvalida:
        raise
    except (OSError, KeyError, IndexError, ValueError, zipfile.BadZipFile, ElementTree.ParseError) as e:
        raise ListaInvalida("No se pudo leer el archivo. Debe ser un Excel .xlsx "
                            "(si es .xls o .csv, guárdelo como .xlsx) y no tener contraseña.") from e
    for _, filas in hojas:
        for n in sorted(filas)[:40]:
            campos = _columnas(filas[n])
            if campos:
                lista = _leer_tabla(filas, n, campos, hoy or date.today())
                if lista["estudiantes"]:
                    return lista
    raise ListaInvalida("No se encontró una lista de estudiantes. "
                        "El archivo debe tener una fila de títulos con el nombre y la cédula.")


def _leer_tabla(filas, encabezado, campos, hoy):
    codigo, referencia = "", hoy
    for n in sorted(f for f in filas if f < encabezado):
        celdas = [filas[n][c] for c in sorted(filas[n])]
        for titulo, valor in zip(celdas, celdas[1:]):
            if _llano(titulo) in ("codigo", "grupo", "codigo de grupo", "codigo del grupo") and re.search(r"\d", valor):
                codigo = codigo or valor
            if _llano(titulo).startswith("generado") and (m := re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", valor)):
                referencia = date(int(m[3]), int(m[2]), int(m[1]))
    usadas = set(campos.values())
    fechas = {c: f for c, t in filas[encabezado].items() if c not in usadas
              and (f := _fecha_titulo(t, referencia))}

    sexos = {_llano(filas[n].get(campos.get("sexo"), "")) for n in filas if n > encabezado}
    mujer_hombre = "h" in sexos and "f" not in sexos  # M/H: la M es de mujer

    estudiantes = []
    for n in sorted(f for f in filas if f > encabezado):
        fila = filas[n]
        def v(campo):
            return fila.get(campos.get(campo), "")
        if "completo" in campos and v("completo"):
            nombres, apellidos = separar_nombre(v("completo"))
        else:
            nombres, apellidos = (" ".join(v(c).upper().split()) for c in ("nombres", "apellidos"))
        # Notas al pie y totales no tienen cédula ni son una fila de la tabla
        if not nombres or not (v("cedula") or len(fila) >= 3):
            continue
        s = _llano(v("sexo"))
        sexo = ("F" if s in ("f", "femenino", "mujer") or (s == "m" and mujer_hombre) else
                "M" if s in ("m", "masculino", "hombre", "h", "v", "varon") else None)
        estudiantes.append({
            "cedula": limpiar_cedula(v("cedula")), "cedula_original": v("cedula"),
            "nombres": nombres, "apellidos": apellidos,
            "telefono": re.sub(r"\.0$", "", v("telefono")), "sexo": sexo,
            "activo": not _llano(v("estado")).startswith(("baja", "retir", "desert", "inactiv", "aband")),
            "carnet": re.sub(r"\.0$", "", v("carnet")),
            "marcas": {f: MARCAS[fila[c].upper()] for c, f in fechas.items() if fila.get(c, "").upper() in MARCAS},
        })
    con_marcas = sorted({f for e in estudiantes for f in e["marcas"]})
    return {"codigo": codigo, "fechas": con_marcas, "estudiantes": estudiantes}
