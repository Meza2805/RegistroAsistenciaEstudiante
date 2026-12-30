"""
Lista de cotejo y escala estimativa: la nota sale de lo que se marca en cada criterio.

Son opcionales y se activan en cada evaluación al escribirle criterios. Sin interfaz ni base de datos.

    Lista de cotejo:   cada criterio vale 1 (Sí) o 0 (No).   nota = Sí / criterios × puntos de la evaluación
    Escala estimativa: cada criterio vale de 1 a 10.         nota = suma / (10 × criterios) × puntos
"""
from cuaderno import estilo
from cuaderno.xlsx import num_a_col

COTEJO, ESCALA = "Lista de cotejo", "Escala estimativa"
TIPOS = [COTEJO, ESCALA]
MAX_CRITERIOS = 10
NIVELES = [("E", "Excelente", 10, 10), ("MB", "Muy bueno", 7, 9), ("B", "Bueno", 2, 6), ("D", "Deficiente", 1, 1)]


def nivel(valor):
    """Índice en NIVELES del nivel que corresponde a un valor de 1 a 10."""
    return next(i for i, (_, _, desde, _) in enumerate(NIVELES) if valor >= desde)


def valido(tipo, valor):
    return valor in ((0, 1) if tipo == COTEJO else range(1, 11))


def nota(tipo, valores, puntos):
    """Nota con todos los criterios marcados; None si falta alguno."""
    if not valores or any(v is None for v in valores):
        return None
    return round(sum(valores) / (len(valores) * (1 if tipo == COTEJO else 10)) * puntos, 2)


# ---------------------------------------------------------------------------
# Hoja del Excel
# ---------------------------------------------------------------------------

def nombre_hoja(unidad, orden):
    return f"UD{unidad['numero']}-ACT{orden}"


def agregar(lb, d, u, estilos):
    """Una hoja por cada evaluación de la unidad con criterios. {id_evaluacion: {id_estudiante: celda de la nota}}"""
    return {ev["id"]: _hoja(lb, d, u, ev, nombre_hoja(u, k), estilos)
            for k, ev in enumerate(u["evaluaciones"], 1) if ev.get("criterios")}


def _hoja(lb, d, u, ev, nombre, estilos):
    h = lb.agregar_hoja(nombre, "Calificaciones Detalle", "Portada")
    cotejo, criterios, n = ev["instrumento"] == COTEJO, ev["criterios"], len(ev["criterios"])
    por = 2 if cotejo else 4  # Columnas de cada criterio
    col_nota = 3 + n * por + (2 if cotejo else 0)
    ancho = 11 if cotejo else 5.5
    h.anchos({1: 6, 2: 42, **{c: ancho for c in range(3, 3 + n * por)},
              **({col_nota - 2: 7, col_nota - 1: 7} if cotejo else {}), col_nota: 12})
    ultima = num_a_col(col_nota)
    libre = n * por * ancho + (26 if cotejo else 12)  # Ancho a la derecha de los nombres

    def poner(f, desde, hasta, tipo, valor=None, formula=None, f2=None):
        for fila in range(f, (f2 or f) + 1):
            for c in range(desde, hasta + 1):
                h.set(f"{num_a_col(c)}{fila}", None, estilo=estilos[tipo])
        h.set(f"{num_a_col(desde)}{f}", valor, formula=formula)
        if desde != hasta or f2:
            h.combinar(f"{num_a_col(desde)}{f}:{num_a_col(hasta)}{f2 or f}")

    poner(1, 1, 2, "centro", f2=2)
    poner(1, 3, col_nota, "titulo", "DIRECCIÓN GENERAL DE FORMACIÓN PROFESIONAL")
    poner(2, 3, col_nota, "titulo", ev["instrumento"].upper())
    for f in (1, 2):
        h.alto(f, max(32, estilo.alto_texto("DIRECCIÓN GENERAL DE FORMACIÓN PROFESIONAL", libre, 14)))
    fecha = f"{ev['fecha']:%d/%m/%Y}" if ev.get("fecha") else ""
    filas = [("Centro Tecnológico", None, "C5", d.get("centro_tecnologico")),
             ("Nivel de Competencia/ Modo de Formación", None, "C6", d.get("nivel_formacion")),
             ("Carrera Técnica / Curso", None, "C7", d.get("carrera_curso")),
             ("Módulo Formativo / Asignatura", None, "C8", d.get("modulo_formativo")),
             ("Código de Grupo", None, "C9", ""), ("Turno", None, "C10", ""), ("Fecha", fecha, None, ""),
             ("Unidad", f"UD{u['numero']}. {u['nombre']}", None, None), ("Saber/es", ev.get("saberes"), None, None),
             ("Actividad a evaluar", ev["nombre"], None, None), ("Puntaje", f"{ev['puntos']:g} pts", None, None)]
    f = 4
    for rotulo, valor, celda, texto in filas:
        poner(f, 1, 2, "rotulo", rotulo)
        poner(f, 3, col_nota, "texto", valor, formula=f"Portada!{celda}" if celda else None)
        h.alto(f, estilo.alto_texto(valor if texto is None else texto, libre, 10, 20))
        f += 1

    # Encabezado de la tabla
    enc = f + 1
    poner(enc, 1, 1, "columna", "N°", f2=enc + 1)
    poner(enc, 2, 2, "columna", "Nombres y Apellidos", f2=enc + 1)
    for k, c in enumerate(criterios):
        c0 = 3 + k * por
        poner(enc, c0, c0 + por - 1, "criterio", c["texto"])
        for j, t in enumerate(("Sí", "No") if cotejo else [x[0] for x in NIVELES]):
            poner(enc + 1, c0 + j, c0 + j, "columna", t)
    if cotejo:
        poner(enc, col_nota - 2, col_nota - 1, "columna", "Cantidad")
        poner(enc + 1, col_nota - 2, col_nota - 2, "columna", "Sí")
        poner(enc + 1, col_nota - 1, col_nota - 1, "columna", "No")
    poner(enc, col_nota, col_nota, "columna", f"Nota final ({ev['puntos']:g})", f2=enc + 1)
    h.alto(enc, max(48, *[estilo.alto_texto(c["texto"], por * ancho, 9) for c in criterios]))
    h.alto(enc + 1, 20)

    celdas = {}
    f = enc + 2
    a, z = "C", num_a_col(2 + n * por)
    for i, e in enumerate(d["estudiantes"], 1):
        poner(f, 1, 1, "centro", i)
        poner(f, 2, 2, "texto", e["nombre"])
        for k, c in enumerate(criterios):
            valor = ev["marcas"].get((c["id"], e["id"]))
            for j in range(por):
                poner(f, 3 + k * por + j, 3 + k * por + j, "centro")
            if valor is not None:
                j = (0 if valor else 1) if cotejo else nivel(valor)
                h.set(f"{num_a_col(3 + k * por + j)}{f}", "X" if cotejo else valor)
        if cotejo:
            si, no = num_a_col(col_nota - 2), num_a_col(col_nota - 1)
            for destino, desde in ((si, 3), (no, 4)):
                suyas = ",".join(f"{num_a_col(desde + 2 * k)}{f}" for k in range(n))
                h.set(f"{destino}{f}", None, estilo=estilos["centro"], formula=f"COUNTA({suyas})")
            formula = f'IF({si}{f}+{no}{f}<{n},"",ROUND({si}{f}/{n}*{ev["puntos"]:g},2))'
        else:
            formula = f'IF(COUNT({a}{f}:{z}{f})<{n},"",ROUND(SUM({a}{f}:{z}{f})/{10 * n}*{ev["puntos"]:g},2))'
        h.set(f"{ultima}{f}", None, estilo=estilos["nota"], formula=formula)
        h.alto(f, estilo.alto_texto(e["nombre"], 42, 10, 20))
        if all(ev["marcas"].get((c["id"], e["id"])) is not None for c in criterios):
            celdas[e["id"]] = f"'{nombre}'!{ultima}{f}"
        f += 1

    if not cotejo:
        f += 1
        poner(f, 1, col_nota, "texto", "Escala: " + ";  ".join(
            f"{s} ({t}) = {lo if lo == hi else f'{hi} a {lo}'}" for s, t, lo, hi in NIVELES)
            + ". La nota es la suma de los criterios llevada al puntaje de la actividad.")
        h.alto(f, 32)
    f += 3
    medio = max(4, col_nota - max(3, round(col_nota * .45)))
    poner(f, 1, 2, "centro", formula="Portada!C13")
    poner(f, medio, col_nota, "centro")
    poner(f + 1, 1, 2, "columna", "Nombre y Firma del Docente/ Facilitador")
    poner(f + 1, medio, col_nota, "columna", "Nombre y Firma del Responsable Inmediato del Docente/ Facilitador")
    h.alto(f, 36)
    h.alto(f + 1, 48)

    lb.anclar_imagenes(nombre, {"rId1": (0, 0, 80, 6, 92, 52, estilo.RECORTE)})
    lb.nombre_definido("_xlnm.Print_Area", nombre, f"'{nombre}'!$A$1:${ultima}${f + 1}")
    lb.nombre_definido("_xlnm.Print_Titles", nombre, f"'{nombre}'!${enc}:${enc + 1}")
    h.vista(100)
    h.pagina("portrait" if n <= 3 else "landscape", pie=estilo.PAGINA)
    return celdas
