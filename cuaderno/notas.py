"""
Cálculos de las notas. Sin interfaz ni base de datos.

Sin porcentajes, las evaluaciones del curso suman 100 puntos y la nota final es la suma. Con porcentajes (opcional en
cada grupo), cada unidad se califica sobre 100 y aporta su porcentaje; la nota final se redondea, y quien reprueba una
unidad no aprueba el curso aunque la nota final le alcance.
"""
import math

BASE = 100  # INATEC: las evaluaciones del curso suman 100 puntos


def proyeccion(obtenido, aplicados, total):
    """Nota final si el estudiante sigue como va. Mientras falten evaluaciones por crear, se cuenta sobre 100."""
    return obtenido / aplicados * max(total, BASE) if aplicados else None


LIMITE_AUSENCIAS = 0.30  # INATEC: con 30 % de ausencias, justificadas o no, se reprueba
MIN_CLASES = 5           # Con menos clases, una sola falta ya sería un porcentaje alto


def demasiadas_ausencias(ausencias, clases):
    return clases >= MIN_CLASES and ausencias / clases >= LIMITE_AUSENCIAS - 1e-9


def redondear(nota):
    """Al entero más cercano; la mitad sube (87.5 → 88)."""
    return math.floor(round(nota, 4) + 0.5)


def bases(totales):
    """
    {unidad: puntos sobre los que se califica}, a partir de los que suman sus evaluaciones. Son 100, y lo que falte se
    nota; salvo que el curso entero sume 100 (40 + 60, como sin porcentajes): entonces son los puntos de cada unidad.
    """
    if abs(sum(totales.values()) - BASE) < 0.01:
        return {u: t or BASE for u, t in totales.items()}
    return {u: max(t, BASE) for u, t in totales.items()}


def nota_unidad(suma, base):
    return round(suma / base * 100, 2)


def pesos_completos(pesos):
    pesos = list(pesos)
    return bool(pesos) and None not in pesos and abs(sum(pesos) - 100) < 0.01


def analizar_con_pesos(evaluaciones, estudiantes, notas, nota_minima, unidades):
    """Como analizar, con unidades: {id_unidad: (porcentaje o None, [id_evaluacion])}. Los puntos son del curso."""
    puntos = dict(evaluaciones)
    base = bases({u: sum(puntos[ev] for ev in evs) for u, (_, evs) in unidades.items()})
    valor = {ev: puntos[ev] * (peso or 0) / base[u] for u, (peso, evs) in unidades.items() for ev in evs}
    r = analizar([(ev, valor[ev]) for ev, _ in evaluaciones], estudiantes,
                 {(ev, i): n * valor[ev] / puntos[ev] for (ev, i), n in notas.items() if ev in valor}, nota_minima)
    for ev, col in r["columnas"].items():  # Los promedios de cada evaluación van en sus propios puntos
        puestas = [notas[ev, i] for i, _ in estudiantes if (ev, i) in notas]
        col["promedio"] = sum(puestas) / len(puestas) if puestas else None
    for i, f in r["filas"].items():
        f["bajas"] = []
        if f["obtenido"] is None:
            continue
        f["obtenido"] = 0
        for u, (peso, evs) in unidades.items():
            con_nota = [ev for ev in evs if (ev, i) in notas]
            aplicadas = [ev for ev in evs if r["columnas"][ev]["aplicada"]]
            suma = sum(notas[ev, i] for ev in con_nota)
            f["obtenido"] += nota_unidad(suma, base[u]) * (peso or 0) / 100
            sobre = base[u] if r["completo"] else sum(puntos[ev] for ev in aplicadas)
            if aplicadas and nota_unidad(suma, sobre) < nota_minima:
                f["bajas"].append(u)
        final = proyeccion(f["obtenido"], r["aplicados"], r["total"])
        f["aprueba"] = final is not None and redondear(final) >= nota_minima and not f["bajas"]
        if r["completo"]:
            f["obtenido"] = redondear(f["obtenido"])
    r["aprueban"] = sum(1 for f in r["filas"].values() if f["obtenido"] is not None and f["aprueba"])
    return r


def analizar(evaluaciones, estudiantes, notas, nota_minima):
    """
    evaluaciones: [(id, puntos)]; estudiantes: [(id, activo)]; notas: {(id_evaluacion, id_estudiante): nota}.
    Una evaluación está aplicada desde su primera nota; lo que falte en ella queda pendiente (solo activos).
    """
    ids = [i for i, _ in estudiantes]
    activos = [i for i, activo in estudiantes if activo]
    columnas, pendientes = {}, []
    for ev, _ in evaluaciones:
        puestas = [notas[ev, i] for i in ids if (ev, i) in notas]
        columnas[ev] = {"puestas": sum(1 for i in activos if (ev, i) in notas), "activos": len(activos),
                        "aplicada": bool(puestas), "promedio": sum(puestas) / len(puestas) if puestas else None}
        if puestas:
            pendientes += [(ev, i) for i in activos if (ev, i) not in notas]
    aplicadas = [ev for ev, _ in evaluaciones if columnas[ev]["aplicada"]]
    valor = dict(evaluaciones)
    puntos, total = sum(p for ev, p in evaluaciones if ev in aplicadas), sum(p for _, p in evaluaciones)
    completo = bool(aplicadas) and len(aplicadas) == len(evaluaciones) and total >= BASE - 1e-6

    filas = {}
    for i, activo in estudiantes:
        con_nota = [ev for ev in aplicadas if (ev, i) in notas]
        obtenido = sum(notas[ev, i] for ev in con_nota)
        posible = sum(valor[ev] for ev in con_nota)
        if not posible:  # Sin notas, o solo en unidades que todavía no tienen porcentaje
            con_nota = []
        final = proyeccion(obtenido, puntos, total)
        filas[i] = {"obtenido": obtenido if con_nota else None, "faltan": sum(1 for _, x in pendientes if x == i),
                    "aprueba": final >= nota_minima - 1e-9 if con_nota else None,
                    # Sobre lo que ya tiene calificado: una nota pendiente no es un cero
                    "proporcion": obtenido / posible if con_nota else None, "activo": activo}
    evaluados = [f for f in filas.values() if f["obtenido"] is not None]
    return {"columnas": columnas, "filas": filas, "pendientes": pendientes, "total": total, "aplicados": puntos,
            "n_aplicadas": len(aplicadas), "completo": completo, "evaluados": len(evaluados),
            "aprueban": sum(1 for f in evaluados if f["aprueba"]),
            "promedio": sum(f["proporcion"] for f in evaluados) / len(evaluados) if evaluados else None}


def leer_columna(texto, maximo):
    """
    Notas copiadas de Excel, una por línea → [nota o None si la celda estaba vacía].
    Lanza ValueError con el motivo si alguna no sirve.
    """
    lineas = texto.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n").split("\n")
    notas = []
    for n, linea in enumerate(lineas, 1):
        if "\t" in linea.strip():
            raise ValueError("Copie una sola columna de notas, sin los nombres.")
        t = linea.strip().replace(",", ".")
        try:
            nota = float(t) if t else None
        except ValueError:
            raise ValueError(f"En la línea {n} dice «{linea.strip()}», que no es un número.") from None
        if nota is not None and not 0 <= nota <= maximo:
            raise ValueError(f"En la línea {n} dice {linea.strip()}, y la evaluación vale {maximo:g} puntos.")
        notas.append(nota)
    if not any(n is not None for n in notas):
        raise ValueError("No hay notas en lo copiado.")
    return notas
