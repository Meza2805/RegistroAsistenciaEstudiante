"""
Pestaña Inscripciones: los estudiantes del grupo y, a la derecha, el buscador para agregar otros.

Quien no esté registrado se registra e inscribe en un solo paso. Los datos que pide el Cuaderno Docente (sexo y
carnet) se completan aquí mismo.
"""
import tkinter as tk
from tkinter import filedialog, messagebox

import database
from cuaderno import lista
from cuaderno.generador import PRESENTE
from views import ficha_estudiante as ficha
from views import tema, ui
from views.importar_estudiantes import ImportarEstudiantes
from views.permisos import tiene_permiso, verificar_permiso

FALTA = "⚠ Falta"


class InscripcionesTab(tk.Frame):
    FILTROS = [("todos", "Todos"), ("activos", "Activos"), ("retirados", "Retirados"), ("faltan", "Con datos por completar")]

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="white")
        self.usuario_id = usuario_id
        self._edita = tiene_permiso(usuario_id, "grupos", "editar")
        self._registra = tiene_permiso(usuario_id, "estudiantes", "editar")
        self._datos, self._sede, self._filtro = [], None, "todos"
        barra = tk.Frame(self, bg="white", padx=16, pady=12)
        barra.pack(fill="x")
        if self._edita and self._registra:
            ui.Boton(barra, "Importar de Excel", self.importar_excel).pack(side="right", padx=(16, 0))
        self.grupo = ui.SelectorGrupo(barra, self._grupo_elegido, inactivos=True)
        self.grupo.pack(side="left", fill="x", expand=True)

        cuerpo = tk.Frame(self, bg="white")
        cuerpo.pack(expand=True, fill="both", padx=16, pady=(0, 16))
        cuerpo.rowconfigure(0, weight=1)
        cuerpo.columnconfigure(0, weight=5, uniform="p")
        self._construir_inscritos(cuerpo).grid(row=0, column=0, sticky="nsew")
        if self._edita:
            cuerpo.columnconfigure(1, weight=3, uniform="p")
            self._construir_agregar(cuerpo).grid(row=0, column=1, sticky="nsew", padx=(16, 0))
        self.refrescar()

    # --- construcción ---
    def _construir_inscritos(self, parent):
        m = tk.Frame(parent, bg="white")
        cab = tk.Frame(m, bg="white")
        cab.pack(fill="x", pady=(0, 10))
        self.chips = {}
        for clave, _ in self.FILTROS:
            b = self.chips[clave] = tk.Button(cab, relief="flat", bd=0, padx=11, pady=6, cursor="hand2",
                                              font=(tema.FUENTE, 9, "bold"), activebackground=tema.ELEGIDO,
                                              command=lambda c=clave: self.filtrar(c))
            b.pack(side="left", padx=(0, 6))
        pie = tk.Frame(m, bg="white")
        pie.pack(side="bottom", fill="x", pady=(12, 0))
        self.btn_editar = ui.Boton(pie, "Editar datos", self.editar)
        self.btn_quitar = ui.Boton(pie, "Quitar del grupo", self.quitar, "peligro")
        self.btn_volver = ui.Boton(pie, "Volver a inscribir", self.reinscribir)
        if self._registra:
            self.btn_editar.pack(side="left")
        self.lbl_pie = ui.ayuda(pie, "")
        self.lbl_pie.pack(side="left", padx=12)
        self.inscritos = ui.Tabla(m, [("est", "Estudiante", 210, "w"), ("doc", "Documento", 138, "w"),
                                      ("tel", "Teléfono", 85, "w"), ("sexo", "Sexo", 68, "w"), ("carnet", "Carnet", 105, "w"),
                                      ("asist", "Asistencia", 85, "center")],
                                  self._elegido, self.editar, vacio="Todavía no hay estudiantes en este grupo.\n"
                                  "Búsquelos a la derecha o impórtelos de Excel.", opcionales=("tel", "doc"),
                                  minimo_larga=200)
        self.inscritos.pack(expand=True, fill="both")
        return m

    def _construir_agregar(self, parent):
        fondo = "#f7f9fa"
        m = tk.Frame(parent, bg=fondo, padx=14, pady=12)
        cab = tk.Frame(m, bg=fondo)
        cab.pack(fill="x", pady=(0, 8))
        ui.etiqueta(cab, "Agregar al grupo", font=(tema.FUENTE, 12, "bold")).pack(side="left")
        if self._registra:
            ui.Boton(cab, "＋  Nuevo", self.registrar, padx=10, pady=4).pack(side="right")
        marco, self.var_buscar = ui.buscador(m, self._buscar, "Nombre o cédula…")
        marco.pack(fill="x", pady=(0, 8))
        self.ent_buscar = marco.winfo_children()[1]
        self.ent_buscar.bind("<Return>", lambda e: self._entrar())
        self.ent_buscar.bind("<Down>", lambda e: self._bajar())
        pie = tk.Frame(m, bg=fondo)
        pie.pack(side="bottom", fill="x", pady=(10, 0))
        self.lbl_agregar = ui.ayuda(pie, "")
        self.lbl_agregar.pack(side="bottom", fill="x", pady=(6, 0))
        self.lbl_agregar.bind("<Configure>", lambda e: self.lbl_agregar.config(wraplength=max(e.width, 80)))
        self.btn_inscribir = ui.Boton(pie, "Inscribir", self.inscribir, "exito")
        self.btn_registrar = ui.Boton(pie, "Registrar e inscribir", self.registrar, "primario")
        self.disponibles = ui.Tabla(m, [("est", "Estudiante", 190, "w"), ("doc", "Documento", 138, "w")],
                                    lambda i: self._pintar_agregar(), self.inscribir, multiple=True,
                                    vacio="No hay más estudiantes por inscribir.")
        self.disponibles.pack(expand=True, fill="both")
        return m

    # --- carga ---
    def refrescar(self):
        self.grupo.refrescar()
        self.cargar()

    def _grupo_elegido(self):
        ui.Sesion.grupo = self.grupo.id()
        self._filtro = "todos"
        self.cargar()

    def cargar(self):
        id_g = self.grupo.id()
        self._datos, self._sede, clases = [], None, 0
        exige = bool(id_g) and database.grupo_genera_cuaderno(id_g)
        if id_g:
            fila = next(r for r in database.obtener_todos_grupos() if r[0] == id_g)
            self._sede = fila[15], fila[3]
            curso = database.obtener_datos_cuaderno(id_g)
            extra, clases = {e["id"]: e for e in curso["estudiantes"]}, len(curso["sesiones"])
            for r in database.obtener_estudiantes_de_grupo(id_g):
                e = extra[r[1]]
                self._datos.append({
                    "ins": r[0], "est": r[1], "nombre": f"{r[4]}, {r[3]}", "doc": ui.cedula(r[2]), "tel": r[5] or "",
                    "activo": bool(r[7]), "sexo": e["sexo"], "carnet": e["carnet"],
                    "faltan": exige and (not e["sexo"] or not e["carnet"]),
                    "asistencia": sum(1 for s in curso["sesiones"] if s["estados"].get(r[1]) in PRESENTE)})
        self._clases, self._exige = clases, exige
        # Lo que la sede no pide o todavía no existe no ocupa espacio
        self.inscritos.ocultar(*(() if exige else ("carnet",)), *(() if clases else ("asist",)))
        self._pintar_inscritos()
        if self._edita:
            en_grupo = {d["est"] for d in self._datos}  # Los activos ya no vienen: solo quedan los retirados
            self.disponibles.poner((e[0], (f"{e[3]}, {e[2]}" + ("  (retirado)" if e[0] in en_grupo else ""),
                                           ui.cedula(e[1])), "")
                                   for e in (database.obtener_estudiantes_no_inscritos(id_g) if id_g else []))
            self._pintar_agregar()

    # --- inscritos ---
    def filtrar(self, clave):
        self._filtro = clave
        self._pintar_inscritos()

    def _pintar_inscritos(self):
        grupos = {"todos": self._datos, "activos": [d for d in self._datos if d["activo"]],
                  "retirados": [d for d in self._datos if not d["activo"]],
                  "faltan": [d for d in self._datos if d["faltan"]]}
        if not grupos[self._filtro]:
            self._filtro = "todos"
        for clave, texto in self.FILTROS:
            b, n = self.chips[clave], len(grupos[clave])
            b.pack_forget()
            if n or clave in ("todos", "activos"):
                b.pack(side="left", padx=(0, 6))
            si = clave == self._filtro
            aviso = clave == "faltan"
            b.config(text=f"{texto}  {n}", bg=(tema.AVISO if aviso else tema.PRIMARIO) if si else
                     "#fdf3e1" if aviso else "#e8edf1", fg="white" if si else "#8a5a0b" if aviso else tema.TINTA)

        def dato(valor):
            return valor or (FALTA if self._exige else "")
        self.inscritos.poner((d["ins"], (d["nombre"] + ("" if d["activo"] else "  (retirado)"), d["doc"], d["tel"],
                                         dato(d["sexo"]), dato(d["carnet"]),
                                         f"{d['asistencia']} de {self._clases}" if self._clases else ""),
                              "" if d["activo"] else "inactivo") for d in grupos[self._filtro])

    def _actual(self):
        i = self.inscritos.id()
        return next((d for d in self._datos if d["ins"] == i), None)

    def _elegido(self, _id=None):
        d = self._actual()
        self.btn_editar.habilitar(d is not None)
        self.btn_quitar.pack_forget()
        self.btn_volver.pack_forget()
        if d and not d["activo"] and self._edita:
            self.btn_volver.pack(side="right")
        elif not d or d["activo"]:
            self.btn_quitar.pack(side="right")
            self.btn_quitar.habilitar(d is not None)
        self.lbl_pie.config(text="Doble clic para editar o completar los datos" if self._registra and self._datos and not d
                            else "")

    def editar(self):
        d = self._actual()
        if not d or not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        f = ficha.buscar(d["est"])
        v = ficha.pedir(self, "Datos del estudiante", ficha.campos(f, self._sede),
                        lambda x: ficha.validar(x, f, self._sede))
        if v and self._guardar(v, f) is not None:
            self.cargar()
            self.inscritos.elegir(d["ins"])
            ui.avisar(self, "Cambios guardados")

    def _guardar(self, v, f):
        """Id del estudiante, o None si la base no aceptó los datos."""
        try:
            return ficha.guardar(v, f, self.usuario_id, self._sede)
        except database.sqlite3.Error as e:
            messagebox.showerror("Error", f"No se pudo guardar.\n\nDetalle: {e}")
            return None

    def quitar(self):
        d = self._actual()
        if not d or not d["activo"] or not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        id_ins, borrada = d["ins"], False
        if database.inscripcion_sin_registros(id_ins):
            por_error = messagebox.askyesnocancel(
                "Quitar del grupo",
                f"{d['nombre']} no tiene asistencia ni notas en el grupo.\n\n¿Lo inscribió por error?\n\n"
                "Sí: se elimina la inscripción y no cuenta en la matrícula.\n"
                "No: queda como retirado y cuenta en la matrícula inicial, la asistencia y la retención.")
            if por_error is None:
                return
            borrada = por_error and database.eliminar_inscripcion(id_ins)
            if not borrada:
                database.desinscribir_estudiante(id_ins)
        elif messagebox.askyesno("Quitar del grupo", f"¿Desea dar de baja a {d['nombre']}?\n\n"
                                 "Su asistencia y sus notas no se borran, y puede volver a inscribirse."
                                 + ("\nEn el Cuaderno Docente, las clases siguientes cuentan como ausencia, como pide INATEC."
                                    if self._exige else "")):
            database.desinscribir_estudiante(id_ins)
        else:
            return
        self.cargar()
        ui.avisar(self, "Inscripción eliminada" if borrada else "Queda como retirado")

    def reinscribir(self):
        d = self._actual()
        if d and not d["activo"]:
            self._inscribir([d["est"]])
            self.inscritos.elegir(d["ins"])

    # --- agregar ---
    def _visibles(self):
        return self.disponibles.tree.get_children()

    def _buscar(self, texto):
        self.disponibles.filtrar(texto)
        self._pintar_agregar()

    def _pintar_agregar(self):
        """Un solo botón: inscribir a quien se eligió o registrar a quien no aparece."""
        n, visibles, busca = len(self.disponibles.ids()), len(self._visibles()), self.var_buscar.get().strip()
        nadie = bool(busca) and not visibles and self._registra and bool(self.grupo.id())
        self.btn_inscribir.pack_forget()
        self.btn_registrar.pack_forget()
        (self.btn_registrar if nadie else self.btn_inscribir).pack(fill="x")
        self.btn_inscribir.habilitar(n > 0)
        self.btn_inscribir.config(text=f"Inscribir {n} estudiantes" if n > 1 else "Inscribir")
        self.lbl_agregar.config(text=f"«{busca}» no está en la lista. Regístrelo y quedará inscrito." if nadie else
                                "Enter lo inscribe." if busca and visibles == 1 else
                                "Doble clic inscribe. Con Ctrl o Mayús + clic elige varios.")

    def _entrar(self):
        visibles = self._visibles()
        if len(visibles) == 1:
            self._inscribir([int(visibles[0])])
        elif not visibles and self.var_buscar.get().strip():
            self.registrar()
        elif visibles:
            self._bajar()
        return "break"

    def _bajar(self):
        visibles = self._visibles()
        if visibles:
            self.disponibles.tree.focus_set()
            self.disponibles.tree.focus(visibles[0])
            self.disponibles.tree.selection_set(visibles[0])
        return "break"

    def inscribir(self):
        self._inscribir(self.disponibles.ids())

    def _inscribir(self, ids):
        id_g = self.grupo.id()
        if not id_g or not ids or not verificar_permiso(self.usuario_id, "grupos", "editar"):
            return
        n = sum(1 for i in ids if database.inscribir_estudiante(id_g, i))
        self._filtro = "todos"
        self.cargar()
        if not n:
            messagebox.showerror("Error", "No se pudo inscribir. Puede que ya esté en el grupo.")
            return
        ui.avisar(self, "Estudiante inscrito" if n == 1 else f"{n} estudiantes inscritos")
        if self.var_buscar.get():  # Listo para buscar al siguiente
            self.var_buscar.set("")
            self.ent_buscar.focus_set()
        nuevo = next((d["ins"] for d in self._datos if d["est"] == ids[0]), None)
        if nuevo:
            self.inscritos.elegir(nuevo)

    def registrar(self):
        """Registra a alguien nuevo, con lo que se escribió en el buscador, y lo inscribe."""
        if not self.grupo.id():
            messagebox.showwarning("Atención", "Primero cree un grupo en la pestaña Grupos.")
            return
        if not verificar_permiso(self.usuario_id, "grupos", "editar") or \
                not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        texto, inicial = self.var_buscar.get().strip(), {}
        if texto and not self._visibles():
            if any(c.isdigit() for c in texto):
                inicial = {"doc": texto.upper()}
            else:
                inicial = dict(zip(("nombres", "apellidos"), lista.separar_nombre(texto)))
        v = ficha.pedir(self, "Registrar e inscribir", ficha.campos(None, self._sede, inicial),
                        lambda x: ficha.validar(x, None, self._sede))
        id_est = self._guardar(v, None) if v else None
        if id_est:
            self._inscribir([id_est])

    def importar_excel(self):
        """Inscribe en el grupo elegido la lista de estudiantes de un archivo .xlsx."""
        if not verificar_permiso(self.usuario_id, "grupos", "editar") or \
                not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        id_g = self.grupo.id()
        if not id_g:
            messagebox.showwarning("Atención", "Primero cree un grupo en la pestaña Grupos.")
            return
        ruta = filedialog.askopenfilename(title="Lista de estudiantes", filetypes=[("Libro de Excel", "*.xlsx")])
        if not ruta:
            return
        try:
            datos = lista.leer(ruta)
        except lista.ListaInvalida as e:
            messagebox.showerror("No se pudo importar", str(e))
            return
        ImportarEstudiantes(self, self.usuario_id, id_g, ruta, datos, self.cargar)
