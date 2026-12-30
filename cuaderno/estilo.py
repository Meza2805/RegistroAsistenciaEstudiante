"""
Presentación del Cuaderno Docente: letra, fechas, anchos, altos, impresión y vista de cada hoja.

No cambia los textos, las secciones ni los colores del formato oficial de INATEC; solo cómo se leen e imprimen.
`preparar` se llama antes de llenar la plantilla y `terminar` después, cuando ya se conocen los textos y las filas.
"""
import math
import re
import textwrap

from cuaderno.xlsx import num_a_col

LETRA = "Arial"  # La plantilla mezcla Courier New, Calibri y Arial; Courier impresa sale muy fina
DORADO, GRIS = "FFFFE598", "FFEDEDED"
FECHA = "dd/mm/yyyy"
FECHA_LARGA = '[$-C0A]dddd\\ dd/mm/yyyy'  # En español aunque Office esté en inglés
PIE_OFICIAL = "&LRevisión N°: 1&CFecha de Aprobación: 20/01/2020"
PAGINA = "&RPágina &P de &N"
RECORTE = (11, 22, 13, 27)  # El logo de INATEC trae mucho margen blanco y salía estirado
CENTRO = {"horizontal": "center", "vertical": "center", "wrapText": 1}


def alto_texto(texto, ancho, puntos, minimo=0):
    """Alto de fila (en puntos) para que `texto` quepa en `ancho` unidades de columna con letra de `puntos`."""
    por_linea = max(4, int((ancho - 2) * 5.25 / (puntos * 0.54)))
    lineas = sum(max(1, len(textwrap.wrap(p, por_linea))) for p in str(texto or "").split("\n"))
    return min(409, max(minimo, math.ceil(lineas * puntos * 1.22 + 8)))  # 409: máximo de Excel


def preparar(lb, sesiones):
    lb.letra(LETRA)
    lb.cambiar_estilo(130, formato="[$-C0A]ddd\\ dd/mm" if sesiones <= 20 else "dd/mm")  # Fechas de Asistencia
    for i in (128, 129):
        lb.cambiar_estilo(i, formato=FECHA_LARGA, alinear=CENTRO)
    for i in lb.estilos_con_formato(14):  # Fecha corta del sistema: en un Office en inglés salía mes/día
        lb.cambiar_estilo(i, formato=FECHA)
    for i in (78, 79):  # Encabezado «No.», azul en la plantilla
        lb.cambiar_estilo(i, fondo=DORADO)
    for i in (53, 74, 83, 380):  # Marcas de asistencia, «No» del plan y números de lista
        lb.cambiar_estilo(i, alinear=CENTRO)
    for i in (84, 85, 86):
        lb.cambiar_estilo(i, tam=9)
    for i in range(380, 387):  # Estudiantes retirados, amarillo intenso en la plantilla
        lb.cambiar_estilo(i, fondo=GRIS)
    for i in (381, 382):
        lb.cambiar_estilo(i, alinear={"horizontal": "left", "vertical": "center", "indent": 1, "wrapText": 1})
    for i in (97, 98, 99):  # Ponderación de cada unidad
        lb.cambiar_estilo(i, formato="0%", alinear={"horizontal": "center", "vertical": "center"})
    for i in (47, 46, 173):  # Respuestas de la Portada: todas a la izquierda
        lb.cambiar_estilo(i, alinear={"horizontal": "left", "vertical": "center", "indent": 1})
    for i in (172, 169, 166):
        lb.cambiar_estilo(i, tam=11)
    lb.cambiar_estilo(387, alinear={"horizontal": "left", "indent": 1})  # Evento, en Asistencia


def terminar(lb, d, info):
    _portada(lb)
    _plan(lb, d, info["plan"])
    if not d.get("logo_innovacion"):  # La plantilla trae el logo de un centro en particular
        lb.quitar_imagen("Asistencia", "rId3")
    if info["asistencia"]:
        _asistencia(lb, d, info["asistencia"])
    _detalle(lb, d, info["detalle"])
    _modulo(lb, d, info["modulo"])
    _informe(lb, d)
    _valoracion(lb, d)
    lb.abrir_en_la_primera_hoja()


def _portada(lb):
    h = lb.hoja("Portada")
    lb.anclar_imagenes("Portada", {"rId1": (0, 0, 9, 8, 132, 73, RECORTE)})
    h.vista(100, activa=True)
    h.pagina("landscape", escala=108, pie=PIE_OFICIAL + PAGINA)


def _plan(lb, d, p):
    h = lb.hoja("Plan Calendario")
    h.anchos({1: 34, 2: 84, 3: 20, 4: 44, 5: 20, 6: 20, 7: 26, 8: 26, 9: 26, 10: 40, 11: 14, 12: 14})
    for f in (1, 2):
        h.alto(f, 45)
    lb.anclar_imagenes("Plan Calendario", {"rId1": (1, 0, 25, 5, 141, 80, RECORTE)})
    # El horario va debajo de cada día y ahora ocupa dos renglones
    h.alto(10, alto_texto(d.get("horario"), 20, 18, 34.5))
    f = p["inicio"]
    for u in d["unidades"]:
        actividades = u["actividades"] or [{}]
        altos = [max(alto_texto(a.get("actividad"), 84, 18, 36), alto_texto(a.get("incidencias"), 78, 18),
                     alto_texto(a.get("estrategia"), 68, 18)) for a in actividades]
        falta = alto_texto(f"Unidad {u['numero']}00: {u['nombre']}", 34, 18) - sum(altos)
        for k, alto in enumerate(altos):
            h.alto(f + k, alto + max(0, math.ceil(falta / len(altos))))
        f += len(actividades)
    h.vista(55, congelar="A15")
    h.pagina("landscape", pie=PAGINA)
    lb.nombre_definido("_xlnm.Print_Titles", "Plan Calendario", "'Plan Calendario'!$13:$14")


def _asistencia(lb, d, a):
    h = lb.hoja("Asistencia")
    c0, ultima = a["primera_col"], a["ultima_col"]
    ancho = 11 if len(d["sesiones"]) <= 20 else 7
    h.anchos({9: 22, 12: 9, 13: 9, **{c: ancho for c in range(c0, ultima + 1)}})
    for i, e in enumerate(d["estudiantes"]):
        h.alto(11 + i, alto_texto(e["nombre"], 49, 12, 18))
    h.alto(10, 34)
    for f in (1, 2, 3):  # El título, centrado en todo el ancho de la hoja
        h.recombinar(f"A{f}:AD{f}", f"A{f}:{num_a_col(ultima)}{f}")
    h.combinar("Y7:AB7")
    h.limpiar("G9")  # «al» en una columna oculta, repetido con la «a» de al lado
    mover = 0 if ancho == 11 else 2
    lb.anclar_imagenes("Asistencia", {"rId1": (0, 0, 4, 3, 211, 56, None),
                                      "rId2": (ultima - 6 - mover * 2, 0, 4, 4, 100, 53, None) if d.get("logo_innovacion") else
                                      (ultima - 2 - mover, 0, 4, 4, 100, 53, None),
                                      "rId3": (ultima - 4 - mover, 0, 4, 8, 181, 45, None)})
    h.vista(85, congelar=f"{num_a_col(c0)}11")
    h.pagina("landscape", pie=PAGINA, margenes=(0.25, 0.4))
    lb.nombre_definido("_xlnm.Print_Titles", "Asistencia", "Asistencia!$10:$10")


def _detalle(lb, d, a):
    h = lb.hoja("Calificaciones Detalle")
    evaluaciones = [ev for u in d["unidades"] for ev in u["evaluaciones"]]
    ancho = 14 if len(evaluaciones) <= 8 else 11
    h.anchos({1: 6, 2: 16, 3: 14, 4: 14, **{c: ancho for c in range(8, a["col_final"] + 1 + bool(d.get("con_ponderacion")))}})
    h.alto(1, 20)
    h.alto(2, max([44] + [alto_texto(f"{ev['nombre']} ({ev['puntos']:g} Puntos)", ancho, 9) for ev in evaluaciones]
                  + [alto_texto(f"Reforzamiento de {ev['nombre']}", ancho, 9) for ev in a["reforzadas"]]))
    for i, e in enumerate(d["estudiantes"]):
        h.alto(3 + i, alto_texto(e["nombre"], 44, 10, 20))
    if d.get("con_ponderacion") and d.get("con_cualitativa"):
        h.anchos({a["col_final"] + 1: 26})
    final = num_a_col(a["col_final"])
    minima = d.get("nota_minima") or 0
    _color_nota(h, f"{final}3:{final}{2 + len(d['estudiantes'])}", f"{final}3", d,
                [f"N(${c}3)>={minima:g}" for c in a["columnas_unidad"]])
    h.vista(110, congelar="H3")
    h.pagina("landscape", pie=PAGINA)
    lb.nombre_definido("_xlnm.Print_Titles", "Calificaciones Detalle", "'Calificaciones Detalle'!$1:$2")


def _modulo(lb, d, m):
    h = lb.hoja("Calif. por Módulo")
    h.anchos({1: 8, 2: 12, 5: 10, 11: 13, 12: 13})
    for f in (4, 9, 10, 11, 12, 13, 14):
        h.alto(f, 16)
    for i, e in enumerate(d["estudiantes"]):
        h.alto(15 + i, alto_texto(e["nombre"], 45, 9, 26 if d.get("con_cualitativa") else 19.5))
    lb.anclar_imagenes("Calif. por Módulo", {"rId1": (0, 0, 38, 4, 92, 52, RECORTE)})
    # Aquí cada unidad trae ya su aporte: aprueba si llega a la parte que le toca de la nota mínima
    unidades = sum(1 for u in d["unidades"] if u["evaluaciones"])
    _color_nota(h, f"L15:L{14 + len(d['estudiantes'])}", "L15", d,
                [f"N(${c}15)+0.00001>={d.get('nota_minima') or 0:g}*${c}$13" for c in map(num_a_col, range(6, 6 + unidades))])
    h.vista(100)
    h.pagina("portrait", pie=PIE_OFICIAL + PAGINA)


def _informe(lb, d):
    h = lb.hoja("Informe Memoria")

    def ajustar(texto, ancho, fila, otras=(), minimo=45):
        h.alto(fila, max(minimo, alto_texto(texto, ancho, 10) - sum(h.alto_de(f) for f in otras)))
    ajustar(d.get("concl_programacion"), 68, 21, (19, 20))
    ajustar(d.get("concl_asistencia"), 68, 25, (23, 24))
    ajustar(d.get("concl_rendimiento"), 91, 28, (27,))
    ajustar(d.get("concl_incidencias"), 114, 30, minimo=80)
    ajustar(d.get("propuestas_mejora"), 114, 32, minimo=80)
    for f in (4, 8, 12, 13):
        h.alto(f, 17)
    h.set("E34", None, estilo=h.estilo("B34"))  # Al recuadro de la firma le faltaban bordes
    h.set("F34", None, estilo=h.estilo("C34"))
    lb.anclar_imagenes("Informe Memoria", {"rId1": (0, 0, 14, 4, 92, 52, RECORTE)})
    h.vista(100)
    # Cada apartado va en la misma página que su título: 4 (filas 29 y 30) y 5 (filas 31 y 32)
    escala, disponible = 90, (14 - 2 * 0.75) * 72
    corte = next((f for f in (32, 30) if sum(h.alto_de(x) for x in range(1, f + 1)) * escala / 100 <= disponible), 28)
    h.pagina("portrait", escala=escala, pie=PIE_OFICIAL + PAGINA, cortes=(corte,))


def _valoracion(lb, d):
    h = lb.hoja("Valoración del Curso")
    # La plantilla trae resaltado el 10: se resalta el puntaje elegido
    h.set("M13", 10 if d.get("val_puntaje") != 10 else "(10)", estilo=114)
    if d.get("val_puntaje") is not None:
        n = int(d["val_puntaje"])
        h.set(f"{num_a_col(3 + n)}13", f"({n})", estilo=115)
    for f in (4, 14, 16, 18, 20, 22, 24, 34):
        h.alto(f, 15)
    for f in (8, 9, 10, 11, 12, 17, 19, 21, 25):
        h.alto(f, 18)
    lb.anclar_imagenes("Valoración del Curso", {"rId1": (0, 0, 19, 1, 77, 45, None)})
    # Fuera del formulario hay celdas con estilo que achicaban la hoja al ajustarla a una página
    lb.nombre_definido("_xlnm.Print_Area", "Valoración del Curso", "'Valoración del Curso'!$A$1:$M$38")
    h.vista(100)
    h.pagina("portrait", alto=1, pie=PAGINA)


def _color_nota(h, rango, celda, d, por_unidad):
    """
    Verde si aprueba (nota igual o mayor que la mínima), rojo si no; sin color mientras no haya nota.
    por_unidad: condiciones que además cumple quien aprueba todas las unidades; cuentan si llevan porcentaje.
    """
    minima = f"{d.get('nota_minima') or 0:g}"
    if d.get("con_cualitativa") and celda == "L15":  # La fórmula ya deja un texto a quien no aprueba
        h.formato_condicional(rango, [(f"ISNUMBER({celda})", 3), (f"LEN({celda})>0", 4)])
        return
    if d.get("con_ponderacion"):
        todas = ",".join(por_unidad)
        h.formato_condicional(rango, [(f"AND(ISNUMBER({celda}),{celda}>={minima},{todas})", 3),
                                      (f"AND(ISNUMBER({celda}),NOT(AND({celda}>={minima},{todas})))", 4)])
        return
    h.formato_condicional(rango, [(f"AND(ISNUMBER({celda}),{celda}>={minima})", 3),
                                  (f"AND(ISNUMBER({celda}),{celda}<{minima})", 4)])
