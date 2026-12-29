"""Calendario de clases: días de clase de un curso y reparto de las actividades de un plan en fechas nuevas."""
from datetime import date, timedelta

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _domingo_de_pascua(anio):
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mes, dia = divmod(h + m - 7 * n + 114, 31)
    return date(anio, mes, dia + 1)


def feriados(anio):
    """{fecha: nombre} de los feriados nacionales de Nicaragua (Código del Trabajo, art. 66)."""
    pascua = _domingo_de_pascua(anio)
    return {
        date(anio, 1, 1): "Año Nuevo",
        pascua - timedelta(days=3): "Jueves Santo",
        pascua - timedelta(days=2): "Viernes Santo",
        date(anio, 5, 1): "Día del Trabajo",
        date(anio, 7, 19): "19 de Julio",
        date(anio, 9, 14): "Batalla de San Jacinto",
        date(anio, 9, 15): "Independencia",
        date(anio, 12, 8): "Inmaculada Concepción",
        date(anio, 12, 25): "Navidad",
    }


def calendario(inicio, dias, cantidad, sin_clase=(), saltar_feriados=True):
    """
    Primeras `cantidad` fechas de clase desde `inicio` en los `dias` indicados ("Martes", ...).
    Retorna (fechas, omitidas), con omitidas = {fecha: motivo}.
    """
    semana = {DIAS.index(d) for d in dias}
    fechas, omitidas = [], {}
    if not semana:
        return fechas, omitidas
    f, limite = inicio, inicio + timedelta(days=366 * 3)
    while len(fechas) < cantidad and f < limite:
        if f.weekday() in semana:
            if f in sin_clase:
                omitidas[f] = "Sin clase"
            elif saltar_feriados and f in feriados(f.year):
                omitidas[f] = feriados(f.year)[f]
            else:
                fechas.append(f)
        f += timedelta(days=1)
    return fechas, omitidas


def agenda(datos, hoy):
    """
    Lo que toca según los días de clase del grupo (datos de database.obtener_datos_cuaderno), o None si no los tiene:
    {"hoy": hay clase hoy, "tomada": ya hay lista de hoy, "proxima": fecha o None,
     "sin_lista": [días de clase de los últimos 7 días sin asistencia registrada]}.
    """
    ini, fin, dias = datos.get("fecha_inicio"), datos.get("fecha_fin"), datos["dias_clase"]
    if not dias:
        return None
    dadas = {s["fecha"] for s in datos["sesiones"]}
    desde = ini or min(dadas, default=hoy)  # Sin fecha de inicio, el curso empieza con su primera lista

    def hay_clase(f):
        return ((not ini or f >= ini) and (not fin or f <= fin) and DIAS[f.weekday()] in dias
                and f not in feriados(f.year))
    siguientes, _ = calendario(max(hoy + timedelta(days=1), ini or hoy), dias, 1)
    recientes = [hoy - timedelta(days=k) for k in range(7, 0, -1)]
    return {"hoy": hay_clase(hoy), "tomada": hoy in dadas,
            "proxima": siguientes[0] if siguientes and (not fin or siguientes[0] <= fin) else None,
            "sin_lista": [f for f in recientes if f >= desde and hay_clase(f) and f not in dadas]}


def clases_del_curso(datos):
    """Cuántos días de clase tuvo un curso (datos de database.obtener_datos_cuaderno), o None si no se sabe."""
    if datos["sesiones"]:
        return len(datos["sesiones"])
    ini, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
    if ini and fin and ini <= fin and datos["dias_clase"]:
        fechas, _ = calendario(ini, datos["dias_clase"], 400)
        return sum(1 for f in fechas if f <= fin) or None
    return None


def repartir(fechas_plan, sesiones, periodo, nuevas):
    """
    Asigna a cada actividad (en el orden del plan) una fecha de `nuevas`.

    Conserva el ritmo del curso anterior: la actividad de su 3.ª clase queda en la 3.ª clase nueva.
    Si las fechas anteriores no sirven (faltan, están desordenadas o fuera de `periodo`), las reparte
    de forma pareja. Si el curso nuevo tiene menos clases, comprime el plan para que quepa.
    """
    total, n = len(fechas_plan), len(nuevas)
    if not total or not n:
        return [None] * total
    ini, fin = periodo
    utiles = (all(fechas_plan) and list(fechas_plan) == sorted(fechas_plan)
              and all((not ini or f >= ini) and (not fin or f <= fin) for f in fechas_plan))
    if utiles:
        clases = sorted(set(fechas_plan) | set(sesiones))
        posiciones = [clases.index(f) for f in fechas_plan]
        clases_antes = len(clases)
    else:
        posiciones, clases_antes = list(range(total)), total
    if clases_antes > n or not utiles:
        posiciones = [p * n // clases_antes for p in posiciones]
    return [nuevas[p] for p in posiciones]
