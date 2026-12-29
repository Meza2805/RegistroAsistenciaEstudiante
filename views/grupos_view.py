import tkinter as tk
from tkinter import messagebox, ttk

import database
from cuaderno import fechas
from views import tema, ui
from views.calificaciones import CalificacionesTab
from views.catalogos_view import CatalogoView
from views.copiar_grupo import CopiarGrupo
from views.cuaderno_view import CuadernoTab
from views.inscripciones import InscripcionesTab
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

    def mostrar(self, pestana):
        self.notebook.select(pestana)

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
