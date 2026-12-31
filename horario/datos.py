"""
Los datos de un horario: un diccionario que se guarda como texto JSON en la base, uno por semestre.

    nombre, escuela, cruza_receso
    jornadas:    [{nombre, filas: [[inicio, fin, tipo]]}]; tipo CLASE o el nombre de lo que no se programa (Receso…)
    dias:        [índice de la jornada de cada día, de lunes a viernes]
    secciones:   ["1A", "1B", …]
    asignaturas: [{id, nombre, corto, modo, bloques: {grado: n}}]
    docentes:    [{id, nombre, maximo, no: [[día, bloque]]}]
    da:          {"1A|3": id_docente}
    horario:     [{sec, asig, doc, dia, ini, largo, fija}]
Opcionales (EXTRAS):
    turno:       "" o el nombre que use la escuela; cada turno es un horario aparte
    grados, letras:  las secciones que se ofrecen: [del, al] grado y cuántas letras
    con_guia, guias:  {"1A": id_docente}, quien da Habilidades para la Vida en cada sección
    con_inspectoria:  lo que a un docente le falta para su máximo se cuenta como inspectoría
"""
import copy
import json
import os
import re

from horario.motor import PARTIBLE, SEGUIDOS, SENCILLA, Motor, repartir

CLASE = "Clase"
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes"]
LETRAS, MAX_GRADO = "ABCDEFGHIJ", 12
MODOS = {SEGUIDOS: "90 min seguidos", PARTIBLE: "90 min, se puede partir", SENCILLA: "Siempre 45 min"}
MODOS_CORTOS = {SEGUIDOS: "90 seguidos", PARTIBLE: "90 o partida", SENCILLA: "Siempre 45"}  # Cuando hay muchos grados
MAXIMO = 30
TURNOS = ["Matutino", "Vespertino"]  # Los que se sugieren: se puede escribir otro
EXTRAS = {"turno": "", "grados": [1, 6], "letras": 5, "con_guia": False, "guias": {}, "con_inspectoria": False}


# ---------------------------------------------------------------------------
# Copias en un archivo suelto
# ---------------------------------------------------------------------------

def leer(ruta):
    """Lanza ValueError si no es un horario de SPAE."""
    with open(ruta, encoding="utf-8") as f:
        try:
            d = json.load(f)
        except ValueError as e:
            raise ValueError("El archivo está dañado o no es un horario.") from e
    if not isinstance(d, dict) or not set(nuevo("")) - set(EXTRAS) <= set(d):
        raise ValueError("El archivo no es un horario de SPAE.")
    return completar(d)


def completar(d):
    """Pone lo opcional que falte en un horario guardado con una versión anterior."""
    for k, v in EXTRAS.items():
        d.setdefault(k, copy.deepcopy(v))
    return d


def titulo(d):
    return d["nombre"] + (f" · {d['turno']}" if d["turno"] else "")


def exportar(d, ruta):
    """Escribe primero en otro archivo: un corte de luz no deja el horario a medias."""
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(ruta + ".tmp", ruta)
    return ruta


def nuevo(nombre):
    """Las horas salen del horario que compartió un docente; se pueden cambiar en la pantalla Escuela."""
    normal = [["7:15", "8:00", CLASE], ["8:00", "8:45", CLASE], ["8:45", "9:30", CLASE], ["9:30", "9:45", "Receso"],
              ["9:45", "10:30", CLASE], ["10:30", "11:15", CLASE], ["11:15", "12:00", CLASE]]
    # Receso de 10:00 a 10:15, según el docente que pidió el horario; las clases, repartidas a cada lado
    corta = [["7:15", "8:00", "Habilidades para la Vida"], ["8:00", "8:40", CLASE], ["8:40", "9:20", CLASE],
             ["9:20", "10:00", CLASE], ["10:00", "10:15", "Receso"], ["10:15", "10:50", CLASE], ["10:50", "11:25", CLASE],
             ["11:25", "12:00", CLASE]]
    # Las de 90 minutos, según el docente que pidió el horario (30-dic-2026)
    asignaturas = [("Lengua y Literatura", "LyL", PARTIBLE), ("Inglés", "Inglés", SENCILLA), ("Matemática", "Mate", SENCILLA),
                   ("CCNN", "CCNN", PARTIBLE), ("CCSS", "CCSS", PARTIBLE), ("AEP", "AEP", PARTIBLE), ("TAC", "TAC", SENCILLA),
                   ("DDYM", "DDYM", SENCILLA), ("CV", "CV", SENCILLA)]
    return {"nombre": nombre, "escuela": "", "cruza_receso": False,
            "jornadas": [{"nombre": "Día normal", "filas": normal}, {"nombre": "Día con otro horario", "filas": corta}],
            "dias": [0, 0, 1, 0, 0], "secciones": [],
            "asignaturas": [{"id": i, "nombre": n, "corto": c, "modo": m, "bloques": {}}
                            for i, (n, c, m) in enumerate(asignaturas, 1)],
            "docentes": [], "da": {}, "horario": [], **copy.deepcopy(EXTRAS)}


def copiar_semestre(d, nombre, con_docentes=True):
    """Otro semestre con la misma escuela y asignaturas. Los docentes se conservan, pero no lo que daba cada uno."""
    n = copy.deepcopy(d)
    n.update(nombre=nombre, horario=[], da={}, guias={})
    if not con_docentes:
        n["docentes"] = []
    return n


def copiar_turno(d, turno, entradas):
    """Otro turno de la misma escuela: lo mismo, con las horas corridas. entradas: a qué hora empieza cada tipo de día.
    Las horas que no podía cada docente eran del primer turno."""
    n = copiar_semestre(d, d["nombre"])
    n["turno"] = turno
    for jornada, entra in zip(n["jornadas"], entradas):
        corre = minutos(entra) - minutos(jornada["filas"][0][0])
        jornada["filas"] = [[hora(minutos(a) + corre), hora(minutos(b) + corre), t] for a, b, t in jornada["filas"]]
    for x in n["docentes"]:
        x["no"] = []
    return n


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------

def minutos(texto):
    """'7:15' -> 435, o None."""
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", str(texto))
    return int(m[1]) * 60 + int(m[2]) if m and int(m[1]) < 24 and int(m[2]) < 60 else None


def hora(m):
    return f"{m // 60}:{m % 60:02d}"


def grado(sec):
    """'10A' -> '10'"""
    return sec[:-1]


def grados(d):
    """Los que tienen secciones, en orden."""
    return sorted({grado(s) for s in d["secciones"]}, key=int)


def filas_del_dia(d, dia):
    return d["jornadas"][d["dias"][dia]]["filas"]


def horas(d, dia):
    """[(inicio, fin)] de los bloques de clase de un día."""
    return [(a, b) for a, b, tipo in filas_del_dia(d, dia) if tipo == CLASE]


def tramos(d):
    """Por día, cuántos bloques hay entre recesos: es lo que necesita el motor."""
    salida = []
    for dia in range(len(d["dias"])):
        partes, n = [], 0
        for _, _, tipo in filas_del_dia(d, dia):
            if tipo == CLASE:
                n += 1
            elif n and not d["cruza_receso"]:
                partes.append(n)
                n = 0
        salida.append(partes + ([n] if n else []))
    return salida


def capacidad(d):
    return sum(map(sum, tramos(d)))


def por_id(lista):
    return {x["id"]: x for x in lista}


def bloques(asig, sec):
    return asig["bloques"].get(grado(sec), 0)


def pares(d):
    """[(sección, asignatura, id_docente o None)] de todo lo que se imparte."""
    return [(s, a, d["da"].get(f"{s}|{a['id']}")) for s in d["secciones"] for a in d["asignaturas"] if bloques(a, s)]


def carga(d):
    """{id_docente: bloques por semana}"""
    n = {x["id"]: 0 for x in d["docentes"]}
    for s, a, doc in pares(d):
        if doc in n:
            n[doc] += bloques(a, s)
    return n


def inspectoria(d):
    """{id_docente: horas que completa con inspectoría}, si la escuela lo usa."""
    n = carga(d)
    return {x["id"]: max(0, x["maximo"] - n[x["id"]]) if d["con_inspectoria"] else 0 for x in d["docentes"]}


def la_da_el_guia(d, tipo):
    """True si esa fila de la jornada (Habilidades para la Vida, Consejería…) la da el docente guía."""
    return d["con_guia"] and bool(re.search("habilidad|consejer|gu[ií]a", tipo.lower()))


def poner_guia(d, seccion, doc):
    """Pone o quita al guía. Todas las secciones lo tienen a la misma hora: un docente guía una sola. Devuelve la que deja."""
    if d["guias"].get(seccion) == doc:
        del d["guias"][seccion]
        return None
    deja = next((s for s, x in d["guias"].items() if x == doc), None)
    d["guias"].pop(deja, None)
    d["guias"][seccion] = doc
    return deja


def siguiente_id(lista):
    return max([x["id"] for x in lista], default=0) + 1


def limpiar(d):
    """Quita lo que apunta a una sección, asignatura o docente que ya no existe."""
    docs, asigs = por_id(d["docentes"]), por_id(d["asignaturas"])
    d["da"] = {k: v for k, v in d["da"].items() if v in docs and k.split("|")[0] in d["secciones"]
               and int(k.split("|")[1]) in asigs}
    d["guias"] = {s: x for s, x in d["guias"].items() if s in d["secciones"] and x in docs}
    vigentes = {(s, a["id"]): doc for s, a, doc in pares(d)}
    if any(vigentes.get((h["sec"], h["asig"])) != h["doc"] for h in d["horario"]):
        d["horario"] = [h for h in d["horario"] if vigentes.get((h["sec"], h["asig"])) == h["doc"]]


# ---------------------------------------------------------------------------
# Revisión
# ---------------------------------------------------------------------------

def _n(n, uno, varios=None):
    return f"{n} {uno if n == 1 else varios or uno + 's'}"


def _lista(nombres, tope=3):
    nombres = list(dict.fromkeys(nombres))
    return ", ".join(nombres[:tope]) + (f" y {len(nombres) - tope} más" if len(nombres) > tope else "")


def _dobles_fijas(cargas):
    """Clases de 90 que no se pueden partir."""
    return sum(repartir(b, m).count(2) for b, m in cargas if m == SEGUIDOS)


def revisar(d):
    """(impiden, avisos): listas de (paso donde se corrige, texto). Con algo que lo impide, no se busca."""
    mal, avisos = [], []
    if not d["secciones"]:
        mal.append(("escuela", "Marque las secciones de la escuela."))
    for j, jornada in enumerate(d["jornadas"]):
        if j in d["dias"]:
            texto = error_jornada(jornada["filas"])
            if texto:
                mal.append(("escuela", f"{jornada['nombre']}: {texto}"))
    if mal:
        return mal, avisos
    total, caben = capacidad(d), sum(n // 2 for t in tramos(d) for n in t)
    for g in grados(d):
        n = sum(a["bloques"].get(g, 0) for a in d["asignaturas"])
        if not n:
            mal.append(("asignaturas", f"{g}.º grado: faltan los bloques por semana de cada asignatura."))
        elif n > total:
            mal.append(("asignaturas", f"{g}.º grado: suma {n} bloques y en la semana solo hay {total}."))
        elif n < total:
            avisos.append(("asignaturas", f"{g}.º grado: suma {n} de {total} bloques; "
                           + ("quedará 1 libre." if total - n == 1 else f"quedarán {total - n} libres.")))
        fijas = _dobles_fijas((a["bloques"].get(g, 0), a["modo"]) for a in d["asignaturas"])
        if fijas > caben:
            mal.append(("asignaturas", f"{g}.º grado: tiene {fijas} clases de 90 minutos que no se pueden partir y en la semana "
                                       f"caben {caben}. Permita partir alguna asignatura."))
    sin = [f"{a['nombre']} de {s}" for s, a, doc in pares(d) if doc is None]
    if sin:
        mal.append(("cargas", ("Falta el docente de " if len(sin) == 1 else f"Faltan los docentes de {len(sin)} clases: ") + _lista(sin) + "."))
    sin = [s for s in d["secciones"] if s not in d["guias"]]
    if d["con_guia"] and sin:
        avisos.append(("cargas", f"Falta el docente guía de {_lista(sin)}."))
    n = carga(d)
    for x in d["docentes"]:
        no = {tuple(l) for l in x["no"]}
        libres = sum((dia, b) not in no for dia, partes in enumerate(tramos(d)) for b in range(sum(partes)))
        if n[x["id"]] > libres:
            mal.append(("docentes", f"{x['nombre']} tiene {_n(n[x['id']], 'bloque')} de clase, pero solo puede en {libres}."))
        elif n[x["id"]] > x["maximo"]:
            avisos.append(("cargas", f"{x['nombre']} pasa de su máximo: {n[x['id']]} de {x['maximo']} bloques."))
        elif not n[x["id"]] and not d["con_inspectoria"]:
            avisos.append(("cargas", f"{x['nombre']} no tiene clases asignadas."))
        fijas = _dobles_fijas((bloques(a, s), a["modo"]) for s, a, doc in pares(d) if doc == x["id"])
        if fijas > caben:
            mal.append(("cargas", f"{x['nombre']} tiene {fijas} clases de 90 minutos que no se pueden partir y en la semana "
                                  f"caben {caben}."))
    if not mal:
        mal += _horas_sin_docentes(d, total)
    return mal, avisos


def _horas_sin_docentes(d, total):
    """Horas en que las secciones sin bloques libres no alcanzan a tener un docente cada una."""
    llenas = [s for s in d["secciones"] if sum(bloques(a, s) for a in d["asignaturas"]) == total]
    dan, no = {}, {x["id"]: {tuple(l) for l in x["no"]} for x in d["docentes"]}
    for s, _, doc in pares(d):
        dan.setdefault(s, set()).add(doc)
    mal = []
    for dia, partes in enumerate(tramos(d)):
        for b in range(sum(partes)):
            pueden = {doc for s in llenas for doc in dan[s] if (dia, b) not in no[doc]}
            if len(pueden) < len(llenas):
                mal.append(("docentes", f"El {DIAS[dia].lower()} a las {horas(d, dia)[b][0]} hay {len(llenas)} secciones con clase y "
                                        f"solo {_n(len(pueden), 'docente puede', 'docentes pueden')} a esa hora."))
    return mal


def error_jornada(filas):
    if not any(t == CLASE for _, _, t in filas):
        return "no tiene bloques de clase."
    antes = -1
    for ini, fin, _ in filas:
        a, b = minutos(ini), minutos(fin)
        if a is None or b is None:
            return f"«{ini} - {fin}» no es una hora válida (ej. 7:15)."
        if b <= a:
            return f"la hora {ini} - {fin} termina antes de empezar."
        if a < antes:
            return f"la hora {ini} - {fin} empieza antes de que termine la anterior."
        antes = b
    return None


# ---------------------------------------------------------------------------
# Generar
# ---------------------------------------------------------------------------

def preparar(d, semilla=0):
    """Motor listo para buscar; respeta las clases que se fijaron."""
    return Motor(tramos(d), [(s, a["id"], doc, bloques(a, s), a["modo"]) for s, a, doc in pares(d)],
                 {x["id"]: {tuple(l) for l in x["no"]} for x in d["docentes"]},
                 [(h["sec"], h["asig"], h["doc"], h["largo"], h["dia"], h["ini"]) for h in d["horario"] if h["fija"]], semilla)


def cortes(d):
    """{(día, bloque)} donde empieza un tramo: ahí no puede seguir una clase de 90."""
    s = set()
    for dia, partes in enumerate(tramos(d)):
        b = 0
        for n in partes:
            s.add((dia, b))
            b += n
    return s


def resultado(d, motor):
    """El horario del motor. Dos bloques seguidos de la misma asignatura quedan como una clase de 90."""
    corte, fijas = cortes(d), {(h["sec"], h["dia"], h["ini"] + i): h for h in d["horario"] if h["fija"] for i in range(h["largo"])}
    lista = [dict(h) for h in d["horario"] if h["fija"]]
    modo = {a["id"]: a["modo"] for a in d["asignaturas"]}
    sueltas = []
    for c in motor.clases:
        dia, ini = motor.lugar[c.t]
        if (c.sec, dia, ini) not in fijas:
            sueltas.append({"sec": c.sec, "asig": c.asig, "doc": c.doc, "dia": dia, "ini": ini, "largo": c.largo, "fija": False})
    sueltas.sort(key=lambda h: (h["sec"], h["dia"], h["ini"]))
    for h in sueltas:
        a = lista[-1] if lista else None
        if a and not a["fija"] and h["largo"] == a["largo"] == 1 and modo[h["asig"]] != SENCILLA and \
                (a["sec"], a["asig"], a["dia"], a["ini"] + 1) == (h["sec"], h["asig"], h["dia"], h["ini"]) and \
                (h["dia"], h["ini"]) not in corte:
            a["largo"] = 2
        else:
            lista.append(h)
    return lista


def partidas(d):
    """Cuántas clases de 90 quedaron en dos de 45."""
    puestas = {}
    for h in d["horario"]:
        puestas[h["sec"], h["asig"]] = puestas.get((h["sec"], h["asig"]), 0) + (h["largo"] == 2)
    return sum(max(0, repartir(bloques(a, s), a["modo"]).count(2) - puestas.get((s, a["id"]), 0)) for s, a, _ in pares(d))


def choques(d):
    """Comprobación aparte del motor. Lista de textos; vacía si el horario está bien."""
    mal, ocupado = [], {}
    nom, asig = por_id(d["docentes"]), por_id(d["asignaturas"])
    corte, total = cortes(d), [sum(t) for t in tramos(d)]
    puestos = {}
    for h in d["horario"]:
        donde = f"{h['sec']}, {DIAS[h['dia']].lower()} bloque {h['ini'] + 1}"
        for b in range(h["ini"], h["ini"] + h["largo"]):
            if b >= total[h["dia"]]:
                mal.append(f"{donde}: está fuera de la jornada.")
            if b > h["ini"] and (h["dia"], b) in corte:
                mal.append(f"{donde}: la clase de 90 cruza el receso.")
            for quien in (h["sec"], h["doc"]):
                if (quien, h["dia"], b) in ocupado:
                    mal.append(f"{donde}: {quien if isinstance(quien, str) else nom[quien]['nombre']} ya tiene otra clase.")
                ocupado[quien, h["dia"], b] = h
            if [h["dia"], b] in nom[h["doc"]]["no"]:
                mal.append(f"{donde}: {nom[h['doc']]['nombre']} no puede a esa hora.")
        puestos[h["sec"], h["asig"]] = puestos.get((h["sec"], h["asig"]), 0) + h["largo"]
    for s, a, _ in pares(d):
        n = puestos.pop((s, a["id"]), 0)
        if n != bloques(a, s):
            mal.append(f"{s}: {a['nombre']} tiene {n} de {bloques(a, s)} bloques.")
    mal += [f"{s}: sobra {asig[a]['nombre']}." for s, a in puestos]
    return mal


# ---------------------------------------------------------------------------
# Cambios a mano
# ---------------------------------------------------------------------------

def cambio(d, h, dia, ini):
    """
    Lleva h a otro lugar de su sección; lo que hubiera ahí pasa al lugar de h. Devuelve (nuevas posiciones, None) o
    (None, motivo). Las posiciones son [(clase, día, bloque)].
    """
    if h["fija"]:
        return None, "Está fijada. Suéltela para moverla."
    if ini + h["largo"] > sum(tramos(d)[dia]):
        return None, "No cabe: la clase dura 90 minutos."
    nom, corte = por_id(d["docentes"]), cortes(d)
    if (h["dia"], h["ini"]) == (dia, ini):
        return None, "Ya está ahí."
    otras = [o for o in d["horario"] if o["sec"] == h["sec"] and o is not h and o["dia"] == dia
             and o["ini"] < ini + h["largo"] and ini < o["ini"] + o["largo"]]
    if any(o["fija"] for o in otras):
        return None, "Ahí hay una clase fijada."
    nuevas = [(h, dia, ini)] + [(o, h["dia"], h["ini"] + o["ini"] - ini) for o in otras]
    movidas = [id(x) for x, _, _ in nuevas]
    ocupado = {(q, o["dia"], b): o for o in d["horario"] if id(o) not in movidas
               for q in (o["sec"], o["doc"]) for b in range(o["ini"], o["ini"] + o["largo"])}
    for x, di, i in nuevas:
        if i < 0 or i + x["largo"] > sum(tramos(d)[di]):
            return None, "Las clases no duran lo mismo: no se pueden cambiar una por otra."
        for b in range(i, i + x["largo"]):
            if b > i and (di, b) in corte:
                return None, "Una clase de 90 minutos quedaría cortada por el receso."
            doc = nom[x["doc"]]
            if [di, b] in doc["no"]:
                return None, f"{doc['nombre']} no puede {DIAS[di].lower()} a las {horas(d, di)[b][0]}."
            if (x["doc"], di, b) in ocupado:
                return None, f"{doc['nombre']} está en {ocupado[x['doc'], di, b]['sec']} {DIAS[di].lower()} a las {horas(d, di)[b][0]}."
            if (x["sec"], di, b) in ocupado:
                return None, "Las clases no duran lo mismo: no se pueden cambiar una por otra."
            ocupado[x["doc"], di, b] = ocupado[x["sec"], di, b] = x
    return nuevas, None


def aplicar(nuevas):
    for h, dia, ini in nuevas:
        h["dia"], h["ini"] = dia, ini


def partir(d, h):
    """Una clase de 90 pasa a dos de 45, que se mueven por separado."""
    h["largo"] = 1
    d["horario"].append(dict(h, ini=h["ini"] + 1))


# ---------------------------------------------------------------------------
# Ejemplo
# ---------------------------------------------------------------------------

def ejemplo():
    """Escuela inventada, para conocer el programa: 16 secciones, un docente por sección y especialistas."""
    d = nuevo("Ejemplo")
    d["escuela"] = "Escuela de Ejemplo"
    d["secciones"] = [g + l for g, n in zip("123456", (3, 3, 3, 3, 2, 2)) for l in LETRAS[:n]]
    for a, n in zip(d["asignaturas"], (8, 2, 5, 4, 4, 2, 2, 2, 1)):
        a["bloques"] = {g: n for g in "123456"}
    nombres = "Ana María|Carlos|Lucía|Mario|Rosa|Pedro|Elena|Jorge|Marta|Luis|Silvia|Raúl|Carmen|Óscar|Julia|Iván".split("|")
    d["docentes"] = [{"id": i, "nombre": f"{n} (ejemplo)", "maximo": MAXIMO, "no": []} for i, n in enumerate(nombres, 1)]
    for i, n in enumerate(("Inglés", "AEP", "TAC", "Apoyo"), 17):
        d["docentes"].append({"id": i, "nombre": f"Docente de {n} (ejemplo)", "maximo": MAXIMO, "no": []})
    especial = {2: 17, 6: 18, 7: 19}
    for k, s in enumerate(d["secciones"]):
        for a in d["asignaturas"]:
            doc = especial.get(a["id"], k + 1)
            if k == 15 and doc in (17, 18, 19):  # 16 secciones × 2 pasan de 30
                doc = 20
            d["da"][f"{s}|{a['id']}"] = doc
    d.update(con_guia=True, con_inspectoria=True, guias={s: k for k, s in enumerate(d["secciones"], 1)})
    return d
