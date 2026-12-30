"""
Llena la plantilla oficial del Cuaderno Docente (INATEC) con los datos de un grupo.

Contrato de `datos` (lo arma database.obtener_datos_cuaderno):
    centro_tecnologico, nivel_formacion, carrera_curso, modulo_formativo, codigo_grupo,
    turno, docente, lugar_realizacion, sector, aula, horario      -> str
    carga_horaria, nota_minima                                     -> float
    fecha_inicio, fecha_fin, fecha_informe, fecha_valoracion       -> date | None
    dias_clase                                                     -> ["Martes", "Jueves", ...]
    concl_programacion, concl_asistencia, concl_rendimiento,
    concl_incidencias, propuestas_mejora                           -> str
    val_material, val_fungible, val_ambientes, val_condiciones,
    val_asesoria, val_estructura                                   -> 1 (Sí) | 0 (No) | None
    val_puntaje                                                    -> 0..10 | None
    estudiantes: [{"id", "nombre", "cedula", "carnet", "sexo" ('F'|'M'|None), "activo"}]
    sesiones:    [{"fecha": date, "estados": {id_estudiante: 'P'|'A'|'T'|'E'|'J'}}]
    con_asistencia, con_proyecto                                   -> 1 | 0: qué hojas opcionales lleva
    con_ponderacion                                                -> 1 | 0: cada unidad vale un porcentaje (ver notas.py)
    con_cualitativa                                                -> 1 | 0: «Competencia en desarrollo» a quien no aprueba
    logo_innovacion                                                -> 1 | 0: logo de ese centro en la asistencia
    unidades:    [{"numero", "nombre", "capacidad", "peso" (% o None),
                   "actividades":  [{"actividad", "horas", "fecha", "impartida", "incidencias", "estrategia"}],
                   "evaluaciones": [{"id", "nombre", "puntos", "instrumento", "fecha", "saberes",
                                     "criterios": [{"id", "texto"}], "marcas": {(id_criterio, id_estudiante): valor}}]}]
    notas:       {(id_evaluacion, id_estudiante): nota}
    reforzados:  {(id_evaluacion, id_estudiante): nota que tenía antes del primer reforzamiento}
"""
import os
import re
from datetime import date

from cuaderno import estilo, notas, proyecto
from cuaderno.fechas import DIAS
from cuaderno.xlsx import Libro, col_a_num, num_a_col

PLANTILLA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "plantillas", "cuaderno_docente_inatec.xlsx")

MAX_UNIDADES = 6           # Columnas F..K de "Calif. por Módulo"
PRESENTE = {"P", "T"}      # Tardía cuenta como asistencia
AUSENTE = {"A", "E", "J"}  # Excusa y Justificada son inasistencias (justificadas)
SI, NO = "✅", "❌"
EN_DESARROLLO = "Competencia en desarrollo"  # Lo que INATEC registra en lugar de una nota reprobada

PREGUNTAS_VALORACION = [  # (campo, fila en "Valoración del Curso")
    ("val_material", 8), ("val_fungible", 9), ("val_ambientes", 10),
    ("val_condiciones", 11), ("val_asesoria", 12), ("val_estructura", 15)]


def romano(n):
    return ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"][n] if 0 < n <= 10 else str(n)


# ---------------------------------------------------------------------------
# Cálculos (también los usa la pantalla de revisión)
# ---------------------------------------------------------------------------

def con_asistencia(datos):
    """False si el docente decidió que la asistencia va en un documento aparte."""
    return datos.get("con_asistencia") != 0


def bases_unidades(datos):
    """{número de unidad: puntos sobre los que se califica}. Solo unidades con evaluaciones."""
    return notas.bases({u["numero"]: sum(ev["puntos"] for ev in u["evaluaciones"])
                        for u in datos["unidades"] if u["evaluaciones"]})


def notas_por_unidad(datos, id_est):
    """[(unidad, nota de 0 a 100)]: sin notas cuenta como 0, igual que en la nota final."""
    base = bases_unidades(datos)
    return [(u, notas.nota_unidad(sum(datos["notas"].get((ev["id"], id_est)) or 0 for ev in u["evaluaciones"]),
                                  base[u["numero"]])) for u in datos["unidades"] if u["evaluaciones"]]


def aprueba(datos, id_est):
    minima = datos.get("nota_minima") or 0
    return nota_final(datos, id_est) >= minima and not (
        datos.get("con_ponderacion") and any(n < minima for _, n in notas_por_unidad(datos, id_est)))


def analizar_notas(datos):
    """El resultado de notas.analizar_con_pesos para un grupo con porcentajes."""
    return notas.analizar_con_pesos(
        [(ev["id"], ev["puntos"]) for u in datos["unidades"] for ev in u["evaluaciones"]],
        [(e["id"], e["activo"]) for e in datos["estudiantes"]], datos["notas"], datos.get("nota_minima") or 0,
        {u["numero"]: (u.get("peso"), [ev["id"] for ev in u["evaluaciones"]]) for u in datos["unidades"]})


def nota_final(datos, id_est):
    if datos.get("con_ponderacion"):
        return notas.redondear(sum(n * (u.get("peso") or 0) / 100 for u, n in notas_por_unidad(datos, id_est)))
    return sum(datos["notas"].get((ev["id"], id_est)) or 0
               for u in datos["unidades"] for ev in u["evaluaciones"])


def resumen(datos):
    ests = datos["estudiantes"]

    def por_sexo(lista):
        return {"F": sum(1 for e in lista if e["sexo"] == "F"),
                "M": sum(1 for e in lista if e["sexo"] == "M"),
                "total": len(lista)}

    ids_eval = [ev["id"] for u in datos["unidades"] for ev in u["evaluaciones"]]
    evaluados = [e for e in ests if any((i, e["id"]) in datos["notas"] for i in ids_eval)]
    aprobados = [e for e in evaluados if aprueba(datos, e["id"])]
    finales = [e for e in ests if e["activo"]]

    # INATEC: esperada = estudiantes del grupo × días de clase. Los retirados siguen contando.
    esperada = len(ests) * len(datos["sesiones"])
    real = sum(1 for s in datos["sesiones"] for e in ests if s["estados"].get(e["id"]) in PRESENTE)
    sin_marca = sum(1 for s in datos["sesiones"] for e in ests
                    if e["activo"] and s["estados"].get(e["id"]) not in PRESENTE | AUSENTE)

    actividades = [a for u in datos["unidades"] for a in u["actividades"]]
    unidades_impartidas = sum(1 for u in datos["unidades"]
                              if u["actividades"] and all(a.get("impartida") == 1 for a in u["actividades"]))
    horas_plan = sum(a.get("horas") or 0 for a in actividades)
    horas_impartidas = sum(a.get("horas") or 0 for a in actividades if a.get("impartida") == 1)
    carga = datos.get("carga_horaria") or 0
    if carga and horas_plan > carga:  # El plan excede la carga oficial: se reporta la proporción cumplida
        horas_impartidas = round(carga * horas_impartidas / horas_plan, 2)
    return {
        "matricula_inicial": por_sexo(ests),
        "matricula_final": por_sexo(finales),
        "evaluados": por_sexo(evaluados),
        "aprobados": por_sexo(aprobados),
        "asistencia_esperada": esperada,
        "asistencia_real": real,
        "asistencia_sin_marca": sin_marca,
        "asistencia": real / esperada if esperada else None,
        "retencion": len(finales) / len(ests) if ests else None,
        "rendimiento": len(aprobados) / len(evaluados) if evaluados else None,
        "horas_plan": horas_plan,
        "horas_impartidas": horas_impartidas,
        "unidades_programadas": len(datos["unidades"]),
        "unidades_impartidas": unidades_impartidas,
        "puntos_totales": sum(ev["puntos"] for u in datos["unidades"] for ev in u["evaluaciones"]),
    }


def _ausencias(datos, id_est):
    """(ausencias, clases con marca) de un estudiante."""
    marcas = [m for m in (s["estados"].get(id_est) for s in datos["sesiones"]) if m in PRESENTE | AUSENTE]
    return sum(1 for m in marcas if m in AUSENTE), len(marcas)


LUGARES = {"datos": "Datos generales", "plan": "Plan", "proyecto": "Proyecto de evaluación",
           "informe": "Informe Memoria", "valoracion": "Valoración del Curso", "calificaciones": "Calificaciones",
           "asistencia": "Asistencia", "inscripciones": "Inscripciones", "sexo": "Estudiantes", "carnet": "Estudiantes"}


def pendientes(datos, hoy=None):
    """
    Lo que falta o conviene revisar: [{"obligatorio", "paso", "texto", "nombres"}]. Con algo obligatorio no se puede
    generar. paso (ver LUGARES) dice dónde se corrige; nombres, a qué estudiantes afecta.
    """
    lista = []

    def anotar(paso, texto, obligatorio=False, nombres=()):
        lista.append({"obligatorio": obligatorio, "paso": paso, "texto": texto, "nombres": list(nombres)})

    def n(cantidad, singular, plural):
        return f"{cantidad} {singular if cantidad == 1 else plural}"

    for campo, nombre in [("centro_tecnologico", "Centro tecnológico"), ("nivel_formacion", "Nivel / modo de formación"),
                          ("carrera_curso", "Carrera técnica / curso"), ("modulo_formativo", "Módulo formativo"),
                          ("codigo_grupo", "Código de grupo"), ("carga_horaria", "Carga horaria"),
                          ("fecha_inicio", "Fecha de inicio"), ("fecha_fin", "Fecha de finalización"),
                          ("docente", "Docente / facilitador")]:
        if not datos.get(campo):
            anotar("datos", f"Falta «{nombre}».", True)
    ini, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
    if ini and fin and fin < ini:
        anotar("datos", "La fecha de finalización es anterior a la de inicio.", True)
    if not datos["estudiantes"]:
        anotar("inscripciones", "El grupo no tiene estudiantes inscritos.", True)
    if not datos["unidades"]:
        anotar("plan", "No hay unidades didácticas registradas.", True)
    con_eval = [u for u in datos["unidades"] if u["evaluaciones"]]
    if len(con_eval) > MAX_UNIDADES:
        anotar("calificaciones", f"El formato admite como máximo {MAX_UNIDADES} unidades con evaluaciones.", True)

    r = resumen(datos)
    actividades = [a for u in datos["unidades"] for a in u["actividades"]]
    if ini and fin:
        fuera = [a["actividad"] for a in actividades if a.get("fecha") and not ini <= a["fecha"] <= fin]
        if fuera:
            anotar("plan", n(len(fuera), "actividad tiene", "actividades tienen") + " fecha fuera del período del curso.",
                   nombres=fuera)
    if datos.get("carga_horaria") and r["horas_plan"] and abs(r["horas_plan"] - datos["carga_horaria"]) > 0.01:
        anotar("plan", f"Las actividades suman {r['horas_plan']:g} h, pero la carga horaria es "
               f"{datos['carga_horaria']:g} h."
               + (" Las horas impartidas se reportan en proporción a la carga horaria."
                  if r["horas_plan"] > datos["carga_horaria"] else ""))
    sin_marcar = sum(1 for a in actividades if a.get("impartida") is None)
    if sin_marcar:
        anotar("plan", n(sin_marcar, "actividad", "actividades") + " sin indicar si se impartieron." if sin_marcar > 1
               else "1 actividad sin indicar si se impartió.")
        futuras = sum(1 for a in actividades if a.get("impartida") is None and a.get("fecha")
                      and a["fecha"] > (hoy or date.today()))
        if futuras:
            lista[-1]["texto"] = lista[-1]["texto"][:-1] + f"; {futuras} todavía no " + \
                ("llega" if futuras == 1 else "llegan") + " a su fecha."

    if not datos["sesiones"]:
        if con_asistencia(datos):
            anotar("asistencia", "No hay clases registradas: la hoja Asistencia saldrá sin fechas.")
        else:
            anotar("informe", "El porcentaje de asistencia saldrá en blanco: escríbalo en el Excel.")
    elif ini and fin:
        fuera = sum(1 for s in datos["sesiones"] if not ini <= s["fecha"] <= fin)
        if fuera:
            anotar("asistencia", n(fuera, "clase registrada", "clases registradas") + " fuera del período del curso.")
    limite = [e["nombre"] for e in datos["estudiantes"] if e["activo"] and notas.demasiadas_ausencias(*_ausencias(datos, e["id"]))]
    if limite:
        anotar("asistencia", n(len(limite), "estudiante tiene", "estudiantes tienen")
               + f" {notas.LIMITE_AUSENCIAS:.0%} o más de ausencias: ".replace("%", " %")
               + "según la guía de INATEC, " + ("reprueba." if len(limite) == 1 else "reprueban."), nombres=limite)
    if r["asistencia_sin_marca"]:
        k = r["asistencia_sin_marca"]
        anotar("asistencia", f"{n(k, 'marca', 'marcas')} sin registrar de estudiantes activos; "
               + ("se cuenta como ausencia." if k == 1 else "se cuentan como ausencia."))

    if datos.get("con_ponderacion"):
        if datos["unidades"] and not notas.pesos_completos(u.get("peso") for u in datos["unidades"]):
            anotar("calificaciones", "Los porcentajes de las unidades no están completos: deben sumar 100.", True)
        base = bases_unidades(datos)
        for u in datos["unidades"]:
            suma = sum(ev["puntos"] for ev in u["evaluaciones"])
            if suma > 100.01 or suma < base.get(u["numero"], 100) - 0.01:
                anotar("calificaciones", f"Las evaluaciones de la unidad {romano(u['numero'])} suman {suma:g} puntos "
                       "(se esperan 100).")
    elif con_eval and abs(r["puntos_totales"] - 100) > 0.01:
        anotar("calificaciones", f"Las evaluaciones suman {r['puntos_totales']:g} puntos (se esperan 100).")
    sin_nota = sum(1 for u in datos["unidades"] for ev in u["evaluaciones"]
                   for e in datos["estudiantes"] if e["activo"] and (ev["id"], e["id"]) not in datos["notas"])
    if sin_nota:
        anotar("calificaciones", ("Falta " if sin_nota == 1 else "Faltan ") + n(sin_nota, "nota", "notas")
               + " de estudiantes activos.")

    if datos.get("con_proyecto"):
        for paso, texto, afectados in proyecto.faltantes(datos):
            anotar(paso, texto, nombres=afectados)

    for paso, texto, afectados in [
            ("sexo", "sin sexo registrado (necesario para las estadísticas).",
             [e["nombre"] for e in datos["estudiantes"] if e["sexo"] not in ("F", "M")]),
            ("carnet", "sin N° único de persona (carnet en esta sede).",
             [e["nombre"] for e in datos["estudiantes"] if not e.get("carnet")])]:
        if afectados:
            anotar(paso, f"{n(len(afectados), 'estudiante', 'estudiantes')} {texto}", nombres=afectados)

    vacias = []
    for campo, nombre in [("concl_programacion", "Conclusiones sobre la programación"),
                          ("concl_asistencia", "Conclusiones sobre asistencia y retención"),
                          ("concl_rendimiento", "Conclusiones sobre el rendimiento"),
                          ("concl_incidencias", "Conclusiones e incidencias generales"),
                          ("propuestas_mejora", "Propuestas de mejora")]:
        if not (datos.get(campo) or "").strip():
            vacias.append(nombre)
        elif re.search(r"\[[^\]]+\]", datos[campo]):
            anotar("informe", f"«{nombre}» tiene partes entre corchetes por completar.")
        elif campo in datos.get("textos_repetidos", ()):
            anotar("informe", f"«{nombre}» es igual al de otro grupo; adáptelo a esta temporada.")
    if vacias:
        anotar("informe", ("Falta " if len(vacias) == 1 else "Faltan ") + n(len(vacias), "texto", "textos") + ".",
               nombres=vacias)
    if any(datos.get(c) is None for c, _ in PREGUNTAS_VALORACION) or datos.get("val_puntaje") is None:
        anotar("valoracion", "Hay preguntas sin responder.")
    return lista


def revisar(datos):
    """Devuelve (faltantes, advertencias) como textos. Con faltantes no se puede generar el cuaderno."""
    faltan, avisos = [], []
    for p in pendientes(datos):
        texto = f"{LUGARES[p['paso']]}: {p['texto']}" + (f" ({', '.join(p['nombres'])})" if p["nombres"] else "")
        (faltan if p["obligatorio"] else avisos).append(texto)
    return faltan, avisos


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------

def generar(datos, ruta_salida, plantilla=PLANTILLA):
    faltan, _ = revisar(datos)
    if faltan:
        raise ValueError("Faltan datos obligatorios:\n- " + "\n- ".join(faltan))
    lb = Libro(plantilla)
    r = resumen(datos)
    estilo.preparar(lb, len(datos["sesiones"]))
    _portada(lb, datos)
    asis = None
    if con_asistencia(datos):
        asis = _asistencia(lb, datos)
        lb.hoja("Portada").set("F9", None, formula=f"Asistencia!H{asis['fila_matricula']}")
    else:
        lb.ocultar("Asistencia")  # Queda la de la plantilla, sin datos
        lb.hoja("Portada").set("F9", len(datos["estudiantes"]))
    plan = _plan_calendario(lb, datos)
    detalle = _calificaciones_detalle(lb, datos, proyecto.agregar(lb, datos))
    modulo = _calif_por_modulo(lb, datos, detalle, r)
    _informe_memoria(lb, datos, r, asis, modulo)
    _valoracion(lb, datos, r, modulo)
    estilo.terminar(lb, datos, {"plan": plan, "asistencia": asis, "detalle": detalle, "modulo": modulo})
    lb.propiedades(lastModifiedBy="SPAE")
    lb.guardar(ruta_salida)
    return ruta_salida


def _portada(lb, d):
    h = lb.hoja("Portada")
    for celda, campo in [("C5", "centro_tecnologico"), ("C6", "nivel_formacion"), ("C7", "carrera_curso"),
                         ("C8", "modulo_formativo"), ("C9", "codigo_grupo"), ("C10", "turno"),
                         ("F10", "carga_horaria"), ("C11", "fecha_inicio"), ("F11", "fecha_fin"),
                         ("C12", "lugar_realizacion"), ("C13", "docente")]:
        h.set(celda, d.get(campo))


def _asistencia(lb, d):
    h = lb.hoja("Asistencia")
    for celda, campo in [("C5", "sector"), ("Y5", "aula"), ("Y6", "horario"), ("Y7", "turno"), ("C8", "docente")]:
        h.set(celda, d.get(campo))
    if not d.get("logo_innovacion"):  # La plantilla trae el nombre de un centro en particular
        h.set("A2", (d.get("centro_tecnologico") or "").upper())

    textos = {c: lb.texto("Asistencia", c) for c in ("A10", "B10", "E10", "J10", "L10", "A25", "L25", "L26",
                                                      "L27", "L30")}
    est10, at10 = h.estilos_fila(10), h.attrs_fila(10)
    est11, at11 = h.estilos_fila(11), h.attrs_fila(11)
    pie = {f: (h.estilos_fila(f), h.attrs_fila(f)) for f in range(24, 31)}
    h.borrar_filas_desde(10)

    sesiones = d["sesiones"]
    c0 = col_a_num("W")
    ultima_col = num_a_col(c0 + max(len(sesiones), 1) - 1)
    ultima_impresa = c0 + max(len(sesiones), 12) - 1  # El encabezado ocupa las 12 columnas de la plantilla
    fijas = lambda est: {c: s for c, s in est.items() if c < c0}

    # Encabezado
    h.fila(10, at10, fijas(est10))
    for celda in ("A10", "B10", "E10", "J10", "L10"):
        h.set(celda, textos[celda])
    for rango in ("B10:D10", "E10:I10", "J10:K10", "L10:M10"):
        h.combinar(rango)
    for j, s in enumerate(sesiones):
        h.set(f"{num_a_col(c0 + j)}10", s["fecha"], estilo=est10.get(c0))

    # Estudiantes
    n = len(d["estudiantes"])
    ultima = 10 + n
    for i, e in enumerate(d["estudiantes"]):
        f = 11 + i
        h.fila(f, at11, fijas(est11))
        h.set(f"A{f}", i + 1)
        h.set(f"B{f}", e.get("carnet") or "")
        h.set(f"E{f}", e["nombre"])
        h.set(f"J{f}", e.get("cedula") or "")
        h.set(f"L{f}", "Activo" if e["activo"] else "Retirado")
        for rango in ("B{0}:D{0}", "E{0}:I{0}", "J{0}:K{0}", "L{0}:M{0}"):
            h.combinar(rango.format(f))
        for j, s in enumerate(sesiones):
            estado = s["estados"].get(e["id"])
            h.set(f"{num_a_col(c0 + j)}{f}", SI if estado in PRESENTE else NO, estilo=est11.get(c0))

    # Pie: matrícula, presentes, ausentes, promedio y promedio general
    def fila_pie(f_plantilla, f):
        est, at = pie[f_plantilla]
        h.fila(f, at, fijas(est))
        return est.get(c0)

    h.fila(ultima + 1, pie[24][1])
    fp = ultima + 2   # Presentes
    fa = fp + 1       # Ausentes
    fprom = fp + 2    # Promedio por sesión
    fgen = fp + 5     # Promedio general
    est_p = fila_pie(25, fp)
    h.set(f"A{fp}", textos["A25"])
    h.combinar(f"A{fp}:F{fp}")
    h.set(f"H{fp}", None, formula=f"COUNT(A11:A{max(ultima, 11)})")
    est_a = fila_pie(26, fa)
    est_pr = fila_pie(27, fprom)
    h.fila(fprom + 1, pie[28][1])
    h.fila(fprom + 2, pie[29][1])
    est_g = fila_pie(30, fgen)
    for f, texto in ((fp, "L25"), (fa, "L26"), (fprom, "L27"), (fgen, "L30")):
        h.set(f"L{f}", textos[texto])
        h.combinar(f"L{f}:M{f}")
    rango_marcas = f"11:{{c}}{max(ultima, 11)}"
    for j in range(len(sesiones)):
        c = num_a_col(c0 + j)
        h.set(f"{c}{fp}", None, estilo=est_p, formula=f'COUNTIF({c}{rango_marcas.format(c=c)},"{SI}")')
        h.set(f"{c}{fa}", None, estilo=est_a, formula=f'COUNTIF({c}{rango_marcas.format(c=c)},"{NO}")')
        h.set(f"{c}{fprom}", None, estilo=est_pr,
              formula=f'IF(({c}{fp}+{c}{fa})=0,"",{c}{fp}/({c}{fp}+{c}{fa}))')
    presentes = f"SUM(W{fp}:{ultima_col}{fp})"
    ausentes = f"SUM(W{fa}:{ultima_col}{fa})"
    h.set(f"W{fgen}", None, estilo=est_g,
          formula=f'IF(({presentes}+{ausentes})=0,"",{presentes}/({presentes}+{ausentes}))')

    # Columnas extra si hay más de 12 sesiones, y rangos de formato/validación
    extra = len(sesiones) - 12
    if extra > 0:
        h.reemplazar('<col min="35" max="16384" width="8.88671875" style="31"/>',
                     f'<col min="35" max="{34 + extra}" width="24" style="51" customWidth="1"/>'
                     f'<col min="{35 + extra}" max="16384" width="8.88671875" style="31"/>', en="cabeza")
    h.reemplazar('sqref="W11:AH23"', f'sqref="W11:{ultima_col}{max(ultima, 11)}"')
    lb.nombre_definido("_xlnm.Print_Area", "Asistencia", f"Asistencia!$A$1:${num_a_col(ultima_impresa)}${fgen}")
    return {"fila_matricula": fp, "promedio_general": f"W{fgen}", "primera_col": c0, "ultima_col": ultima_impresa}


def _plan_calendario(lb, d):
    h = lb.hoja("Plan Calendario")
    h.set("C7", None, formula="Portada!C8")  # La plantilla repetía aquí el nombre de la carrera
    h.limpiar_rango("D10:J10")
    for i, dia in enumerate(DIAS):
        if dia in (d.get("dias_clase") or []):
            h.set(f"{num_a_col(4 + i)}10", d.get("horario"))

    est15, est16, at16 = h.estilos_fila(15), h.estilos_fila(16), h.attrs_fila(16)
    firma = {f: (h.estilos_fila(f), h.attrs_fila(f)) for f in (37, 38)}
    etiqueta_doc, etiqueta_resp = lb.texto("Plan Calendario", "B38"), lb.texto("Plan Calendario", "G38")
    h.borrar_filas_desde(15)

    f = 15
    for u in d["unidades"]:
        actividades = u["actividades"] or [{}]
        inicio = f
        for a in actividades:
            h.fila(f, at16, est15 if f == 15 else est16)
            h.set(f"B{f}", a.get("actividad"))
            h.set(f"C{f}", a.get("horas"))
            h.set(f"D{f}", a.get("fecha"))
            h.set(f"E{f}", "x" if a.get("impartida") == 1 else None)
            h.set(f"F{f}", "x" if a.get("impartida") == 0 else None)
            h.set(f"G{f}", a.get("incidencias"), estilo=est16.get(7))
            h.set(f"J{f}", a.get("estrategia"), estilo=est16.get(10))
            h.combinar(f"G{f}:I{f}")
            h.combinar(f"J{f}:L{f}")
            f += 1
        h.set(f"A{inicio}", f"Unidad {romano(u['numero'])}: {u['nombre']}", estilo=est15.get(1))
        h.combinar(f"A{inicio}:A{f - 1}")

    s = f + 9  # Mismo espacio para firmas que la plantilla
    for k, fila in enumerate((37, 38)):
        est, at = firma[fila]
        h.fila(s + k, at, est)
    h.set(f"B{s}", d.get("docente"))
    h.set(f"B{s + 1}", etiqueta_doc)
    h.set(f"G{s + 1}", etiqueta_resp)
    for c1, c2 in (("B", "E"), ("G", "K")):
        h.combinar(f"{c1}{s}:{c2}{s}")
        h.combinar(f"{c1}{s + 1}:{c2}{s + 1}")
    lb.nombre_definido("_xlnm.Print_Area", "Plan Calendario", f"'Plan Calendario'!$A$1:$L${s + 1}")
    return {"inicio": 15}


def _suma_o_vacio(rango):
    """Suma que queda en blanco si no hay ninguna nota: no evaluado no es lo mismo que 0."""
    return f'IF(COUNT({rango})=0,"",SUM({rango}))'


def _ponderada(celdas, pesos):
    """Nota final redondeada: cada unidad por su porcentaje. N() cuenta como 0 la unidad sin notas."""
    suma = "+".join(f"N({c})*{p:g}/100" for c, p in zip(celdas, pesos))
    return f'IF(COUNT({",".join(celdas)})=0,"",ROUND(ROUND({suma},4),0))'


def _calificaciones_detalle(lb, d, de_instrumento):
    """
    Hoja completa regenerada: una columna por evaluación, total por unidad y nota final.
    de_instrumento: {(id_evaluacion, id_estudiante): celda} de las notas que se calculan en otra hoja.
    """
    h = lb.hoja("Calificaciones Detalle")
    textos = {c: lb.texto("Calificaciones Detalle", c) for c in ("A2", "B1", "B2")}
    e1, e2, e3, e12 = (h.estilos_fila(f) for f in (1, 2, 3, 12))
    a1, a2, a3 = (h.attrs_fila(f) for f in (1, 2, 3))
    h.borrar_filas_desde(1)

    h.fila(1, a1, {c: e1[c] for c in range(1, 8)})
    h.fila(2, a2, {c: e2[c] for c in range(1, 8)})
    h.set("A2", textos["A2"])
    h.set("B1", textos["B1"])
    h.set("B2", textos["B2"])
    h.combinar("B1:G1")
    h.combinar("B2:G2")

    unidades = [u for u in d["unidades"] if u["evaluaciones"]]
    pondera, base = d.get("con_ponderacion"), bases_unidades(d)
    col = 8
    columnas = []  # (unidad, [cols de evaluaciones], col_total)
    # Las evaluaciones con algún reforzamiento llevan otra columna: la primera nota y, al lado, la que vale
    reforzados = d.get("reforzados") or {}
    con_ref, col_ref = {ev for ev, _ in reforzados}, {}
    for k, u in enumerate(unidades):
        cols, total = [], col
        for ev in u["evaluaciones"]:
            cols.append(total)
            if ev["id"] in con_ref:
                col_ref[ev["id"]] = total = total + 1
            total += 1
        h.set(f"{num_a_col(col)}1", f"Unidad {romano(u['numero'])}", estilo=e1[8])
        for c in range(col + 1, total + 1):
            h.set(f"{num_a_col(c)}1", None, estilo=e1[8])
        h.combinar(f"{num_a_col(col)}1:{num_a_col(total)}1")
        for ev, c in zip(u["evaluaciones"], cols):
            h.set(f"{num_a_col(c)}2", f"{ev['nombre']} ({ev['puntos']:g} Puntos)", estilo=e2[8])
            if ev["id"] in col_ref:
                h.set(f"{num_a_col(c + 1)}2", f"Reforzamiento de {ev['nombre']}", estilo=e2[8])
        puntos = sum(ev["puntos"] for ev in u["evaluaciones"])
        h.set(f"{num_a_col(total)}2", f"Nota Unidad {romano(u['numero'])} (vale {u['peso']:g} %)" if pondera else
              f"Total Unidad {romano(u['numero'])} ({puntos:g} pts)", estilo=e2[11])
        columnas.append((u, cols, total))
        col = total + 1
    col_final = col
    h.set(f"{num_a_col(col_final)}1", None, estilo=e1.get(22))
    h.set(f"{num_a_col(col_final)}2", "Nota Final", estilo=e2.get(22))
    minima = f"{d.get('nota_minima') or 0:g}"
    reprobado = EN_DESARROLLO if d.get("con_cualitativa") else "Reprobado"
    if pondera:
        h.set(f"{num_a_col(col_final + 1)}2", "Estado", estilo=e2.get(22))

    filas = {}
    for i, e in enumerate(d["estudiantes"]):
        f = 3 + i
        est = e3 if e["activo"] else e12  # La plantilla resalta a los retirados
        h.fila(f, a3, {c: est[c] for c in range(1, 8) if c in est})
        h.set(f"A{f}", i + 1)
        h.set(f"B{f}", e["nombre"])
        h.combinar(f"B{f}:G{f}")
        totales = []
        for k, (u, cols, total) in enumerate(columnas):
            est_eval = est[8] if k == 0 else est[12]
            for ev, c in zip(u["evaluaciones"], cols):
                clave = ev["id"], e["id"]
                celda = de_instrumento.get(clave)
                if ev["id"] in col_ref:
                    h.set(f"{num_a_col(c + 1)}{f}", None, estilo=est_eval)
                if clave in reforzados:
                    h.set(f"{num_a_col(c)}{f}", reforzados[clave], estilo=est_eval)
                    c += 1
                h.set(f"{num_a_col(c)}{f}", None if celda else d["notas"].get(clave), estilo=est_eval, formula=celda)
            ct = num_a_col(total)
            rango = f"{num_a_col(cols[0])}{f}:{num_a_col(total - 1)}{f}"
            suma = f"SUM({rango})"
            if any(ev["id"] in col_ref for ev in u["evaluaciones"]):  # Vale el reforzamiento, si lo hay
                suma = "SUM(" + ",".join(
                    f'IF({num_a_col(c + 1)}{f}="",{num_a_col(c)}{f},{num_a_col(c + 1)}{f})' if ev["id"] in col_ref else
                    f"{num_a_col(c)}{f}" for ev, c in zip(u["evaluaciones"], cols)) + ")"
            h.set(f"{ct}{f}", None, estilo=est[11], formula=f'IF(COUNT({rango})=0,"",{suma})' if not pondera else
                  f'IF(COUNT({rango})=0,"",ROUND({suma}/{base[u["numero"]]:g}*100,2))')
            totales.append(f"{ct}{f}")
        h.set(f"{num_a_col(col_final)}{f}", None, estilo=est[22],
              formula=(_ponderada(totales, [u["peso"] for u, *_ in columnas]) if pondera else
                       _suma_o_vacio(",".join(totales))) if totales else '""')
        if pondera:
            final = f"{num_a_col(col_final)}{f}"
            aprobadas = ",".join(f"N({t})>={minima}" for t in totales)
            h.set(f"{num_a_col(col_final + 1)}{f}", None if e["activo"] else "Retirado", estilo=est[22],
                  formula=None if not e["activo"] else (
                f'IF({final}="","",IF(AND({final}>={minima},{aprobadas}),"Aprobado","{reprobado}"))') if totales else '""')
        filas[e["id"]] = f

    ultima = col_final + bool(pondera)
    if ultima > 22:
        h.reemplazar('<col min="8" max="22"', f'<col min="8" max="{ultima}"', en="cabeza")
    return {"filas": filas, "totales": {u["numero"]: num_a_col(t) for u, _, t in columnas},
            "col_final": col_final, "reforzadas": [ev for u in unidades for ev in u["evaluaciones"] if ev["id"] in col_ref],
            "columnas_unidad": [num_a_col(t) for _, _, t in columnas]}


def _calif_por_modulo(lb, d, detalle, r):
    h = lb.hoja("Calif. por Módulo")
    hoja_det = "'Calificaciones Detalle'"
    unidades = [u for u in d["unidades"] if u["evaluaciones"]]

    pondera = d.get("con_ponderacion")
    h.limpiar_rango("F11:K11")
    h.limpiar_rango("F13:K13")
    for k, u in enumerate(unidades):
        c = num_a_col(6 + k)
        h.set(f"{c}11", romano(u["numero"]))
        h.set(f"{c}13", (u["peso"] if pondera else sum(ev["puntos"] for ev in u["evaluaciones"])) / 100)

    est15, at15 = h.estilos_fila(15), h.attrs_fila(15)
    plantilla_est = {f: (h.estilos_fila(f), h.attrs_fila(f)) for f in range(29, 39)}
    textos = {c: lb.texto("Calif. por Módulo", c) for c in
              ("A30", "A31", "C31", "D31", "E31", "F31", "H31", "I31", "J31", "L31", "A32", "F32", "K32",
               "A33", "F33", "K33", "A38", "H38")}
    h.borrar_filas_desde(15)

    for i, e in enumerate(d["estudiantes"]):
        f = 15 + i
        h.fila(f, at15, est15)
        h.set(f"A{f}", i + 1)
        h.set(f"B{f}", e["nombre"])
        h.combinar(f"B{f}:E{f}")
        fila_det = detalle["filas"][e["id"]]
        for k, u in enumerate(unidades):
            c, nota = num_a_col(6 + k), f"{hoja_det}!{detalle['totales'][u['numero']]}{fila_det}"
            h.set(f"{c}{f}", None, formula=f'IF({nota}="","",{nota}*{c}$13)' if pondera else nota)
        final = f"ROUND(ROUND(SUM(F{f}:K{f}),4),0)" if pondera else f"SUM(F{f}:K{f})"
        if d.get("con_cualitativa"):
            minima = f"{d.get('nota_minima') or 0:g}"
            aprueba_todo = "".join(f",N({c}{f})+0.00001>={minima}*{c}$13" for c in
                                   (num_a_col(6 + k) for k in range(len(unidades)))) if pondera else ""
            final = f'IF(AND({final}>={minima}{aprueba_todo}),{final},"{EN_DESARROLLO}")'
        h.set(f"L{f}", None, formula=f'IF(COUNT(F{f}:K{f})=0,"",{final})')
    ultima = 14 + len(d["estudiantes"])

    def copiar(f_plantilla, f):
        est, at = plantilla_est[f_plantilla]
        h.fila(f, at, est)

    base = ultima + 2 - 30  # desplazamiento respecto de la plantilla (fila 30 = título)
    for fp in range(29, 39):
        copiar(fp, fp + base)
    t, enc, f1, f2 = 30 + base, 31 + base, 32 + base, 33 + base
    h.set(f"A{t}", textos["A30"])
    h.combinar(f"A{t}:L{t}")
    for c in ("A", "C", "D", "E", "F", "H", "I", "J", "L"):
        h.set(f"{c}{enc}", textos[f"{c}31"])
    for fila, plantilla_fila, ini, fin, indicador in ((f1, 32, "matricula_inicial", "matricula_final", "retencion"),
                                                      (f2, 33, "evaluados", "aprobados", "rendimiento")):
        h.set(f"A{fila}", textos[f"A{plantilla_fila}"])
        h.set(f"F{fila}", textos[f"F{plantilla_fila}"])
        h.set(f"K{fila}", textos[f"K{plantilla_fila}"])
        h.set(f"C{fila}", r[ini]["F"])
        h.set(f"D{fila}", r[ini]["M"])
        h.set(f"E{fila}", None, formula=f"C{fila}+D{fila}")
        h.set(f"H{fila}", r[fin]["F"])
        h.set(f"I{fila}", r[fin]["M"])
        h.set(f"J{fila}", None, formula=f"H{fila}+I{fila}")
        h.set(f"L{fila}", None, formula=f'IF(E{fila}=0,"",J{fila}/E{fila})')
    for fila in (enc, f1, f2):
        h.combinar(f"A{fila}:B{fila}")
        h.combinar(f"F{fila}:G{fila}")

    s = 37 + base
    h.set(f"A{s}", None, formula="Portada!C13")
    h.set(f"A{s + 1}", textos["A38"])
    h.set(f"H{s + 1}", textos["H38"])
    for fila in (s, s + 1):
        h.combinar(f"A{fila}:F{fila}")
        h.combinar(f"H{fila}:L{fila}")
    return {"retencion": f"L{f1}", "rendimiento": f"L{f2}", "fila_matricula": f1, "fila_rendimiento": f2}


def _informe_memoria(lb, d, r, asis, modulo):
    h = lb.hoja("Informe Memoria")
    cm = "'Calif. por Módulo'"
    fm = modulo["fila_matricula"]
    for celda, col in (("B14", "C"), ("C14", "D"), ("D14", "E")):
        h.set(celda, None, formula=f"{cm}!{col}{fm}")
    for celda, col in (("B15", "H"), ("C15", "I"), ("D15", "J")):
        h.set(celda, None, formula=f"{cm}!{col}{fm}")
    h.set("E10", d.get("fecha_informe"))
    h.set("C19", d.get("concl_programacion"))
    h.set("A21", r["unidades_impartidas"] / r["unidades_programadas"] if r["unidades_programadas"] else None)
    h.set("B21", r["horas_impartidas"] / d["carga_horaria"] if d.get("carga_horaria") else None)
    h.set("C23", d.get("concl_asistencia"))
    if asis:
        h.set("A25", None, formula=f"Asistencia!{asis['promedio_general']}")
    else:
        h.set("A25", r["asistencia"])
    h.set("B25", None, formula=f"{cm}!{modulo['retencion']}")
    h.set("B27", d.get("concl_rendimiento"))
    h.set("A28", None, formula=f"{cm}!{modulo['rendimiento']}")
    h.set("A30", d.get("concl_incidencias"))
    h.set("A32", d.get("propuestas_mejora"))
    h.set("B34", None, formula="Portada!C13")


def _valoracion(lb, d, r, modulo):
    h = lb.hoja("Valoración del Curso")
    cm = "'Calif. por Módulo'"
    h.set("A4", f"Estimado Facilitador: {d.get('docente') or ''}")
    for campo, fila in PREGUNTAS_VALORACION:
        h.set(f"J{fila}", "X" if d.get(campo) == 1 else None)
        h.set(f"L{fila}", "X" if d.get(campo) == 0 else None)
    if d.get("val_puntaje") is not None:
        c = num_a_col(3 + int(d["val_puntaje"]))  # C13 = 0 ... M13 = 10
        h.set(f"{c}13", f"({int(d['val_puntaje'])})")
    h.set("B17", r["unidades_programadas"])
    h.set("G17", r["unidades_impartidas"])
    h.set("J17", None, formula='IF(B17=0,"",G17/B17)')
    h.set("B19", d.get("carga_horaria"))
    h.set("G19", r["horas_impartidas"])
    h.set("J19", None, formula='IF(B19=0,"",G19/B19)')
    sin_dato = not con_asistencia(d) and not d["sesiones"]  # Va aparte: lo escribe el docente
    h.set("B21", None if sin_dato else r["asistencia_esperada"])
    h.set("G21", None if sin_dato else r["asistencia_real"])
    h.set("J21", None, formula='IF(B21=0,"",G21/B21)')
    fm, fr = modulo["fila_matricula"], modulo["fila_rendimiento"]
    h.set("B23", None, formula=f"{cm}!E{fr}")
    h.set("G23", None, formula=f"{cm}!J{fr}")
    h.set("J23", None, formula=f"{cm}!L{fr}")
    h.set("B25", None, formula=f"{cm}!E{fm}")
    h.set("G25", None, formula=f"{cm}!J{fm}")
    h.set("J25", None, formula=f"{cm}!L{fm}")
    h.set("B32", None, formula="Portada!C13")
    h.set("L32", d.get("fecha_valoracion"))
