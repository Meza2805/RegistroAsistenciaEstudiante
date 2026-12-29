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
    if sede:
        id_ec, anterior = carnet_de(f[0], sede[0]) if f else (None, "")
        carnet = d["carnet"].upper()
        if anterior and not carnet:
            return f"El carnet no se puede dejar vacío. Tenía el {anterior}."
        if carnet and database.verificar_carnet_duplicado(sede[0], carnet, id_ec):
            return f"El carnet {carnet} ya es de otro estudiante de esa sede."
    return None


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
        id_ec, anterior = carnet_de(id_est, sede[0])
        if id_ec is None:
            database.asignar_carnet_centro(id_est, sede[0], d["carnet"].upper())
        elif anterior != d["carnet"].upper():
            database.actualizar_carnet_centro(id_ec, sede[0], d["carnet"].upper())
    return id_est
