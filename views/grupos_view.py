import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import database
from cuaderno import fechas, lista
from views import tema, ui
from views.calificaciones import CalificacionesTab
from views.catalogos_view import CatalogoView
from views.copiar_grupo import CopiarGrupo
from views.cuaderno_view import CuadernoTab
from views.importar_estudiantes import ImportarEstudiantes
from views.permisos import verificar_permiso


class GruposView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(expand=True, fill="both", padx=20, pady=16)
        self.tab_grupos = ListaGrupos(self.notebook, usuario_id, self)
        self.tab_inscripciones = InscripcionesTab(self.notebook, usuario_id)
        self.tab_calificaciones = CalificacionesTab(self.notebook, usuario_id)
        self.tab_cuaderno = CuadernoTab(self.notebook, usuario_id)
        for tab, texto in ((self.tab_grupos, "Grupos"), (self.tab_inscripciones, "Inscripciones"),
                           (self.tab_calificaciones, "Calificaciones"), (self.tab_cuaderno, "Cuaderno Docente")):
            self.notebook.add(tab, text=texto)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    def _on_tab_change(self, _evento):
        tab = self.notebook.index("current")
        if tab == 0:
            self.tab_grupos.cargar()
        elif tab == 1:
            self.tab_inscripciones.refrescar()
        elif tab == 2:
            self.tab_calificaciones.refrescar()
        else:
            self.tab_cuaderno.refrescar_si_no_hay_cambios()

    def puede_salir(self):
        return self.tab_calificaciones.puede_salir() and self.tab_cuaderno.puede_salir()

    def abrir_inscripciones(self, id_grupo):
        ui.Sesion.grupo = id_grupo
        self.notebook.select(1)
        self.tab_inscripciones.refrescar()

    def abrir_cuaderno(self, id_grupo):
        """Muestra la pestaña del Cuaderno Docente con el grupo indicado."""
        if self.tab_cuaderno.puede_salir():
            ui.Sesion.grupo = id_grupo
            self.notebook.select(3)
            self.tab_cuaderno.refrescar()


# =============================================================================
# GRUPOS
# =============================================================================

class ListaGrupos(CatalogoView):
    # Cada fila: id, asignatura, código asig., sede, institución, año, turno, hora inicio, hora fin, estado,
    #            f_crea, u_crea, f_mod, u_mod, id_asig, id_centro, id_anio, id_turno, código, temporada, días de clase
    nuevo, singular = "Nuevo grupo", "grupo"
    modulo = "grupos"
    columnas = [("codigo", "Código", 160, "w"), ("temporada", "Temporada", 90, "w"),
                ("asignatura", "Asignatura", 220, "w"), ("sede", "Sede", 170, "w"), ("anio", "Año", 60, "w"),
                ("turno", "Turno", 110, "w"), ("dias", "Días", 100, "w"), ("alumnos", "Estudiantes", 95, "center")]
    k_estado = 9
    auditable = False
    al_desactivar = "Deja de aparecer en Inicio, Pasar lista, Calificaciones y Cuaderno Docente. No se borra nada y puede " \
                    "activarse de nuevo."

    def __init__(self, parent, usuario_id, vista):
        self.vista = vista
        super().__init__(parent, usuario_id)

    def acciones(self):
        return [("Copiar grupo", self.copiar), ("Inscribir estudiantes",
                                                lambda: self.vista.abrir_inscripciones(self.tabla.id()))]

    def datos(self):
        return database.obtener_todos_grupos()

    def valores(self, f):
        return f[18] or "", f[19] or "", f[1], f[3], f[5], f[6], \
            ", ".join(d[:3] for d in f[20].split(",") if d), database.contar_estudiantes_grupo(f[0])

    def nombre(self, f):
        return database.etiqueta_grupo(f)

    def poner_estado(self, id_reg, activo):
        (database.activar_grupo if activo else database.desactivar_grupo)(id_reg, self.usuario_id)

    def _formulario(self, id_reg):
        if verificar_permiso(self.usuario_id, "grupos", "editar"):
            FormGrupo(self, self.usuario_id, id_reg, lambda id_g: self._guardado(id_g, nuevo=not id_reg))

    def _guardado(self, id_grupo, nuevo):
        self.cargar()
        self.tabla.elegir(id_grupo)
        ui.avisar(self, "Grupo creado" if nuevo else "Cambios guardados")
        # Sedes como CI Nicaragua exigen el Cuaderno Docente: se ofrece completarlo
        if nuevo and database.grupo_genera_cuaderno(id_grupo) and messagebox.askyesno(
                "Cuaderno Docente", "Este grupo pertenece a una sede que requiere el Cuaderno Docente (INATEC).\n\n"
                "¿Desea completar ahora los datos necesarios para generarlo?"):
            self.vista.abrir_cuaderno(id_grupo)

    def copiar(self):
        """Crea un grupo a partir del elegido, con su plan y evaluaciones en fechas nuevas."""
        if self.tabla.id() is not None and verificar_permiso(self.usuario_id, "grupos", "editar"):
            CopiarGrupo(self, self.usuario_id, self.tabla.id(), self._copiado)

    def _copiado(self, id_nuevo):
        self.cargar()
        self.tabla.elegir(id_nuevo)
        self.vista.abrir_inscripciones(id_nuevo)


# =============================================================================
# INSCRIPCIONES
# =============================================================================

class InscripcionesTab(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="white")
        self.usuario_id = usuario_id
        barra = tk.Frame(self, bg="white", padx=16, pady=12)
        barra.pack(fill="x")
        self.grupo = ui.SelectorGrupo(barra, self._grupo_elegido, inactivos=True)
        ui.Boton(barra, "Importar de Excel", self.importar_excel).pack(side="right", padx=(14, 0))
        self.grupo.pack(side="left")

        cuerpo = tk.Frame(self, bg="white")
        cuerpo.pack(expand=True, fill="both", padx=16, pady=(0, 16))
        cuerpo.rowconfigure(1, weight=1)
        cuerpo.columnconfigure(0, weight=3, uniform="p")
        cuerpo.columnconfigure(1, weight=2, uniform="p")

        # Izquierda: inscritos
        self.lbl_inscritos = ui.etiqueta(cuerpo, "", font=(tema.FUENTE, 11, "bold"))
        self.lbl_inscritos.grid(row=0, column=0, sticky="w", pady=(0, 8))
        self.inscritos = ui.Tabla(cuerpo, [("est", "Estudiante", 230, "w"), ("doc", "Documento", 135, "w"),
                                           ("tel", "Teléfono", 85, "w"), ("estado", "Estado", 80, "w")],
                                  lambda i: self.btn_quitar.habilitar(self._activo(i)),
                                  vacio="Todavía no hay estudiantes en este grupo.\n"
                                        "Elíjalos en la lista de la derecha o impórtelos de Excel.")
        self.inscritos.grid(row=1, column=0, sticky="nsew", padx=(0, 16))
        self.btn_quitar = ui.Boton(cuerpo, "Quitar del grupo", self.quitar, "peligro")
        self.btn_quitar.grid(row=2, column=0, sticky="w", pady=(12, 0))

        # Derecha: disponibles
        cab = tk.Frame(cuerpo, bg="white")
        cab.grid(row=0, column=1, sticky="ew", pady=(0, 8))
        ui.etiqueta(cab, "Disponibles", font=(tema.FUENTE, 11, "bold")).pack(side="left", padx=(0, 12))
        self.disponibles = ui.Tabla(cuerpo, [("est", "Estudiante", 230, "w"), ("doc", "Documento", 135, "w")],
                                    lambda i: self._elegidos(), self.inscribir, multiple=True,
                                    vacio="No hay más estudiantes por inscribir.")
        ui.buscador(cab, self.disponibles.filtrar, ancho=22)[0].pack(side="right", fill="x", expand=True)
        self.disponibles.grid(row=1, column=1, sticky="nsew")
        pie = tk.Frame(cuerpo, bg="white")
        pie.grid(row=2, column=1, sticky="ew", pady=(12, 0))
        self.btn_inscribir = ui.Boton(pie, "Inscribir", self.inscribir, "exito")
        self.btn_inscribir.pack(side="left")
        ui.ayuda(pie, "Ctrl o Mayús + clic para elegir varios").pack(side="left", padx=12)
        self.refrescar()

    def refrescar(self):
        self.grupo.refrescar()
        self.cargar()

    def _grupo_elegido(self):
        ui.Sesion.grupo = self.grupo.id()
        self.cargar()

    def _activo(self, id_ins):
        return any(r[0] == id_ins and r[7] for r in self._datos)

    def _elegidos(self):
        n = len(self.disponibles.ids())
        self.btn_inscribir.habilitar(n > 0)
        self.btn_inscribir.config(text=f"Inscribir {n}" if n > 1 else "Inscribir")

    def cargar(self):
        id_g = self.grupo.id()
        self._datos = database.obtener_estudiantes_de_grupo(id_g) if id_g else []
        self.inscritos.poner((r[0], (f"{r[4]}, {r[3]}", ui.cedula(r[2]), r[5] or "", "Activo" if r[7] else "Retirado"),
                              "" if r[7] else "inactivo") for r in self._datos)
        activos = sum(1 for r in self._datos if r[7])
        retirados = len(self._datos) - activos
        self.lbl_inscritos.config(text=f"Inscritos: {activos}" + (f"  ·  {retirados} "
                                  f"{'retirado' if retirados == 1 else 'retirados'}" if retirados else ""))
        self.disponibles.poner((e[0], (f"{e[3]}, {e[2]}", ui.cedula(e[1])), "")
                               for e in (database.obtener_estudiantes_no_inscritos(id_g) if id_g else []))

    def inscribir(self):
        id_g, ids = self.grupo.id(), self.disponibles.ids()
        if not id_g or not ids or not verificar_permiso(self.usuario_id, "grupos", "editar"):
            return
        n = sum(1 for i in ids if database.inscribir_estudiante(id_g, i))
        self.cargar()
        if n:
            ui.avisar(self, "Estudiante inscrito" if n == 1 else f"{n} estudiantes inscritos")
        else:
            messagebox.showerror("Error", "No se pudo inscribir. Puede que ya esté en el grupo.")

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

    def quitar(self):
        id_ins = self.inscritos.id()
        if id_ins is None or not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        if database.inscripcion_sin_registros(id_ins):
            por_error = messagebox.askyesnocancel(
                "Quitar del grupo",
                "Este estudiante no tiene asistencia ni notas en el grupo.\n\n¿Lo inscribió por error?\n\n"
                "Sí: se elimina la inscripción y no cuenta en la matrícula.\n"
                "No: queda como retirado y cuenta en la matrícula inicial, la asistencia y la retención.")
            if por_error is None:
                return
            if por_error:
                database.eliminar_inscripcion(id_ins)
            else:
                database.desinscribir_estudiante(id_ins)
        elif messagebox.askyesno("Confirmar", "¿Desea dar de baja a este estudiante?\n"
                                 "Su historial no se borra. En el Cuaderno Docente, las clases siguientes "
                                 "cuentan como ausencia, como pide INATEC."):
            database.desinscribir_estudiante(id_ins)
        self.cargar()


# =============================================================================
# FORMULARIO NUEVO / EDITAR GRUPO
# =============================================================================

class FormGrupo(ui.Dialogo):
    """Al guardar, llama a al_guardar(id_grupo)."""

    def __init__(self, parent, usuario_id, id_grupo=None, al_guardar=None):
        super().__init__(parent, "Editar grupo" if id_grupo else "Nuevo grupo")
        self.usuario_id, self.id_grupo, self.al_guardar = usuario_id, id_grupo, al_guardar
        g = next((r for r in database.obtener_todos_grupos() if r[0] == id_grupo), None)

        # Los inactivos no se ofrecen, salvo el que el grupo ya tiene
        def catalogo(filas, k_estado, actual, texto):
            return {texto(r): r[0] for r in filas if r[k_estado] or r[0] == actual}
        self.catalogos = [
            catalogo(database.obtener_todas_asignaturas(), 3, g and g[14], lambda r: f"{r[1]}  ({r[2]})"),
            catalogo(database.obtener_todos_centros(), 3, g and g[15], lambda r: f"{r[1]} · {r[2]}" if r[2] else r[1]),
            catalogo(database.obtener_todos_anios(), 3, g and g[16], lambda r: str(r[1])),
            catalogo(database.obtener_todos_turnos(), 4, g and g[17], lambda r: f"{r[1]}  ({r[2]} - {r[3]})")]
        self.con_temporada = {r[0] for r in database.obtener_todos_centros() if r[8]}
        anio_actual = next((r[0] for r in database.obtener_todos_anios() if r[2] and r[3]), None)
        elegidos = list(g[14:18]) if g else [None, None, anio_actual, None]

        self.vars = [tk.StringVar(self) for _ in range(4)]
        fila = None
        combos = []
        for i, (texto, var, cat) in enumerate(zip(("Asignatura *", "Sede *", "Año lectivo *", "Turno *"), self.vars,
                                                  self.catalogos)):
            var.set(next((k for k, v in cat.items() if v == elegidos[i]), next(iter(cat)) if len(cat) == 1 else ""))
            fila = self.fila() if i == 2 else fila
            combos.append(self.campo(texto, lambda p, v=var, c=cat: ttk.Combobox(
                p, textvariable=v, values=list(c), state="readonly", width=26 if v is self.vars[3] else 10), en=fila if i > 1 else None))
        actuales = g[20].split(",") if g else []
        self.vars_dias = {d: tk.BooleanVar(self, d in actuales) for d in fechas.DIAS}
        self.campo("Días de clase", self._dias, "Para avisarle en Inicio cuando haya clase o falte una lista.")
        self.var_codigo = tk.StringVar(self, g[18] if g else "")
        self.campo("Código de grupo", lambda p: ui.entrada(p, textvariable=self.var_codigo),
                   "Ej. CCA-0193-10-2026. No se repite; si aún no lo tiene, déjelo vacío.")
        # Temporada: solo visible en sedes con Cuaderno Docente (CI Nicaragua)
        self.var_temporada = tk.StringVar(self, g[19] if g else "")
        self.campo("Temporada", lambda p: ui.entrada(p, textvariable=self.var_temporada), "Ej. XIV")
        self.marco_temporada = self.cuerpo.winfo_children()[-1]
        self.vars[1].trace_add("write", self._mostrar_temporada)
        self.botones("Guardar", self._guardar)
        self._mostrar_temporada()
        self.mostrar(combos[0])
        vacio = next((n for n, c in zip(("asignaturas", "sedes", "años lectivos", "turnos"), self.catalogos) if not c), None)
        if vacio:
            self.error(f"Todavía no hay {vacio}. Agréguelos primero en Configuración.")

    def _dias(self, parent):
        marco = tk.Frame(parent, bg="white")
        for dia, var in self.vars_dias.items():
            ui.casilla(marco, dia[:3], var).pack(side="left", padx=(0, 6))
        return marco

    def _id(self, i):
        return self.catalogos[i].get(self.vars[i].get())

    def _mostrar_temporada(self, *_):
        if self._id(1) in self.con_temporada:
            self.marco_temporada.pack(fill="x", pady=(0, 11))
        else:
            self.marco_temporada.pack_forget()
        self.centrar()

    def _guardar(self):
        ids = [self._id(i) for i in range(4)]
        codigo = self.var_codigo.get().strip()
        temporada = self.var_temporada.get().strip() if ids[1] in self.con_temporada else ""
        if not all(ids):
            return self.error("Elija la asignatura, la sede, el año y el turno.")
        en_uso = database.grupo_con_codigo(codigo, self.id_grupo)
        if en_uso:
            return self.error(f"El código {codigo} ya lo usa otro grupo: {en_uso}")
        if database.verificar_duplicado_grupo(*ids, excluir_id=self.id_grupo, codigo=codigo, temporada=temporada):
            return self.error("Ya existe un grupo de esa asignatura, sede, año y turno. Si es otro grupo del mismo "
                              "curso, escriba su código" + (" o su temporada." if ids[1] in self.con_temporada else "."))
        dias = ",".join(d for d, v in self.vars_dias.items() if v.get())
        if self.id_grupo:
            ok = database.actualizar_grupo(self.id_grupo, *ids, self.usuario_id, codigo, temporada, dias)
        else:
            ok = database.insertar_grupo(*ids, self.usuario_id, codigo, temporada, dias)
        if not ok:
            return self.error("No se pudo guardar. Verifique que no haya duplicados.")
        self.destroy()
        if self.al_guardar:
            self.al_guardar(self.id_grupo or ok)
