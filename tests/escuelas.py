"""Escuelas ficticias para probar el motor. Los bloques por asignatura son inventados y suman 30."""
from horario.motor import PARTIBLE, SEGUIDOS, SENCILLA

PLAN = {"LyL": 8, "Mat": 6, "CCNN": 4, "CCSS": 4, "Ing": 2, "AEP": 2, "TAC": 2, "DDYM": 1, "CV": 1}
NORMAL = [[3, 3]] * 5


def modos(lyl=PARTIBLE):
    return {a: SENCILLA if n <= 2 else lyl if a in ("LyL", "Mat") else PARTIBLE for a, n in PLAN.items()}


def de_aula(n=16, modo=PARTIBLE):
    """Cada sección con su docente; Inglés, TAC y AEP los dan especialistas."""
    m, c = modos(modo), []
    for s in range(n):
        for a, b in PLAN.items():
            d = f"{a}{s // 15}" if a in ("Ing", "TAC", "AEP") else f"Guía{s}"
            c.append((s, a, d, b, m[a]))
    return c


def por_asignatura(n=16, modo=PARTIBLE, tope=30):
    """El caso más duro: cada docente da una asignatura en muchas secciones, hasta llenar sus 30 bloques."""
    m, c, carga, k = modos(modo), [], {}, 0
    for a, b in PLAN.items():
        k += 1
        for s in range(n):
            if carga.get(k, 0) + b > tope:
                k += 1
            carga[k] = carga.get(k, 0) + b
            c.append((s, a, k, b, m[a]))
    return c


def completa(n=16, modo=PARTIBLE):
    """Sin margen: 16 docentes con exactamente 30 bloques, mezclando asignaturas y secciones."""
    import random
    r, m = random.Random(3), modos(modo)
    piezas = [(s, a, b) for s in range(n) for a, b in PLAN.items()]
    while True:
        r.shuffle(piezas)
        carga, c = [0] * n, []
        for s, a, b in sorted(piezas, key=lambda p: -p[2]):
            d = min(range(n), key=lambda d: (carga[d] + b > 30, carga[d]))
            carga[d] += b
            c.append((s, a, d, b, m[a]))
        if max(carga) == 30:
            return c
