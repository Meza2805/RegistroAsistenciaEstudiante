"""
Proyecto de Evaluación: una hoja por unidad con lo que se evalúa, el instrumento, la fecha y los puntos.

Es opcional y se activa en cada grupo (con_proyecto). Hay centros que lo piden en los cursos largos.
"""
from cuaderno import estilo, instrumentos

INSTRUMENTOS = [instrumentos.COTEJO, "Guía de observación", "Rúbrica", instrumentos.ESCALA, "Otro"]
HORAS_SUGERIDO = 100  # Con más horas que estas, la pantalla sugiere activarlo; nunca lo exige


def nombre_hoja(unidad):
    return f"Proyecto Evaluación UD{unidad['numero']}"


def faltantes(datos):
    """Lo que falta en el proyecto: [(paso donde se corrige, texto, nombres)]. Nada de esto impide generar."""
    lista = []
    con_eval = [u for u in datos["unidades"] if u["evaluaciones"]]
    sin_eval = [f"UD{u['numero']}. {u['nombre']}" for u in datos["unidades"] if not u["evaluaciones"]]
    if sin_eval:
        lista.append(("calificaciones", "Sin evaluaciones no hay hoja de proyecto para "
                      + ("esta unidad." if len(sin_eval) == 1 else "estas unidades."), sin_eval))
    evaluaciones = [ev for u in con_eval for ev in u["evaluaciones"]]
    for texto, nombres in [
            ("Falta el elemento de competencia o las capacidades a evaluar.",
             [f"UD{u['numero']}. {u['nombre']}" for u in con_eval if not u.get("capacidad")]),
            ("Falta el instrumento de evaluación.", [ev["nombre"] for ev in evaluaciones if not ev.get("instrumento")]),
            ("Falta la fecha de evaluación.", [ev["nombre"] for ev in evaluaciones if not ev.get("fecha")])]:
        if nombres:
            lista.append(("proyecto", texto, nombres))
    ini, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
    if ini and fin:
        fuera = [ev["nombre"] for ev in evaluaciones if ev.get("fecha") and not ini <= ev["fecha"] <= fin]
        if fuera:
            lista.append(("proyecto", "Hay evaluaciones con fecha fuera del período del curso.", fuera))
    return lista


def agregar(lb, d):
    """
    Las hojas opcionales de cada unidad, delante de las calificaciones: su proyecto de evaluación, si el grupo lo lleva,
    y un instrumento por cada evaluación con criterios. Devuelve {(id_evaluacion, id_estudiante): celda de la nota}.
    """
    if not d.get("con_proyecto") and not any(ev.get("criterios") for u in d["unidades"] for ev in u["evaluaciones"]):
        return {}
    izquierda = {"horizontal": "left", "vertical": "center", "indent": 1, "wrapText": 1}
    dorado = dict(negrita=True, fondo=estilo.DORADO, borde=True)
    estilos = {
        "titulo": lb.estilo_nuevo(estilo.LETRA, 14, negrita=True, borde=True, alinear=estilo.CENTRO),
        "seccion": lb.estilo_nuevo(estilo.LETRA, 12, alinear=izquierda, **dorado),
        "rotulo": lb.estilo_nuevo(estilo.LETRA, 10, alinear=izquierda, **dorado),
        "columna": lb.estilo_nuevo(estilo.LETRA, 10, alinear=estilo.CENTRO, **dorado),
        "texto": lb.estilo_nuevo(estilo.LETRA, 10, borde=True, alinear=izquierda),
        "centro": lb.estilo_nuevo(estilo.LETRA, 10, borde=True, alinear=estilo.CENTRO),
        "criterio": lb.estilo_nuevo(estilo.LETRA, 9, borde=True, alinear=estilo.CENTRO),
        "nota": lb.estilo_nuevo(estilo.LETRA, 11, negrita=True, borde=True, alinear=estilo.CENTRO)}
    celdas = {}
    for u in d["unidades"]:
        if u["evaluaciones"] and d.get("con_proyecto"):
            _hoja(lb, d, u, estilos)
        for id_ev, por_estudiante in instrumentos.agregar(lb, d, u, estilos).items():
            celdas.update({(id_ev, id_est): celda for id_est, celda in por_estudiante.items()})
    return celdas


def _hoja(lb, d, u, estilos):
    nombre = nombre_hoja(u)
    h = lb.agregar_hoja(nombre, "Calificaciones Detalle", "Portada")
    h.anchos({**{c: 11.5 for c in range(1, 9)}, 9: 22})

    def poner(f, desde, hasta, tipo, valor=None, formula=None, f2=None):
        """Escribe en un bloque de celdas combinadas, con borde en todas."""
        for fila in range(f, (f2 or f) + 1):
            for c in range(ord(desde), ord(hasta) + 1):
                h.set(f"{chr(c)}{fila}", None, estilo=estilos[tipo])
        h.set(f"{desde}{f}", valor, formula=formula)
        if desde != hasta or f2:
            h.combinar(f"{desde}{f}:{hasta}{f2 or f}")

    poner(1, "A", "C", "centro", f2=2)
    poner(1, "D", "I", "titulo", "DIRECCIÓN GENERAL DE FORMACIÓN PROFESIONAL")
    poner(2, "D", "I", "titulo", "PROYECTO DE EVALUACIÓN")
    poner(4, "A", "I", "seccion", "I.- Datos Generales")
    for f, rotulo, celda in ((5, "Nombre del Centro", "C5"), (7, "Carrera Técnica/ Curso", "C7"),
                             (8, "Módulo Formativo/ Asignatura", "C8")):
        poner(f, "A", "C", "rotulo", rotulo)
        poner(f, "D", "I", "texto", formula=f"Portada!{celda}")
    poner(6, "A", "C", "rotulo", "Código de Grupo")
    poner(6, "D", "F", "texto", formula="Portada!C9")
    poner(6, "G", "H", "rotulo", "Fecha de Evaluación")
    dias = sorted({ev["fecha"] for ev in u["evaluaciones"] if ev.get("fecha")})
    fechas = "\n".join(f"{x:%d/%m/%Y}" for x in dias)
    poner(6, "I", "I", "centro", fechas)
    poner(9, "A", "C", "rotulo", "N° y Nombre de la Unidad de Competencia")
    poner(9, "D", "I", "texto", f"UD{u['numero']}. {u['nombre']}")
    poner(10, "A", "C", "rotulo", "Elemento de Competencia o Capacidades a Evaluar")
    poner(10, "D", "I", "texto", u.get("capacidad"))
    poner(12, "A", "I", "seccion", "II.- Desarrollo")
    poner(13, "A", "D", "columna", "Actividad a Evaluar")
    poner(13, "E", "H", "columna", "Instrumento de Evaluación")
    poner(13, "I", "I", "columna", "Puntaje Asignado por Actividad")
    f = 14
    for ev in u["evaluaciones"]:
        poner(f, "A", "D", "texto", ev["nombre"])
        poner(f, "E", "H", "centro", ev.get("instrumento"))
        poner(f, "I", "I", "centro", f"{ev['puntos']:g} pts")
        h.alto(f, estilo.alto_texto(ev["nombre"], 46, 10, 30))
        f += 1
    firma = f + 4
    poner(firma, "A", "D", "centro", formula="Portada!C13")
    poner(firma, "F", "I", "centro")
    poner(firma + 1, "A", "D", "columna", "Nombre y Firma del Docente/ Facilitador")
    poner(firma + 1, "F", "I", "columna", "Nombre y Firma del Responsable Inmediato del Docente/ Facilitador")

    for fila, alto in {1: 32, 2: 32, 4: 21, 12: 21, 13: 34, firma: 36, firma + 1: 34}.items():
        h.alto(fila, alto)
    for fila, texto in ((5, d.get("centro_tecnologico")), (7, d.get("carrera_curso")), (8, d.get("modulo_formativo")),
                        (9, f"UD{u['numero']}. {u['nombre']}"), (10, u.get("capacidad"))):
        h.alto(fila, estilo.alto_texto(texto, 79, 10, 32))
    h.alto(6, estilo.alto_texto(fechas, 22, 10, 32))
    lb.anclar_imagenes(nombre, {"rId1": (0, 0, 48, 6, 92, 52, estilo.RECORTE)})
    lb.nombre_definido("_xlnm.Print_Area", nombre, f"'{nombre}'!$A$1:$I${firma + 1}")
    h.vista(100)
    h.pagina("portrait", pie=estilo.PAGINA)
