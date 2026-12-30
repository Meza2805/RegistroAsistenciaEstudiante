"""
Mínimos de calidad que exige INATEC y borrador de las conclusiones del Informe Memoria.

Los avisos sirven durante el curso: se calculan con lo registrado hasta hoy e indican si el mínimo
todavía se puede alcanzar. El borrador solo afirma lo que está en los datos; lo que solo sabe el docente
queda entre corchetes.
"""
import math
from datetime import date

from cuaderno import fechas
from cuaderno.generador import AUSENTE, PRESENTE, analizar_notas, nota_final, resumen
from cuaderno.notas import BASE, pesos_completos, proyeccion

MINIMOS = {"asistencia": 0.70, "retencion": 0.80, "rendimiento": 0.80, "horas": 0.90}
NOMBRES = {"asistencia": "Asistencia", "retencion": "Retención", "rendimiento": "Rendimiento",
           "horas": "Carga horaria"}
MARGEN = 0.05  # A menos de 5 puntos del mínimo se considera en riesgo
FALTAS_SEGUIDAS = 2


def pct(x):
    return "—" if x is None else f"{x * 100:.1f}".removesuffix(".0") + " %"


def _n(cantidad, singular, plural=None):
    return f"{cantidad} {singular if cantidad == 1 else plural or singular + 's'}"


def _lista(partes):
    return ", ".join(partes[:-1]) + " y " + partes[-1] if len(partes) > 1 else "".join(partes)


def etapa(datos, hoy=None):
    """{"estado": 'sin_empezar'|'en_curso'|'terminado', "dadas": clases registradas, "total": previstas o None}"""
    hoy = hoy or date.today()
    ini, fin, dadas = datos.get("fecha_inicio"), datos.get("fecha_fin"), len(datos["sesiones"])
    if fin and hoy > fin:
        return {"estado": "terminado", "dadas": dadas, "total": dadas}
    total = None
    if ini and fin and ini <= fin and datos["dias_clase"]:
        previstas, _ = fechas.calendario(ini, datos["dias_clase"], 400)
        total = max(dadas, sum(1 for f in previstas if f <= fin))
    return {"estado": "sin_empezar" if ini and hoy < ini and not dadas else "en_curso", "dadas": dadas, "total": total}


def _nivel(valor, minimo):
    return "bajo" if valor < minimo else "riesgo" if valor < minimo + MARGEN else "ok"


def _asistencia(datos, r, e):
    if r["asistencia"] is None:
        return None, "sin_datos", ("La lleva en un documento aparte." if datos.get("con_asistencia") == 0 else
                                   "Aún no hay asistencia registrada.")
    valor, minimo = r["asistencia"], MINIMOS["asistencia"]
    detalle = f"{r['asistencia_real']} de {r['asistencia_esperada']} asistencias"
    faltan = (e["total"] or 0) - e["dadas"]
    if e["estado"] == "en_curso" and faltan > 0 and valor < minimo + MARGEN:
        matricula, activos = r["matricula_inicial"]["total"], r["matricula_final"]["total"]
        necesarias = math.ceil(minimo * matricula * e["total"] - 1e-9) - r["asistencia_real"]
        por_clase = math.ceil(necesarias / faltan - 1e-9)
        if necesarias > activos * faltan:
            maximo = (r["asistencia_real"] + activos * faltan) / (matricula * e["total"])
            detalle += f". Ya no puede llegar al {pct(minimo)}: lo máximo posible es {pct(maximo)}"
        elif por_clase > 0:
            detalle += (f". Para cerrar en {pct(minimo)} deben asistir en promedio {por_clase} de {activos} "
                        f"en las {faltan} clases que faltan" if faltan > 1 else
                        f". Para cerrar en {pct(minimo)} deben asistir {por_clase} de {activos} en la última clase")
    return valor, _nivel(valor, minimo), detalle


def _retencion(r, e):
    inicial, final = r["matricula_inicial"]["total"], r["matricula_final"]["total"]
    if not inicial:
        return None, "sin_datos", "El grupo no tiene estudiantes."
    margen = final - math.ceil(MINIMOS["retencion"] * inicial - 1e-9)
    detalle = f"{final} de {_n(inicial, 'estudiante')}"
    if margen < 0 or e["estado"] == "terminado":
        return r["retencion"], "bajo" if margen < 0 else "ok", detalle
    if margen == 0:
        return r["retencion"], "riesgo", detalle + ". Con un retiro más baja del mínimo"
    return r["retencion"], "ok", detalle + f". Margen: {_n(margen, 'retiro')}"


def _rendimiento(datos, r):
    evaluaciones = [ev for u in datos["unidades"] for ev in u["evaluaciones"]]
    con_nota = {ev for ev, _ in datos["notas"]}
    aplicadas = [ev for ev in evaluaciones if ev["id"] in con_nota]
    if not aplicadas:
        return None, "sin_datos", "Aún no hay notas."
    if datos.get("con_ponderacion"):
        if not pesos_completos(u.get("peso") for u in datos["unidades"]):
            return None, "sin_datos", "Faltan los porcentajes de las unidades."
        a = analizar_notas(datos)
        valor = a["aprueban"] / a["evaluados"]
        return valor, _nivel(valor, MINIMOS["rendimiento"]), (
            f"{a['aprueban']} de {_n(a['evaluados'], 'evaluado')} aprueban" if a["completo"] else
            f"Provisional: {a['aprueban']} de {a['evaluados']} van aprobando ({round(a['aplicados'], 1):g} % del curso evaluado)")
    if len(aplicadas) == len(evaluaciones) and r["puntos_totales"] >= BASE:
        aprobados, evaluados = r["aprobados"]["total"], r["evaluados"]["total"]
        return r["rendimiento"], _nivel(r["rendimiento"], MINIMOS["rendimiento"]), \
            f"{aprobados} de {_n(evaluados, 'evaluado')} aprueban"
    # A mitad de curso (o si faltan evaluaciones por crear) se compara con lo ya evaluado, no con los 100 puntos
    posibles, total = sum(ev["puntos"] for ev in aplicadas), r["puntos_totales"]
    evaluados = [e for e in datos["estudiantes"] if any((ev["id"], e["id"]) in datos["notas"] for ev in aplicadas)]
    van_bien = sum(1 for e in evaluados if (proyeccion(nota_final(datos, e["id"]), posibles, total) or 0)
                   >= (datos.get("nota_minima") or 0) - 1e-9)
    valor = van_bien / len(evaluados)
    return valor, _nivel(valor, MINIMOS["rendimiento"]), \
        f"Provisional: {van_bien} de {len(evaluados)} van aprobando ({posibles:g} de {total:g} puntos evaluados)"


def _horas(datos, r, e, hoy):
    carga = datos.get("carga_horaria")
    actividades = [a for u in datos["unidades"] for a in u["actividades"]]
    if not carga or not r["horas_plan"]:
        return None, "sin_datos", "Falta la carga horaria o las horas del plan."
    if e["estado"] == "terminado":
        valor = r["horas_impartidas"] / carga
        return valor, _nivel(valor, MINIMOS["horas"]), f"{r['horas_impartidas']:g} de {carga:g} horas"
    pasadas = [a for a in actividades if a.get("fecha") and a["fecha"] <= hoy]
    programadas = sum(a.get("horas") or 0 for a in pasadas)
    if not programadas:
        return None, "sin_datos", "Aún no hay actividades programadas hasta hoy."
    dadas = sum(a.get("horas") or 0 for a in pasadas if a.get("impartida") == 1)
    sin_marcar = sum(1 for a in pasadas if a.get("impartida") is None)
    detalle = f"{dadas:g} de {programadas:g} horas programadas hasta hoy"
    if sin_marcar:
        detalle += (f". {_n(sin_marcar, 'actividad', 'actividades')} sin indicar si se "
                    + ("impartió" if sin_marcar == 1 else "impartieron"))
    return dadas / programadas, _nivel(dadas / programadas, MINIMOS["horas"]), detalle


def evaluar(datos, hoy=None):
    """[{"clave", "nombre", "valor", "minimo", "nivel": 'ok'|'riesgo'|'bajo'|'sin_datos', "detalle"}]"""
    hoy = hoy or date.today()
    r, e = resumen(datos), etapa(datos, hoy)
    salida = []
    for clave, (valor, nivel, detalle) in (("asistencia", _asistencia(datos, r, e)), ("retencion", _retencion(r, e)),
                                           ("rendimiento", _rendimiento(datos, r)), ("horas", _horas(datos, r, e, hoy))):
        if nivel == "riesgo" and e["estado"] == "terminado":
            nivel = "ok"  # Cerró sobre el mínimo: ya no hay riesgo
        salida.append({"clave": clave, "nombre": NOMBRES[clave], "valor": valor, "minimo": MINIMOS[clave],
                       "nivel": nivel, "detalle": detalle if detalle.endswith(".") else detalle + "."})
    return salida


def por_contactar(datos):
    """[(estudiante, cantidad)] de estudiantes activos que faltaron a las últimas clases, de más a menos."""
    salida = []
    for e in datos["estudiantes"]:
        if not e["activo"]:
            continue
        n = 0
        for s in reversed(datos["sesiones"]):
            if s["estados"].get(e["id"]) not in AUSENTE:
                break
            n += 1
        if n >= FALTAS_SEGUIDAS:
            salida.append((e, n))
    return sorted(salida, key=lambda x: (-x[1], x[0]["nombre"]))


# ---------------------------------------------------------------------------
# Borrador del Informe Memoria
# ---------------------------------------------------------------------------

def _programacion(datos, r):
    carga = datos.get("carga_horaria")
    actividades = [a for u in datos["unidades"] for a in u["actividades"]]
    partes = []
    if carga and r["horas_plan"]:
        partes.append(f"Se impartieron {r['horas_impartidas']:g} de las {carga:g} horas del módulo "
                      f"({pct(r['horas_impartidas'] / carga)}) y se completaron {r['unidades_impartidas']} de "
                      f"{_n(r['unidades_programadas'], 'unidad programada', 'unidades programadas')}.")
    no_dadas = [a for a in actividades if a.get("impartida") == 0]
    if no_dadas:
        partes.append(f"{_n(len(no_dadas), 'actividad')} no se impartió en la fecha programada: "
                      if len(no_dadas) == 1 else
                      f"{len(no_dadas)} actividades no se impartieron en la fecha programada: ")
        partes[-1] += _lista([f"«{a['actividad']}»" for a in no_dadas]) + "."
    elif actividades and all(a.get("impartida") == 1 for a in actividades):
        partes.append("Todas las actividades del plan se impartieron según lo programado.")
    pendientes = sum(1 for a in actividades if a.get("impartida") is None)
    if pendientes:
        partes.append(f"[Indique en el plan si se impartieron {_n(pendientes, 'actividad', 'actividades')} "
                      "y vuelva a generar este texto.]")
    return " ".join(partes) or "[Complete el plan calendario y la carga horaria.]"


def _asistencia_y_retencion(datos, r):
    if not datos["estudiantes"]:
        return "[Inscriba a los estudiantes del grupo.]"
    ini, fin = r["matricula_inicial"], r["matricula_final"]
    bajas = ini["total"] - fin["total"]
    sexos = f" ({_n(ini['F'], 'mujer', 'mujeres')} y {_n(ini['M'], 'varón', 'varones')})" \
        if ini["F"] + ini["M"] == ini["total"] else ""
    if ini["total"] == 1:
        texto = f"Se matriculó 1 estudiante{sexos}, "
    else:
        texto = f"De los {ini['total']} estudiantes matriculados{sexos}, "
    texto += (f"{bajas} {'causó' if bajas == 1 else 'causaron'} baja y {fin['total']} "
              f"{'finalizó' if fin['total'] == 1 else 'finalizaron'} el curso" if bajas else
              "que finalizó el curso" if ini["total"] == 1 else "todos finalizaron el curso")
    partes = [texto + f", para una retención del {pct(r['retencion'])}."]
    if datos["sesiones"]:
        partes.append(f"La asistencia fue del {pct(r['asistencia'])}: {r['asistencia_real']} de "
                      f"{r['asistencia_esperada']} asistencias esperadas en {_n(len(datos['sesiones']), 'clase')}.")
        retirados = [e for e in datos["estudiantes"] if not e["activo"]]
        nunca = sum(1 for e in retirados if not any(s["estados"].get(e["id"]) in PRESENTE for s in datos["sesiones"]))
        if nunca:
            partes.append(f"{nunca} de los estudiantes que causaron baja no {'asistió' if nunca == 1 else 'asistieron'} "
                          "a ninguna clase.")
        excusas = sum(1 for s in datos["sesiones"] for v in s["estados"].values() if v in ("E", "J"))
        if excusas:
            partes.append(f"{_n(excusas, 'ausencia')} {'fue justificada' if excusas == 1 else 'fueron justificadas'}.")
    else:
        partes.append("[Indique el porcentaje de asistencia.]" if datos.get("con_asistencia") == 0 else
                      "[No hay asistencia registrada.]")
    bajos = [n for k, n in (("asistencia", "la asistencia"), ("retencion", "la retención"))
             if r[k] is not None and r[k] < MINIMOS[k]]
    if bajos:
        minimos = _lista([pct(MINIMOS[k]) for k in ("asistencia", "retencion") if r[k] is not None and r[k] < MINIMOS[k]])
        verbo = "quedó por debajo del mínimo" if len(bajos) == 1 else "quedaron por debajo de los mínimos"
        partes.append(f"{_lista(bajos).capitalize()} {verbo} de INATEC ({minimos}). "
                      "[Indique las causas y las acciones que tomó.]")
    return " ".join(partes)


def _rendimiento_academico(datos, r):
    evaluados, aprobados = r["evaluados"]["total"], r["aprobados"]["total"]
    if not evaluados:
        return "[Registre las calificaciones.]"
    ids = {ev["id"] for u in datos["unidades"] for ev in u["evaluaciones"]}
    con_nota = {est for ev, est in datos["notas"] if ev in ids}
    promedio = sum(nota_final(datos, e["id"]) for e in datos["estudiantes"] if e["id"] in con_nota) / evaluados
    partes = [f"De {_n(evaluados, 'estudiante evaluado', 'estudiantes evaluados')}, {aprobados} "
              f"{'aprobó' if aprobados == 1 else 'aprobaron'} el módulo, para un rendimiento del "
              f"{pct(r['rendimiento'])} y una nota promedio de {promedio:.1f}.".replace(".0.", ".")]
    sin_nota = sum(1 for e in datos["estudiantes"] if e["activo"] and e["id"] not in con_nota)
    if sin_nota:
        partes.append(f"{_n(sin_nota, 'estudiante activo', 'estudiantes activos')} no "
                      f"{'fue evaluado' if sin_nota == 1 else 'fueron evaluados'}.")
    if r["rendimiento"] < MINIMOS["rendimiento"]:
        partes.append(f"El rendimiento quedó por debajo del mínimo de INATEC ({pct(MINIMOS['rendimiento'])}). "
                      "[Indique las causas y las acciones que tomó.]")
    unidades = [u["nombre"] for u in datos["unidades"]]
    if unidades:
        partes.append(f"El curso abarcó {_lista(unidades)}.")
    partes.append("[Describa qué lograron hacer los estudiantes.]")
    return " ".join(partes)


def _incidencias(datos):
    casos = [a for u in datos["unidades"] for a in u["actividades"] if a.get("incidencias")]
    if not casos:
        return "No se registraron incidencias en el plan calendario. [Agregue otra situación relevante, si la hubo.]"
    lineas = [f"- {a['actividad']}" + (f" ({a['fecha']:%d/%m/%Y})" if a.get("fecha") else "") + f": {a['incidencias']}"
              + (f" Recuperación: {a['estrategia']}" if a.get("estrategia") else "") for a in casos]
    return "Durante el curso se registraron estas incidencias:\n" + "\n".join(lineas)


def _propuestas(r):
    ideas = []
    if r["asistencia"] is not None and r["asistencia"] < MINIMOS["asistencia"]:
        ideas.append("Dar seguimiento a cada estudiante desde su segunda inasistencia consecutiva.")
    if r["retencion"] is not None and r["retencion"] < MINIMOS["retencion"]:
        ideas.append("Confirmar la disponibilidad de los matriculados antes de iniciar y contactar en la primera "
                     "semana a quienes no se presenten.")
    if r["rendimiento"] is not None and r["rendimiento"] < MINIMOS["rendimiento"]:
        ideas.append("Programar un reforzamiento antes de las evaluaciones de mayor puntaje.")
    if not ideas:
        return "[Escriba sus propuestas de mejora para este curso.]"
    return "\n".join(f"- {i}" for i in ideas) + "\n[Confirme estas propuestas o cámbielas por las suyas.]"


def borrador(datos):
    """Texto propuesto para cada campo del Informe Memoria."""
    r = resumen(datos)
    return {"concl_programacion": _programacion(datos, r), "concl_asistencia": _asistencia_y_retencion(datos, r),
            "concl_rendimiento": _rendimiento_academico(datos, r), "concl_incidencias": _incidencias(datos),
            "propuestas_mejora": _propuestas(r)}
