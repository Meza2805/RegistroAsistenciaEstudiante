"""Formulario de un estudiante. Lo usan Estudiantes → Registro y Grupos → Inscripciones."""
import re
import tkinter as tk

import database
from views import ui

CEDULA, PARTIDA = "Cédula de identidad", "Partida de nacimiento"
SEXOS = {"Sin indicar": None, "Femenino": "F", "Masculino": "M"}


def buscar(id_est):
    """Fila de obtener_todos_estudiantes, o None."""
    return next((e for e in database.obtener_todos_estudiantes() if e[0] == id_est), None)


def carnet_de(id_est, id_centro):
    """(id de la asignación, número) en esa sede, o (None, '')."""
    return next(((c[0], c[5]) for c in database.obtener_todos_carnets() if c[7] == id_est and c[8] == id_centro), (None, ""))


def campos(f=None, sede=None, inicial=None):
    """f: fila del estudiante o None si es nuevo. sede: (id, nombre) para pedir también su carnet. inicial: valores previos."""
    v = {"doc": f and ui.cedula(f[1]), "nombres": f and f[2], "apellidos": f and f[3], **(inicial or {})}
    es_cedula = not f or re.fullmatch(r"\d{13}[A-Z]", f[1])
    lista = [[("tipo", "Tipo de documento", "combo", CEDULA if es_cedula else PARTIDA, [CEDULA, PARTIDA]),
              ("doc", "Número *", "texto", v["doc"], None)],
             [("nombres", "Nombres *", "texto", v["nombres"], None),
              ("apellidos", "Apellidos *", "texto", v["apellidos"], None)],
             [("sexo", "Sexo", "combo", next(k for k, x in SEXOS.items() if x == (f[11] if f else None)), list(SEXOS)),
              ("tel", "Teléfono", "texto", f and f[4], "8 dígitos")]]
    if sede:
        lista.append(("carnet", f"Carnet en {sede[1]}", "texto", carnet_de(f[0], sede[0])[1] if f else "",
                      "Si aún no lo tiene, déjelo vacío."))
    return lista + [("dir", "Dirección", "area", f and f[10], None)]


def pedir(parent, titulo, lista, validador):
    """Abre el formulario y devuelve sus valores, o None si se canceló."""
    dlg = ui.FormDialogo(parent, titulo, lista, validador, "Los nombres se guardan en mayúsculas.")
    doc, tipo = dlg.widgets["doc"], dlg.widgets["tipo"]

    def guiones(e):
        """Pone los guiones de la cédula mientras se escribe, sin estorbar al corregir."""
        if tipo.get() != CEDULA or e.keysym in ("BackSpace", "Delete", "Left", "Right") or \
                doc.index("insert") != doc.index("end"):
            return
        t = re.sub(r"[^0-9A-Z]", "", doc.get().upper())[:14]
        doc.delete(0, tk.END)
        doc.insert(0, "-".join(p for p in (t[:3], t[3:9], t[9:]) if p))
    doc.bind("<KeyRelease>", guiones)
    doc.focus_set()
    parent.wait_window(dlg)
    return dlg.resultado


def _limpio(texto):
    return re.sub(r"[\s-]", "", texto).upper()


def validar(d, f=None, sede=None):
    """Mensaje de error o None."""
    doc, tel = _limpio(d["doc"]), _limpio(d["tel"])
    if not doc or not d["nombres"] or not d["apellidos"]:
        return "Escriba el documento, los nombres y los apellidos."
    if d["tipo"] == CEDULA and not re.fullmatch(r"[0-9]{13}[A-Z]", doc):
        return "La cédula lleva 13 números y una letra. Ej. 001-010190-0001A."
    if d["tipo"] == PARTIDA and not (8 <= len(doc) <= 15 and doc.isalnum()):
        return "La partida lleva de 8 a 15 letras o números."
    repetido = next((e for e in database.obtener_todos_estudiantes() if e[1] == doc and not (f and e[0] == f[0])), None)
    if repetido:
        return f"Ese documento ya es de {repetido[2]} {repetido[3]}" + ("." if repetido[5] else ", que está inactivo.")
    if tel and d["tel"] != (f[4] if f else "") and not re.fullmatch(r"[0-9]{8}", tel):
        return "El teléfono lleva 8 dígitos."
    return error_carnet(f and f[0], sede[0], d["carnet"]) if sede else None


def guardar(d, f, id_usuario, sede=None):
    """Registra o actualiza al estudiante y su carnet. Devuelve su id."""
    doc, nombres, apellidos, direccion = _limpio(d["doc"]), d["nombres"].upper(), d["apellidos"].upper(), d["dir"].upper()
    tel, sexo = d["tel"] if f and d["tel"] == f[4] else _limpio(d["tel"]), SEXOS[d["sexo"]]
    if f:
        id_est = f[0]
        database.actualizar_estudiante(id_est, doc, nombres, apellidos, direccion, tel, id_usuario, sexo)
    else:
        id_est = database.insertar_estudiante(doc, nombres, apellidos, "", direccion, tel, id_usuario, sexo)
    if sede and d["carnet"]:
        guardar_carnet(id_est, sede[0], d["carnet"])
    return id_est


# --- carnet ---
def error_carnet(id_est, id_centro, carnet):
    """Mensaje de error o None. Vacío vale mientras el estudiante no tenga uno."""
    id_ec, anterior = carnet_de(id_est, id_centro) if id_est else (None, "")
    if anterior and not carnet:
        return f"El carnet no se puede dejar vacío. Tenía el {anterior}."
    if carnet and database.verificar_carnet_duplicado(id_centro, carnet.upper(), id_ec):
        return f"El carnet {carnet.upper()} ya es de otro estudiante de esa sede."
    return None


def guardar_carnet(id_est, id_centro, carnet):
    """Asigna o corrige el carnet del estudiante en la sede. False si la base no lo aceptó."""
    id_ec, anterior = carnet_de(id_est, id_centro)
    if id_ec is None:
        return database.asignar_carnet_centro(id_est, id_centro, carnet.upper())
    return anterior == carnet.upper() or database.actualizar_carnet_centro(id_ec, id_centro, carnet.upper())


def nombre_sede(nombre, institucion):
    return " · ".join(p for p in (nombre, institucion) if p)


def pedir_carnet(parent, id_est=None, id_centro=None, cambiar=False):
    """
    Pide el carnet de un estudiante en una sede y lo guarda. True si se guardó. Sin id_est se elige de la lista;
    con cambiar, la sede ya no se elige.
    """
    sedes = {nombre_sede(c[1], c[2]): c[0] for c in database.obtener_todos_centros() if c[3] or c[0] == id_centro}
    sede = next((k for k, v in sedes.items() if v == id_centro), next(iter(sedes)) if len(sedes) == 1 else "")
    if id_est:
        f = buscar(id_est)
        estudiantes = {f"{f[3]}, {f[2]}": id_est}
        est = ("est", "Estudiante", "fijo", next(iter(estudiantes)), None)
    else:
        estudiantes = {f"{e[3]}, {e[2]}  ({ui.cedula(e[1])})": e[0] for e in database.obtener_todos_estudiantes() if e[5]}
        est = ("est", "Estudiante *", "buscar", "", sorted(estudiantes, key=ui.normalizar))

    def error(d):
        id_e, id_c = estudiantes.get(d["est"]), sedes.get(d["sede"])
        if not id_e:
            return "Elija un estudiante de la lista."
        if not id_c or not d["carnet"]:
            return "Elija la sede y escriba el número de carnet."
        if not cambiar and carnet_de(id_e, id_c)[0]:
            return f"Este estudiante ya tiene el carnet {carnet_de(id_e, id_c)[1]} en esa sede."
        return error_carnet(id_e, id_c, d["carnet"])
    d = ui.pedir(parent, "Cambiar carnet" if cambiar else "Asignar carnet",
                 [est, ("sede", "Sede", "fijo", sede, None) if cambiar else ("sede", "Sede *", "combo", sede, list(sedes)),
                  ("carnet", "Número de carnet *", "texto", carnet_de(id_est, id_centro)[1] if cambiar else "", None)], error)
    return bool(d) and guardar_carnet(estudiantes[d["est"]], sedes[d["sede"]], d["carnet"])
