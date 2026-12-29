import tkinter as tk
from tkinter import filedialog, ttk, messagebox
import database
from cuaderno import lista
from views.permisos import verificar_permiso
from views import tema
from views.cuaderno_view import CalificacionesTab, CuadernoTab
from views.copiar_grupo import CopiarGrupo
from views.importar_estudiantes import ImportarEstudiantes


# =============================================================================
# VISTA PRINCIPAL DEL MÓDULO GRUPOS
# =============================================================================

class GruposView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="#f1f2f6")
        self.usuario_id = usuario_id
        self.setup_ui()

    def setup_ui(self):
        # --- HEADER ---
        header = tk.Frame(self, bg="#1e272e", height=55)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="👥  Gestión de Grupos",
                 bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 14, "bold")).pack(side="left", padx=25, pady=12)

        # --- NOTEBOOK (pestañas) ---
        style = ttk.Style()
        style.configure("Custom.TNotebook", background="#f1f2f6", borderwidth=0)
        style.configure("Custom.TNotebook.Tab", font=(tema.FUENTE, 10, "bold"),
                        padding=[18, 8], background="#dfe6e9", foreground="#636e72")
        style.map("Custom.TNotebook.Tab",
                  background=[("selected", "#ffffff")],
                  foreground=[("selected", "#2d3436")])

        self.notebook = ttk.Notebook(self, style="Custom.TNotebook")
        self.notebook.pack(expand=True, fill="both", padx=15, pady=15)

        # Tab 1 — Grupos
        self.tab_grupos = tk.Frame(self.notebook, bg="white")
        self.notebook.add(self.tab_grupos, text="  📋  Grupos  ")

        # Tab 2 — Inscripciones
        self.tab_inscripciones = tk.Frame(self.notebook, bg="white")
        self.notebook.add(self.tab_inscripciones, text="  🎓  Inscripciones  ")

        self._build_tab_grupos()
        self._build_tab_inscripciones()

        # Tab 3 — Calificaciones y Tab 4 — Cuaderno Docente (INATEC)
        self.tab_calificaciones = CalificacionesTab(self.notebook, self.usuario_id)
        self.notebook.add(self.tab_calificaciones, text="  📝  Calificaciones  ")
        self.tab_cuaderno = CuadernoTab(self.notebook, self.usuario_id)
        self.notebook.add(self.tab_cuaderno, text="  📘  Cuaderno Docente  ")

        # Al cambiar de pestaña, refrescar inscripciones con grupo seleccionado
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    # =========================================================================
    # TAB 1 — GRUPOS
    # =========================================================================

    def _build_tab_grupos(self):
        frame = self.tab_grupos

        # Barra de herramientas
        toolbar = tk.Frame(frame, bg="white", pady=10)
        toolbar.pack(fill="x", padx=15)

        tk.Button(toolbar, text="＋  Nuevo Grupo",
                  bg="#27ae60", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._abrir_form_grupo).pack(side="left", padx=(0, 8))

        tk.Button(toolbar, text="✏  Editar",
                  bg="#2980b9", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._editar_grupo).pack(side="left", padx=(0, 8))

        tk.Button(toolbar, text="🔁  Copiar grupo",
                  bg="#8e44ad", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._copiar_grupo).pack(side="left", padx=(0, 8))

        tk.Button(toolbar, text="⟳  Actualizar",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 10),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._cargar_grupos).pack(side="right")

        # Filtro rápido
        filtro_frame = tk.Frame(frame, bg="white")
        filtro_frame.pack(fill="x", padx=15, pady=(0, 8))
        tk.Label(filtro_frame, text="🔍 Buscar:", bg="white",
                 font=(tema.FUENTE, 9)).pack(side="left")
        self.var_filtro_g = tk.StringVar()
        self.var_filtro_g.trace_add("write", lambda *a: self._filtrar_grupos())
        ent = tk.Entry(filtro_frame, textvariable=self.var_filtro_g,
                       font=(tema.FUENTE, 10), relief="flat", bg="#f1f2f6",
                       highlightthickness=1, highlightbackground="#dfe6e9", width=35)
        ent.pack(side="left", padx=8, ipady=4)

        # Tabla
        cols = ("ID", "Código de grupo", "Temporada", "Asignatura", "Cód. asig.", "Centro", "Año", "Turno", "Alumnos", "Estado")
        self.tree_grupos = ttk.Treeview(frame, columns=cols, show="headings",
                                        selectmode="browse", height=18)
        anchos = [40, 145, 85, 180, 75, 160, 55, 95, 70, 85]
        for col, w in zip(cols, anchos):
            self.tree_grupos.heading(col, text=col, anchor="w")
            self.tree_grupos.column(col, width=w, anchor="w")

        # Colores de fila
        self.tree_grupos.tag_configure("activo",   background="#ffffff")
        self.tree_grupos.tag_configure("inactivo", background="#ffeaa7", foreground="#636e72")
        self.tree_grupos.tag_configure("par",      background="#f8f9fa")

        scroll_g = ttk.Scrollbar(frame, orient="vertical",
                                  command=self.tree_grupos.yview)
        self.tree_grupos.configure(yscrollcommand=scroll_g.set)

        self.tree_grupos.pack(side="left", fill="both", expand=True, padx=(15, 0), pady=(0, 15))
        scroll_g.pack(side="left", fill="y", pady=(0, 15))

        # Doble click → editar
        self.tree_grupos.bind("<Double-1>", lambda e: self._editar_grupo())

        # Botón toggle estado (clic derecho / botón inferior)
        btn_frame = tk.Frame(frame, bg="white")
        btn_frame.pack(side="bottom", fill="x", padx=15, pady=(0, 10), before=self.tree_grupos)
        tk.Button(btn_frame, text="🔴  Desactivar / 🟢  Activar seleccionado",
                  bg="#ecf0f1", fg="#2d3436", font=(tema.FUENTE, 9),
                  relief="flat", cursor="hand2", padx=12, pady=5,
                  command=self._toggle_estado_grupo).pack(side="left")

        self._cargar_grupos()

    def _cargar_grupos(self):
        self._grupos_data = database.obtener_todos_grupos()
        self._filtrar_grupos()

    def _filtrar_grupos(self):
        filtro = self.var_filtro_g.get().lower()
        self.tree_grupos.delete(*self.tree_grupos.get_children())
        for i, row in enumerate(self._grupos_data):
            # row: id, asig_nom, asig_cod, centro_nom, uni, anio, turno_nom, h_ini, h_fin,
            #      estado, f_crea, u_crea, f_mod, u_mod, id_asig, id_centro, id_anio, id_turno, codigo, temporada
            id_g, asig, cod, centro, uni, anio, turno, h_i, h_f, estado = row[:10]
            codigo, temporada = row[18], row[19]
            texto_busq = f"{codigo} {database.nombre_temporada(temporada)} {asig} {cod} {centro} {anio} {turno}".lower()
            if filtro and filtro not in texto_busq:
                continue
            total = database.contar_estudiantes_grupo(id_g)
            tag = "inactivo" if not estado else ("par" if i % 2 else "activo")
            estado_txt = "✅ Activo" if estado else "⛔ Inactivo"
            self.tree_grupos.insert("", "end", iid=str(id_g),
                values=(id_g, codigo or "-", temporada or "-", asig, cod, centro, anio, turno, total, estado_txt),
                tags=(tag,))

    def _get_grupo_seleccionado(self):
        sel = self.tree_grupos.selection()
        if not sel:
            messagebox.showwarning("Atención", "Seleccione un grupo de la lista.")
            return None
        return int(sel[0])

    def _abrir_form_grupo(self, id_grupo=None):
        if not verificar_permiso(self.usuario_id, "grupos", "editar"):
            return
        FormGrupo(self, self.usuario_id, id_grupo, self._cargar_grupos)

    def _editar_grupo(self):
        id_g = self._get_grupo_seleccionado()
        if id_g:
            self._abrir_form_grupo(id_g)

    def _copiar_grupo(self):
        """Crea un grupo a partir del seleccionado, con su plan y evaluaciones en fechas nuevas."""
        if not verificar_permiso(self.usuario_id, "grupos", "editar"):
            return
        id_g = self._get_grupo_seleccionado()
        if id_g:
            CopiarGrupo(self, self.usuario_id, id_g, self._grupo_copiado)

    def _grupo_copiado(self, id_nuevo):
        self._cargar_grupos()
        self.tree_grupos.selection_set(str(id_nuevo))
        self.tree_grupos.see(str(id_nuevo))
        self.notebook.select(1)
        self._refrescar_combo_grupos()
        self.var_grupo_sel.set(next(k for k, v in self._mapa_grupos.items() if v == id_nuevo))
        self._cargar_inscripciones()

    def _toggle_estado_grupo(self):
        if not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        id_g = self._get_grupo_seleccionado()
        if not id_g:
            return
        # Buscar estado actual
        for row in self._grupos_data:
            if row[0] == id_g:
                estado_actual = row[9]
                break
        else:
            return
        accion = "desactivar" if estado_actual else "activar"
        if messagebox.askyesno("Confirmar", f"¿Desea {accion} este grupo?"):
            if estado_actual:
                database.desactivar_grupo(id_g, self.usuario_id)
            else:
                database.activar_grupo(id_g, self.usuario_id)
            self._cargar_grupos()

    # =========================================================================
    # TAB 2 — INSCRIPCIONES
    # =========================================================================

    def _build_tab_inscripciones(self):
        frame = self.tab_inscripciones

        # Panel superior: selector de grupo
        sel_frame = tk.Frame(frame, bg="#f8f9fa", pady=12, padx=15)
        sel_frame.pack(fill="x")

        tk.Label(sel_frame, text="Grupo:", bg="#f8f9fa",
                 font=(tema.FUENTE, 10, "bold")).pack(side="left")

        self.var_grupo_sel = tk.StringVar()
        self.cmb_grupo = ttk.Combobox(sel_frame, textvariable=self.var_grupo_sel,
                                       state="readonly", width=70,
                                       font=(tema.FUENTE, 10))
        self.cmb_grupo.pack(side="left", padx=10)
        self.cmb_grupo.bind("<<ComboboxSelected>>", lambda e: self._cargar_inscripciones())

        tk.Button(sel_frame, text="⟳",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=8,
                  command=self._refrescar_combo_grupos).pack(side="left")

        tk.Button(sel_frame, text="📥  Importar de Excel",
                  bg="#8e44ad", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=14, pady=4,
                  command=self._importar_excel).pack(side="right")

        # Separador visual
        sep = tk.Frame(frame, bg="#dfe6e9", height=1)
        sep.pack(fill="x")

        # Panel izquierdo — estudiantes inscritos
        paned = tk.PanedWindow(frame, orient="horizontal",
                                bg="#f1f2f6", sashwidth=6, sashrelief="flat")
        paned.pack(expand=True, fill="both", padx=10, pady=10)

        # --- PANEL IZQUIERDO: Inscritos ---
        left = tk.Frame(paned, bg="white")
        paned.add(left, width=480)

        tk.Label(left, text="🎓 Estudiantes Inscritos",
                 bg="#27ae60", fg="white",
                 font=(tema.FUENTE, 10, "bold")).pack(fill="x", padx=0, pady=0, ipady=7)

        self.lbl_total = tk.Label(left, text="Total: 0",
                                   bg="white", fg="#636e72",
                                   font=(tema.FUENTE, 9))
        self.lbl_total.pack(anchor="e", padx=10, pady=(4, 0))

        cols_i = ("ID", "DNI", "Nombres", "Apellidos", "Teléfono", "Estado")
        self.tree_inscritos = ttk.Treeview(left, columns=cols_i,
                                            show="headings", height=16,
                                            selectmode="browse")
        anchos_i = [40, 90, 160, 160, 100, 80]
        for col, w in zip(cols_i, anchos_i):
            self.tree_inscritos.heading(col, text=col, anchor="w")
            self.tree_inscritos.column(col, width=w, anchor="w")

        self.tree_inscritos.tag_configure("activo",   background="#ffffff")
        self.tree_inscritos.tag_configure("inactivo", background="#ffeaa7")
        self.tree_inscritos.tag_configure("par",      background="#f8f9fa")

        sc_i = ttk.Scrollbar(left, orient="vertical",
                              command=self.tree_inscritos.yview)
        self.tree_inscritos.configure(yscrollcommand=sc_i.set)
        self.tree_inscritos.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sc_i.pack(side="left", fill="y", pady=8)

        tk.Button(left, text="➖  Quitar del Grupo",
                  bg="#e74c3c", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", cursor="hand2", padx=12, pady=6,
                  command=self._quitar_estudiante).pack(side="bottom", pady=(0, 10), before=self.tree_inscritos)

        # --- PANEL DERECHO: Disponibles ---
        right = tk.Frame(paned, bg="white")
        paned.add(right)

        tk.Label(right, text="📋 Estudiantes Disponibles",
                 bg="#2980b9", fg="white",
                 font=(tema.FUENTE, 10, "bold")).pack(fill="x", padx=0, pady=0, ipady=7)

        # Filtro rápido en disponibles
        f2 = tk.Frame(right, bg="white")
        f2.pack(fill="x", padx=8, pady=(6, 2))
        tk.Label(f2, text="🔍", bg="white").pack(side="left")
        self.var_filtro_disp = tk.StringVar()
        self.var_filtro_disp.trace_add("write", lambda *a: self._filtrar_disponibles())
        tk.Entry(f2, textvariable=self.var_filtro_disp,
                 font=(tema.FUENTE, 9), relief="flat", bg="#f1f2f6",
                 highlightthickness=1, highlightbackground="#dfe6e9").pack(
                 side="left", padx=6, fill="x", expand=True, ipady=3)

        cols_d = ("ID", "DNI", "Nombres", "Apellidos")
        self.tree_disponibles = ttk.Treeview(right, columns=cols_d,
                                              show="headings", height=16,
                                              selectmode="browse")
        anchos_d = [40, 90, 160, 160]
        for col, w in zip(cols_d, anchos_d):
            self.tree_disponibles.heading(col, text=col, anchor="w")
            self.tree_disponibles.column(col, width=w, anchor="w")

        self.tree_disponibles.tag_configure("par", background="#f8f9fa")

        sc_d = ttk.Scrollbar(right, orient="vertical",
                              command=self.tree_disponibles.yview)
        self.tree_disponibles.configure(yscrollcommand=sc_d.set)
        self.tree_disponibles.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sc_d.pack(side="left", fill="y", pady=8)

        tk.Button(right, text="➕  Inscribir al Grupo",
                  bg="#27ae60", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", cursor="hand2", padx=12, pady=6,
                  command=self._inscribir_estudiante).pack(side="bottom", pady=(0, 10), before=self.tree_disponibles)

        self._refrescar_combo_grupos()

    def _refrescar_combo_grupos(self):
        grupos = database.obtener_todos_grupos()
        self._mapa_grupos = {}
        opciones = []
        for row in grupos:
            label = database.etiqueta_grupo(row)
            opciones.append(label)
            self._mapa_grupos[label] = row[0]
        self.cmb_grupo["values"] = opciones
        if opciones:
            if self.var_grupo_sel.get() not in self._mapa_grupos:  # Conserva el grupo elegido
                self.cmb_grupo.current(0)
            self._cargar_inscripciones()

    def _grupo_id_actual(self):
        sel = self.var_grupo_sel.get()
        return self._mapa_grupos.get(sel)

    def _cargar_inscripciones(self):
        id_g = self._grupo_id_actual()
        if not id_g:
            return
        # Inscritos
        self._inscritos_data = database.obtener_estudiantes_de_grupo(id_g)
        self.tree_inscritos.delete(*self.tree_inscritos.get_children())
        activos = 0
        for i, row in enumerate(self._inscritos_data):
            id_ins, id_est, dni, nom, ape, tel, f_ins, estado = row
            tag = "inactivo" if not estado else ("par" if i % 2 else "activo")
            est_txt = "✅ Activo" if estado else "⛔ Dado de baja"
            self.tree_inscritos.insert("", "end", iid=str(id_ins),
                values=(id_est, dni, nom, ape, tel or "-", est_txt), tags=(tag,))
            if estado:
                activos += 1
        self.lbl_total.config(text=f"Total activos: {activos}")

        # Disponibles
        self._disponibles_data = database.obtener_estudiantes_no_inscritos(id_g)
        self.var_filtro_disp.set("")
        self._filtrar_disponibles()

    def _filtrar_disponibles(self):
        filtro = self.var_filtro_disp.get().lower()
        self.tree_disponibles.delete(*self.tree_disponibles.get_children())
        for i, row in enumerate(self._disponibles_data):
            id_est, dni, nom, ape = row
            if filtro and filtro not in f"{dni} {nom} {ape}".lower():
                continue
            tag = "par" if i % 2 else ""
            self.tree_disponibles.insert("", "end", iid=str(id_est),
                values=(id_est, dni, nom, ape), tags=(tag,))

    def _inscribir_estudiante(self):
        if not verificar_permiso(self.usuario_id, "grupos", "editar"):
            return
        id_g = self._grupo_id_actual()
        if not id_g:
            messagebox.showwarning("Atención", "Seleccione un grupo primero.")
            return
        sel = self.tree_disponibles.selection()
        if not sel:
            messagebox.showwarning("Atención", "Seleccione un estudiante de la lista de disponibles.")
            return
        id_est = int(sel[0])
        ok = database.inscribir_estudiante(id_g, id_est)
        if ok:
            self._cargar_inscripciones()
        else:
            messagebox.showerror("Error", "No se pudo inscribir al estudiante. Puede que ya esté inscrito.")

    def _importar_excel(self):
        """Inscribe en el grupo elegido la lista de estudiantes de un archivo .xlsx."""
        if not verificar_permiso(self.usuario_id, "grupos", "editar") or \
                not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        id_g = self._grupo_id_actual()
        if not id_g:
            messagebox.showwarning("Atención", "Seleccione un grupo primero.")
            return
        ruta = filedialog.askopenfilename(title="Lista de estudiantes", filetypes=[("Libro de Excel", "*.xlsx")])
        if not ruta:
            return
        try:
            datos = lista.leer(ruta)
        except lista.ListaInvalida as e:
            messagebox.showerror("No se pudo importar", str(e))
            return
        ImportarEstudiantes(self, self.usuario_id, id_g, ruta, datos, self._cargar_inscripciones)

    def _quitar_estudiante(self):
        if not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        sel = self.tree_inscritos.selection()
        if not sel:
            messagebox.showwarning("Atención", "Seleccione un estudiante inscrito para quitar.")
            return
        id_ins = int(sel[0])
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
        self._cargar_inscripciones()

    def _on_tab_change(self, event):
        tab = self.notebook.index(self.notebook.select())
        if tab == 1:
            self._refrescar_combo_grupos()
        elif tab == 2:
            self.tab_calificaciones.refrescar()
        elif tab == 3:
            self.tab_cuaderno.refrescar()

    def abrir_cuaderno(self, id_grupo):
        """Muestra la pestaña del Cuaderno Docente con el grupo indicado."""
        self.notebook.select(3)
        self.tab_cuaderno.refrescar(seleccionar=id_grupo)


# =============================================================================
# FORMULARIO NUEVO / EDITAR GRUPO
# =============================================================================

class FormGrupo(tk.Toplevel):
    def __init__(self, parent, usuario_id, id_grupo=None, callback=None):
        super().__init__(parent)
        self.usuario_id = usuario_id
        self.id_grupo   = id_grupo
        self.callback   = callback
        self.editando   = id_grupo is not None

        self.title("Editar Grupo" if self.editando else "Nuevo Grupo")
        self.resizable(False, False)
        self.configure(bg="white")
        self.grab_set()
        self.focus_force()

        self._cargar_catalogos()
        self._build_ui()

        self._mostrar_temporada()
        if self.editando:
            self._precargar_datos()

    def _centrar(self):
        """El alto se ajusta al contenido y a la escala de la pantalla."""
        self.update_idletasks()
        w, h = max(480, self.winfo_reqwidth()), self.winfo_reqheight()
        sx = self.winfo_screenwidth()
        sy = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sx-w)//2}+{max(0, (sy-h)//2 - 20)}")

    def _mostrar_temporada(self, *_):
        """La temporada solo aplica a sedes con Cuaderno Docente (CI Nicaragua)."""
        id_centro = self._get_id(self.centros, self._centro_display, self.var_centro)
        if id_centro in self.con_temporada:
            self.marco_temporada.pack(fill="x", pady=(10, 0))
        else:
            self.marco_temporada.pack_forget()
        self._centrar()

    def _cargar_catalogos(self):
        self.asignaturas  = [(r[0], r[1], r[2]) for r in database.obtener_todas_asignaturas() if r[3]]
        self.centros      = [(r[0], r[1], r[2]) for r in database.obtener_todos_centros()     if r[3]]
        self.anios        = [(r[0], r[1])        for r in database.obtener_todos_anios()       if r[3]]
        self.turnos       = [(r[0], r[1])        for r in database.obtener_todos_turnos()      if r[4]]

        self.con_temporada = {r[0] for r in database.obtener_todos_centros() if r[8]}

    def _build_ui(self):
        titulo = "✏  Editar Grupo" if self.editando else "➕  Nuevo Grupo"
        tk.Label(self, text=titulo, bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 12, "bold")).pack(fill="x", ipady=10)

        form = tk.Frame(self, bg="white", padx=35, pady=20)
        form.pack(fill="both", expand=True)

        def lbl(text):
            tk.Label(form, text=text, bg="white",
                     font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")

        def cmb(var, valores, display):
            c = ttk.Combobox(form, textvariable=var, state="readonly",
                             values=display, font=(tema.FUENTE, 10))
            c.pack(fill="x", pady=(3, 12), ipady=4)
            return c

        # Asignatura
        lbl("Asignatura *")
        self.var_asig = tk.StringVar()
        self._asig_display = [f"{a[1]}  ({a[2]})" for a in self.asignaturas]
        cmb(self.var_asig, self.asignaturas, self._asig_display)

        # Centro
        lbl("Centro / Sede *")
        self.var_centro = tk.StringVar()
        self._centro_display = [f"{c[1]} — {c[2]}" if c[2] else c[1] for c in self.centros]
        cmb(self.var_centro, self.centros, self._centro_display)

        # Año Lectivo
        lbl("Año Lectivo *")
        self.var_anio = tk.StringVar()
        self._anio_display = [a[1] for a in self.anios]
        cmb(self.var_anio, self.anios, self._anio_display)

        # Turno
        lbl("Turno *")
        self.var_turno = tk.StringVar()
        self._turno_display = [t[1] for t in self.turnos]
        cmb(self.var_turno, self.turnos, self._turno_display)

        # Código oficial del grupo
        lbl("Código de grupo  (ej. CCA-0193-10-2026)")
        self.var_codigo = tk.StringVar()
        tk.Entry(form, textvariable=self.var_codigo, font=(tema.FUENTE, 10), bg="#f1f2f6",
                 relief="flat").pack(fill="x", pady=(3, 4), ipady=5)
        tk.Label(form, text="No se repite entre grupos. Si aún no lo tiene, déjelo vacío.",
                 bg="white", fg="#636e72", font=(tema.FUENTE, 9), anchor="w").pack(fill="x")

        # Temporada: solo visible en sedes con Cuaderno Docente
        self.marco_temporada = tk.Frame(form, bg="white")
        tk.Label(self.marco_temporada, text="Temporada  (ej. XIV)", bg="white",
                 font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")
        self.var_temporada = tk.StringVar()
        tk.Entry(self.marco_temporada, textvariable=self.var_temporada, font=(tema.FUENTE, 10), bg="#f1f2f6",
                 relief="flat").pack(fill="x", pady=(3, 4), ipady=5)
        self.var_centro.trace_add("write", self._mostrar_temporada)

        # Botones
        btn_frame = tk.Frame(self, bg="white", pady=10)
        btn_frame.pack(fill="x", padx=35)
        tk.Button(btn_frame, text="💾  Guardar",
                  bg="#27ae60", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=20, pady=7,
                  command=self._guardar).pack(side="left", padx=(0, 10))
        tk.Button(btn_frame, text="Cancelar",
                  bg="#ecf0f1", fg="#2d3436", font=(tema.FUENTE, 10),
                  relief="flat", cursor="hand2", padx=20, pady=7,
                  command=self.destroy).pack(side="left")

    def _precargar_datos(self):
        datos = database.obtener_todos_grupos()
        grupo = next((r for r in datos if r[0] == self.id_grupo), None)
        if not grupo:
            return
        # grupo: id, asig_nom, cod, centro, uni, anio, turno, h_i, h_f, estado, ..., id_asig, id_centro, id_anio, id_turno
        id_asig, id_centro, id_anio, id_turno = grupo[14], grupo[15], grupo[16], grupo[17]
        self.var_codigo.set(grupo[18])
        self.var_temporada.set(grupo[19])

        for i, a in enumerate(self.asignaturas):
            if a[0] == id_asig:
                self.var_asig.set(self._asig_display[i]); break
        for i, c in enumerate(self.centros):
            if c[0] == id_centro:
                self.var_centro.set(self._centro_display[i]); break
        for i, an in enumerate(self.anios):
            if an[0] == id_anio:
                self.var_anio.set(self._anio_display[i]); break
        for i, t in enumerate(self.turnos):
            if t[0] == id_turno:
                self.var_turno.set(self._turno_display[i]); break

    def _get_id(self, lista, display, var):
        val = var.get()
        try:
            idx = display.index(val)
            return lista[idx][0]
        except (ValueError, IndexError):
            return None

    def _guardar(self):
        id_asig   = self._get_id(self.asignaturas, self._asig_display,   self.var_asig)
        id_centro = self._get_id(self.centros,     self._centro_display, self.var_centro)
        id_anio   = self._get_id(self.anios,       self._anio_display,   self.var_anio)
        id_turno  = self._get_id(self.turnos,      self._turno_display,  self.var_turno)
        codigo    = self.var_codigo.get().strip()
        temporada = self.var_temporada.get().strip() if id_centro in self.con_temporada else ""

        if not all([id_asig, id_centro, id_anio, id_turno]):
            messagebox.showwarning("Campos incompletos",
                                   "Debe seleccionar Asignatura, Centro, Año y Turno.",
                                   parent=self)
            return

        en_uso = database.grupo_con_codigo(codigo, self.id_grupo)
        if en_uso:
            messagebox.showerror("Código repetido", f"El código {codigo} ya lo usa otro grupo:\n{en_uso}", parent=self)
            return

        # Verificar duplicado
        if database.verificar_duplicado_grupo(id_asig, id_centro, id_anio, id_turno,
                                              excluir_id=self.id_grupo, codigo=codigo, temporada=temporada):
            messagebox.showerror("Duplicado",
                                 "Ya existe un grupo con esa Asignatura, Centro, Año y Turno.\n\n"
                                 "Si es otro grupo del mismo curso, escriba su código"
                                 + (" o su temporada." if id_centro in self.con_temporada else "."),
                                 parent=self)
            return

        if self.editando:
            ok = database.actualizar_grupo(self.id_grupo, id_asig, id_centro,
                                           id_anio, id_turno, self.usuario_id, codigo, temporada)
        else:
            ok = database.insertar_grupo(id_asig, id_centro, id_anio,
                                         id_turno, self.usuario_id, codigo, temporada)

        if ok:
            messagebox.showinfo("Éxito", "Grupo guardado correctamente.", parent=self)
            if self.callback:
                self.callback()
            id_grupo = self.id_grupo if self.editando else ok
            self.destroy()
            # Sedes como CI Nicaragua exigen el Cuaderno Docente: se ofrece completarlo
            if not self.editando and database.grupo_genera_cuaderno(id_grupo) and \
                    hasattr(self.master, "abrir_cuaderno") and messagebox.askyesno(
                        "Cuaderno Docente",
                        "Este grupo pertenece a una sede que requiere el Cuaderno Docente (INATEC).\n\n"
                        "¿Desea completar ahora los datos necesarios para generarlo?"):
                self.master.abrir_cuaderno(id_grupo)
        else:
            messagebox.showerror("Error",
                                 "No se pudo guardar. Verifique que no haya duplicados.",
                                 parent=self)
