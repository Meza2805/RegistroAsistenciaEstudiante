"""Cálculos de la pantalla de Calificaciones. Sin interfaz ni base de datos."""

BASE = 100  # INATEC: las evaluaciones del curso suman 100 puntos


def proyeccion(obtenido, aplicados, total):
    """Nota final si el estudiante sigue como va. Mientras falten evaluaciones por crear, se cuenta sobre 100."""
    return obtenido / aplicados * max(total, BASE) if aplicados else None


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
    completo = bool(aplicadas) and len(aplicadas) == len(evaluaciones) and total >= BASE

    filas = {}
    for i, activo in estudiantes:
        con_nota = [ev for ev in aplicadas if (ev, i) in notas]
        obtenido = sum(notas[ev, i] for ev in con_nota)
        final = proyeccion(obtenido, puntos, total)
        filas[i] = {"obtenido": obtenido if con_nota else None, "faltan": sum(1 for _, x in pendientes if x == i),
                    "aprueba": final >= nota_minima - 1e-9 if con_nota else None,
                    # Sobre lo que ya tiene calificado: una nota pendiente no es un cero
                    "proporcion": obtenido / sum(valor[ev] for ev in con_nota) if con_nota else None, "activo": activo}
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
