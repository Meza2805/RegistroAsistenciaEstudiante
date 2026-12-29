import re
import tkinter as tk

import database
from views import ui
from views.catalogos_view import CatalogoView

CEDULA, PARTIDA = "Cédula de identidad", "Partida de nacimiento"
SEXOS = {"Sin indicar": None, "Femenino": "F", "Masculino": "M"}


class ListaEstudiantes(CatalogoView):
    titulo, texto = "Estudiantes", "Registro general. Para inscribirlos en un grupo vaya a Grupos → Inscripciones"
    nuevo, singular = "Nuevo estudiante", "estudiante"
    modulo = "estudiantes"
    columnas = [("doc", "Documento", 150, "w"), ("apellidos", "Apellidos", 200, "w"), ("nombres", "Nombres", 200, "w"),
                ("sexo", "Sexo", 60, "w"), ("tel", "Teléfono", 100, "w")]
    k_estado = 5
    al_desactivar = "Deja de ofrecerse para inscribirlo en grupos. Su asistencia y sus notas se conservan."

    def datos(self):
        return sorted(database.obtener_todos_estudiantes(), key=lambda f: ui.normalizar(f"{f[3]} {f[2]}"))

    def valores(self, f):
        return ui.cedula(f[1]), f[3], f[2], f[11] or "", f[4] or ""

    def nombre(self, f):
        return f"{f[2]} {f[3]}"

    def campos(self, f):
        es_cedula = not f or re.fullmatch(r"\d{13}[A-Z]", f[1])
        return [[("tipo", "Tipo de documento", "combo", CEDULA if es_cedula else PARTIDA, [CEDULA, PARTIDA]),
                 ("doc", "Número *", "texto", f and ui.cedula(f[1]), None)],
                [("nombres", "Nombres *", "texto", f and f[2], None),
                 ("apellidos", "Apellidos *", "texto", f and f[3], None)],
                [("sexo", "Sexo", "combo", next(k for k, v in SEXOS.items() if v == (f[11] if f else None)), list(SEXOS)),
                 ("tel", "Teléfono", "texto", f and f[4], "8 dígitos")],
                ("dir", "Dirección", "area", f and f[10], None)]

    def pedir_datos(self, titulo, campos, validar):
        dlg = ui.FormDialogo(self, titulo, campos, validar, "Los nombres se guardan en mayúsculas.")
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
        self.wait_window(dlg)
        return dlg.resultado

    @staticmethod
    def _documento(d):
        return re.sub(r"[\s-]", "", d["doc"]).upper()

    @staticmethod
    def _telefono(d):
        return re.sub(r"[\s-]", "", d["tel"])

    def validar(self, d, id_reg):
        doc, tel = self._documento(d), self._telefono(d)
        if not doc or not d["nombres"] or not d["apellidos"]:
            return "Escriba el documento, los nombres y los apellidos."
        if d["tipo"] == CEDULA and not re.fullmatch(r"[0-9]{13}[A-Z]", doc):
            return "La cédula lleva 13 números y una letra. Ej. 001-010190-0001A."
        if d["tipo"] == PARTIDA and not (8 <= len(doc) <= 15 and doc.isalnum()):
            return "La partida lleva de 8 a 15 letras o números."
        repetido = next((f for f in self._filas.values() if f[1] == doc and f[0] != id_reg), None)
        if repetido:
            return f"Ese documento ya es de {self.nombre(repetido)}."
        anterior = self._filas[id_reg][4] if id_reg else ""
        if tel and d["tel"] != anterior and not re.fullmatch(r"[0-9]{8}", tel):
            return "El teléfono lleva 8 dígitos."

    def guardar(self, d, id_reg):
        anterior = self._filas[id_reg][4] if id_reg else ""
        doc, nombres, apellidos = self._documento(d), d["nombres"].upper(), d["apellidos"].upper()
        tel = d["tel"] if d["tel"] == anterior else self._telefono(d)
        if id_reg:
            database.actualizar_estudiante(id_reg, doc, nombres, apellidos, d["dir"].upper(), tel, self.usuario_id,
                                           SEXOS[d["sexo"]])
        else:
            database.insertar_estudiante(doc, nombres, apellidos, "", d["dir"].upper(), tel, self.usuario_id,
                                         SEXOS[d["sexo"]])

    def poner_estado(self, id_reg, activo):
        (database.activar_estudiante if activo else database.desactivar_estudiante)(id_reg, self.usuario_id)


class CarnetsView(CatalogoView):
    titulo, texto = "Carnets por sede", "El número de carnet que cada institución da a sus estudiantes"
    nuevo, singular = "Asignar carnet", "carnet"
    modulo = "estudiantes"
    columnas = [("doc", "Documento", 150, "w"), ("est", "Estudiante", 260, "w"), ("sede", "Sede", 220, "w"),
                ("carnet", "Carnet", 140, "w")]
    k_estado = None
    auditable = False

    def datos(self):
        return sorted(database.obtener_todos_carnets(), key=lambda f: ui.normalizar(f"{f[3]} {f[2]}"))

    def valores(self, f):
        return ui.cedula(f[1]), f"{f[3]}, {f[2]}", self._sede(f[4], f[9]), f[5]

    @staticmethod
    def _sede(nombre, institucion):
        return " · ".join(p for p in (nombre, institucion) if p)

    def campos(self, f):
        self._sedes = {self._sede(c[1], c[2]): c[0] for c in database.obtener_todos_centros()
                       if c[3] or (f and c[0] == f[8])}
        sede = next((k for k, v in self._sedes.items() if f and v == f[8]), "")
        if f:  # El carnet es de quien es: solo cambian la sede y el número
            texto = f"{f[3]}, {f[2]}"
            self._estudiantes = {texto: f[7]}
            est = ("est", "Estudiante", "fijo", texto, None)
        else:
            self._estudiantes = {f"{e[3]}, {e[2]}  ({ui.cedula(e[1])})": e[0]
                                 for e in database.obtener_todos_estudiantes() if e[5]}
            est = ("est", "Estudiante *", "buscar", "", sorted(self._estudiantes, key=ui.normalizar))
        return [est, ("sede", "Sede *", "combo", sede or (next(iter(self._sedes)) if len(self._sedes) == 1 else ""),
                      list(self._sedes)),
                ("carnet", "Número de carnet *", "texto", f and f[5], None)]

    def validar(self, d, id_reg):
        id_est, id_centro, carnet = self._estudiantes.get(d["est"]), self._sedes.get(d["sede"]), d["carnet"].upper()
        if not id_est:
            return "Elija un estudiante de la lista."
        if not id_centro or not carnet:
            return "Elija la sede y escriba el número de carnet."
        if database.verificar_asignacion_existente(id_est, id_centro, id_reg):
            return "Este estudiante ya tiene un carnet en esa sede."
        if database.verificar_carnet_duplicado(id_centro, carnet, id_reg):
            return f"El carnet {carnet} ya es de otro estudiante de esa sede."

    def guardar(self, d, id_reg):
        id_centro, carnet = self._sedes[d["sede"]], d["carnet"].upper()
        if id_reg:
            return database.actualizar_carnet_centro(id_reg, id_centro, carnet)
        return database.asignar_carnet_centro(self._estudiantes[d["est"]], id_centro, carnet)


class EstudiantesView(ui.SeccionesView):
    titulo = "ESTUDIANTES"
    SECCIONES = [("Registro", "registro", ListaEstudiantes, None), ("Carnets por sede", "carnets", CarnetsView, None)]
