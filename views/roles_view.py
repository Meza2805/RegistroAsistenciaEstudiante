import tkinter as tk
from tkinter import ttk, messagebox
import database
from views.permisos import verificar_permiso
from views import tema

MODULOS_LABELS = {
    "configuracion": ("⚙️", "Configuración"),
    "estudiantes":   ("🎓", "Estudiantes"),
    "grupos":        ("👥", "Grupos"),
    "asistencia":    ("📋", "Asistencia"),
    "usuarios":      ("👤", "Usuarios"),
    "roles":         ("🔐", "Roles"),
}

ROLES_PROTEGIDOS = {"Docente", "Admin", "Creador"}

# =============================================================================
# VISTA PRINCIPAL
# =============================================================================

class RolesView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="#f1f2f6")
        self.usuario_id = usuario_id
        self._setup_ui()

    def _setup_ui(self):
        # Header
        header = tk.Frame(self, bg="#1e272e", height=55)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="🔐  Gestión de Roles y Permisos",
                 bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 14, "bold")).pack(side="left", padx=25, pady=12)

        # Notebook
        style = ttk.Style()
        style.configure("Roles.TNotebook", background="#f1f2f6", borderwidth=0)
        style.configure("Roles.TNotebook.Tab", font=(tema.FUENTE, 10, "bold"),
                        padding=[18, 8], background="#dfe6e9", foreground="#636e72")
        style.map("Roles.TNotebook.Tab",
                  background=[("selected", "#ffffff")],
                  foreground=[("selected", "#2d3436")])

        self.notebook = ttk.Notebook(self, style="Roles.TNotebook")
        self.notebook.pack(expand=True, fill="both", padx=15, pady=15)

        self.tab_roles    = tk.Frame(self.notebook, bg="white")
        self.tab_permisos = tk.Frame(self.notebook, bg="white")

        self.notebook.add(self.tab_roles,    text="  🔐  Roles  ")
        self.notebook.add(self.tab_permisos, text="  🛡️  Permisos  ")

        self._build_tab_roles()
        self._build_tab_permisos()

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    # =========================================================================
    # TAB 1 — ROLES
    # =========================================================================

    def _build_tab_roles(self):
        f = self.tab_roles

        # Toolbar
        toolbar = tk.Frame(f, bg="white", pady=12)
        toolbar.pack(fill="x", padx=15)

        tk.Button(toolbar, text="＋  Nuevo Rol",
                  bg="#27ae60", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._abrir_form_rol).pack(side="left", padx=(0, 8))

        tk.Button(toolbar, text="✏  Editar",
                  bg="#2980b9", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._editar_rol).pack(side="left", padx=(0, 8))

        tk.Button(toolbar, text="🛡️  Ver Permisos",
                  bg="#8e44ad", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._ir_a_permisos).pack(side="left", padx=(0, 8))

        tk.Button(toolbar, text="⟳  Actualizar",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 10),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._cargar_roles).pack(side="right")

        # Info banner
        info = tk.Frame(f, bg="#eaf4fb", pady=8, padx=15)
        info.pack(fill="x", padx=15, pady=(0, 8))
        tk.Label(info, text="ℹ️  Los roles base (Docente, Admin, Creador) no pueden eliminarse. "
                            "Puede crear roles personalizados con permisos a medida.",
                 bg="#eaf4fb", fg="#2980b9", font=(tema.FUENTE, 9),
                 wraplength=800, justify="left").pack(anchor="w")

        # Tabla
        cols = ("ID", "Nombre del Rol", "Descripción", "Usuarios", "Estado",
                "Creado", "Creado por", "Modificado")
        self.tree_roles = ttk.Treeview(f, columns=cols, show="headings",
                                        selectmode="browse", height=18)
        anchos = [45, 160, 300, 70, 90, 130, 120, 130]
        for col, w in zip(cols, anchos):
            self.tree_roles.heading(col, text=col, anchor="w")
            self.tree_roles.column(col, width=w, anchor="w")

        self.tree_roles.tag_configure("activo",    background="#ffffff")
        self.tree_roles.tag_configure("inactivo",  background="#ffeaa7", foreground="#636e72")
        self.tree_roles.tag_configure("par",       background="#f8f9fa")
        self.tree_roles.tag_configure("protegido", foreground="#8e44ad")

        sc = ttk.Scrollbar(f, orient="vertical", command=self.tree_roles.yview)
        self.tree_roles.configure(yscrollcommand=sc.set)
        self.tree_roles.pack(side="left", fill="both", expand=True, padx=(15, 0), pady=(0, 10))
        sc.pack(side="left", fill="y", pady=(0, 10))

        self.tree_roles.bind("<Double-1>", lambda e: self._editar_rol())

        # Botón toggle estado
        btn_f = tk.Frame(f, bg="white")
        btn_f.pack(fill="x", padx=15, pady=(0, 10))
        tk.Button(btn_f, text="🔴  Desactivar / 🟢  Activar seleccionado",
                  bg="#ecf0f1", fg="#2d3436", font=(tema.FUENTE, 9),
                  relief="flat", cursor="hand2", padx=12, pady=5,
                  command=self._toggle_estado_rol).pack(side="left")

        self._cargar_roles()

    def _cargar_roles(self):
        self._roles_data = database.obtener_todos_roles()
        self.tree_roles.delete(*self.tree_roles.get_children())
        for i, row in enumerate(self._roles_data):
            id_r, nombre, desc, estado, f_crea, u_crea, f_mod, u_mod = row
            # contar usuarios con este rol
            total_u = self._contar_usuarios_rol(id_r)
            estado_txt = "✅ Activo" if estado else "⛔ Inactivo"
            es_prot = nombre in ROLES_PROTEGIDOS
            tags = []
            if not estado:
                tags.append("inactivo")
            elif i % 2:
                tags.append("par")
            else:
                tags.append("activo")
            if es_prot:
                tags.append("protegido")
            self.tree_roles.insert("", "end", iid=str(id_r),
                values=(id_r, ("🔒 " if es_prot else "") + nombre,
                        desc or "-", total_u, estado_txt,
                        f_crea or "-", u_crea or "-", f_mod or "-"),
                tags=tuple(tags))

    def _contar_usuarios_rol(self, id_rol):
        import sqlite3
        conn = database.obtener_conexion()
        cur  = conn.cursor()
        cur.execute('SELECT COUNT(*) FROM UsuarioRoles WHERE id_rol=?', (id_rol,))
        n = cur.fetchone()[0]
        conn.close()
        return n

    def _get_rol_seleccionado(self):
        sel = self.tree_roles.selection()
        if not sel:
            messagebox.showwarning("Atención", "Seleccione un rol de la lista.")
            return None
        return int(sel[0])

    def _get_nombre_rol(self, id_rol):
        for row in self._roles_data:
            if row[0] == id_rol:
                return row[1]
        return ""

    def _abrir_form_rol(self, id_rol=None):
        if not verificar_permiso(self.usuario_id, "roles", "editar"):
            return
        FormRol(self, self.usuario_id, id_rol, self._cargar_roles)

    def _editar_rol(self):
        id_r = self._get_rol_seleccionado()
        if id_r:
            self._abrir_form_rol(id_r)

    def _ir_a_permisos(self):
        id_r = self._get_rol_seleccionado()
        if not id_r:
            return
        self.notebook.select(1)
        self._cargar_permisos_para(id_r)

    def _toggle_estado_rol(self):
        if not verificar_permiso(self.usuario_id, "roles", "eliminar"):
            return
        id_r = self._get_rol_seleccionado()
        if not id_r:
            return
        nombre = self._get_nombre_rol(id_r)
        if nombre in ROLES_PROTEGIDOS:
            messagebox.showwarning("Rol protegido",
                                   f"El rol '{nombre}' es un rol base del sistema y no puede desactivarse.")
            return
        estado_actual = next(r[3] for r in self._roles_data if r[0] == id_r)
        accion = "desactivar" if estado_actual else "activar"
        if messagebox.askyesno("Confirmar", f"¿Desea {accion} el rol '{nombre}'?"):
            if estado_actual:
                database.desactivar_rol(id_r, self.usuario_id)
            else:
                database.activar_rol(id_r, self.usuario_id)
            self._cargar_roles()

    # =========================================================================
    # TAB 2 — PERMISOS
    # =========================================================================

    def _build_tab_permisos(self):
        f = self.tab_permisos

        # Selector de rol
        sel = tk.Frame(f, bg="#f8f9fa", pady=14, padx=20)
        sel.pack(fill="x")

        tk.Label(sel, text="Rol:", bg="#f8f9fa",
                 font=(tema.FUENTE, 11, "bold")).pack(side="left", padx=(0, 10))
        self.var_rol_perm = tk.StringVar()
        self.cmb_rol_perm = ttk.Combobox(sel, textvariable=self.var_rol_perm,
                                          state="readonly", width=35,
                                          font=(tema.FUENTE, 11))
        self.cmb_rol_perm.pack(side="left", padx=(0, 12))
        self.cmb_rol_perm.bind("<<ComboboxSelected>>",
                                lambda e: self._cargar_permisos_para(self._rol_id_actual()))

        tk.Button(sel, text="⟳",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=8,
                  command=self._refrescar_combo_roles).pack(side="left")

        # Advertencia rol protegido
        self.lbl_aviso_prot = tk.Label(f, text="",
                                        bg="#fef9e7", fg="#d35400",
                                        font=(tema.FUENTE, 9, "italic"), pady=6)
        self.lbl_aviso_prot.pack(fill="x", padx=15)

        # Separador
        tk.Frame(f, bg="#dfe6e9", height=1).pack(fill="x", padx=15, pady=(0, 5))

        # Encabezado de la grilla
        header_grid = tk.Frame(f, bg="white")
        header_grid.pack(fill="x", padx=30, pady=(10, 0))

        tk.Label(header_grid, text="Módulo", bg="white",
                 font=(tema.FUENTE, 10, "bold"), width=22, anchor="w").grid(row=0, column=0, padx=(0, 10))
        for i, (lbl, color) in enumerate([("👁  Ver", "#2980b9"),
                                           ("✏  Editar", "#27ae60"),
                                           ("🗑  Eliminar", "#e74c3c")]):
            tk.Label(header_grid, text=lbl, bg=color, fg="white",
                     font=(tema.FUENTE, 10, "bold"), width=14,
                     relief="flat", pady=6).grid(row=0, column=i+1, padx=4)

        # Grilla de checkboxes
        self._perm_vars   = {}   # {modulo: {ver, editar, eliminar}} → BooleanVar
        self._grid_frame  = tk.Frame(f, bg="white")
        self._grid_frame.pack(fill="x", padx=30, pady=10)

        for i, (mod, (icon, label)) in enumerate(MODULOS_LABELS.items()):
            bg = "#f8f9fa" if i % 2 else "white"
            row_f = tk.Frame(self._grid_frame, bg=bg, pady=6)
            row_f.pack(fill="x")

            tk.Label(row_f, text=f"{icon}  {label}", bg=bg,
                     font=(tema.FUENTE, 10), width=24, anchor="w").pack(side="left", padx=(10, 20))

            self._perm_vars[mod] = {}
            for accion, color in [("ver", "#d6eaf8"), ("editar", "#d5f5e3"), ("eliminar", "#fadbd8")]:
                var = tk.BooleanVar()
                cb  = tk.Checkbutton(row_f, variable=var, bg=bg,
                                     activebackground=bg,
                                     selectcolor=color,
                                     cursor="hand2", padx=30)
                cb.pack(side="left", padx=18)
                self._perm_vars[mod][accion] = var

        # Botón guardar permisos
        btn_frame = tk.Frame(f, bg="white", pady=15)
        btn_frame.pack(fill="x", padx=30)

        self.btn_guardar_perm = tk.Button(btn_frame, text="💾  Guardar Permisos",
                                           bg="#27ae60", fg="white",
                                           font=(tema.FUENTE, 11, "bold"),
                                           relief="flat", cursor="hand2",
                                           padx=20, pady=9,
                                           command=self._guardar_permisos)
        self.btn_guardar_perm.pack(side="left", padx=(0, 15))

        tk.Button(btn_frame, text="↩  Marcar todo Ver",
                  bg="#2980b9", fg="white", font=(tema.FUENTE, 9),
                  relief="flat", cursor="hand2", padx=12, pady=6,
                  command=lambda: self._marcar_columna("ver", True)).pack(side="left", padx=(0, 8))

        tk.Button(btn_frame, text="✅  Marcar todos",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 9),
                  relief="flat", cursor="hand2", padx=12, pady=6,
                  command=self._marcar_todos).pack(side="left", padx=(0, 8))

        tk.Button(btn_frame, text="❌  Desmarcar todos",
                  bg="#e74c3c", fg="white", font=(tema.FUENTE, 9),
                  relief="flat", cursor="hand2", padx=12, pady=6,
                  command=self._desmarcar_todos).pack(side="left")

        self._mapa_roles_perm = {}
        self._refrescar_combo_roles()

    def _refrescar_combo_roles(self):
        roles = database.obtener_todos_roles()
        self._mapa_roles_perm = {}
        opciones = []
        for row in roles:
            id_r, nombre = row[0], row[1]
            opciones.append(nombre)
            self._mapa_roles_perm[nombre] = id_r
        self.cmb_rol_perm["values"] = opciones
        if opciones:
            self.cmb_rol_perm.current(0)
            self._cargar_permisos_para(list(self._mapa_roles_perm.values())[0])

    def _rol_id_actual(self):
        return self._mapa_roles_perm.get(self.var_rol_perm.get())

    def _cargar_permisos_para(self, id_rol):
        if not id_rol:
            return
        # Sincronizar combobox si se llegó desde Tab 1
        nombre = next((r[1] for r in database.obtener_todos_roles() if r[0] == id_rol), "")
        self.var_rol_perm.set(nombre)

        es_protegido = nombre in ROLES_PROTEGIDOS
        if es_protegido:
            self.lbl_aviso_prot.config(
                text=f"⚠  '{nombre}' es un rol base del sistema. "
                     "Sus permisos pueden consultarse pero se recomienda no modificarlos.")
        else:
            self.lbl_aviso_prot.config(text="")

        permisos = database.obtener_permisos_rol(id_rol)
        for mod, vals in permisos.items():
            if mod in self._perm_vars:
                self._perm_vars[mod]["ver"].set(bool(vals["ver"]))
                self._perm_vars[mod]["editar"].set(bool(vals["editar"]))
                self._perm_vars[mod]["eliminar"].set(bool(vals["eliminar"]))

    def _guardar_permisos(self):
        if not verificar_permiso(self.usuario_id, "roles", "editar"):
            return
        id_r = self._rol_id_actual()
        if not id_r:
            messagebox.showwarning("Atención", "Seleccione un rol primero.")
            return
        nombre = self.var_rol_perm.get()
        if nombre in ROLES_PROTEGIDOS:
            if not messagebox.askyesno("Rol protegido",
                    f"'{nombre}' es un rol base del sistema.\n"
                    "¿Está seguro que desea modificar sus permisos?"):
                return

        permisos = {}
        for mod, vars_d in self._perm_vars.items():
            permisos[mod] = {
                "ver":      int(vars_d["ver"].get()),
                "editar":   int(vars_d["editar"].get()),
                "eliminar": int(vars_d["eliminar"].get()),
            }
        database.guardar_permisos_rol(id_r, permisos)
        messagebox.showinfo("Guardado", f"Permisos del rol '{nombre}' guardados correctamente.")

    def _marcar_columna(self, accion, valor):
        for mod in self._perm_vars:
            self._perm_vars[mod][accion].set(valor)

    def _marcar_todos(self):
        for mod in self._perm_vars:
            for accion in self._perm_vars[mod]:
                self._perm_vars[mod][accion].set(True)

    def _desmarcar_todos(self):
        for mod in self._perm_vars:
            for accion in self._perm_vars[mod]:
                self._perm_vars[mod][accion].set(False)

    def _on_tab_change(self, event):
        tab = self.notebook.index(self.notebook.select())
        if tab == 1:
            self._refrescar_combo_roles()


# =============================================================================
# FORMULARIO NUEVO / EDITAR ROL
# =============================================================================

class FormRol(tk.Toplevel):
    def __init__(self, parent, usuario_id, id_rol=None, callback=None):
        super().__init__(parent)
        self.usuario_id = usuario_id
        self.id_rol     = id_rol
        self.callback   = callback
        self.editando   = id_rol is not None

        self.title("Editar Rol" if self.editando else "Nuevo Rol")
        self.resizable(False, False)
        self.configure(bg="white")
        self.grab_set()
        self.focus_force()

        w, h = 460, 300
        sx, sy = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sx-w)//2}+{(sy-h)//2}")

        self._build_ui()
        if self.editando:
            self._precargar()

    def _build_ui(self):
        titulo = "✏  Editar Rol" if self.editando else "➕  Nuevo Rol"
        tk.Label(self, text=titulo, bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 12, "bold")).pack(fill="x", ipady=10)

        form = tk.Frame(self, bg="white", padx=35, pady=25)
        form.pack(fill="both", expand=True)

        def campo(label, var, placeholder=""):
            tk.Label(form, text=label, bg="white",
                     font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")
            ent = tk.Entry(form, textvariable=var, font=(tema.FUENTE, 11),
                           relief="flat", bg="#f1f2f6",
                           highlightthickness=1, highlightbackground="#dfe6e9")
            ent.pack(fill="x", pady=(3, 15), ipady=6)
            return ent

        self.var_nombre = tk.StringVar()
        self.var_desc   = tk.StringVar()

        self.ent_nombre = campo("Nombre del Rol *", self.var_nombre)
        campo("Descripción", self.var_desc)

        btn_f = tk.Frame(self, bg="white", pady=10)
        btn_f.pack(fill="x", padx=35)
        tk.Button(btn_f, text="💾  Guardar",
                  bg="#27ae60", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=20, pady=7,
                  command=self._guardar).pack(side="left", padx=(0, 10))
        tk.Button(btn_f, text="Cancelar",
                  bg="#ecf0f1", fg="#2d3436", font=(tema.FUENTE, 10),
                  relief="flat", cursor="hand2", padx=20, pady=7,
                  command=self.destroy).pack(side="left")

        self.ent_nombre.focus_force()

    def _precargar(self):
        datos = database.obtener_todos_roles()
        rol   = next((r for r in datos if r[0] == self.id_rol), None)
        if not rol:
            return
        nombre = rol[1]
        if nombre in ROLES_PROTEGIDOS:
            self.ent_nombre.config(state="disabled")
        self.var_nombre.set(nombre)
        self.var_desc.set(rol[2] or "")

    def _guardar(self):
        nombre = self.var_nombre.get().strip()
        desc   = self.var_desc.get().strip()

        if not nombre:
            messagebox.showwarning("Campo requerido", "El nombre del rol es obligatorio.", parent=self)
            return

        if database.verificar_duplicado_rol(nombre, excluir_id=self.id_rol):
            messagebox.showerror("Duplicado", f"Ya existe un rol con el nombre '{nombre}'.", parent=self)
            return

        if self.editando:
            ok = database.actualizar_rol(self.id_rol, nombre, desc, self.usuario_id)
        else:
            ok = database.insertar_rol(nombre, desc, self.usuario_id)

        if ok:
            messagebox.showinfo("Éxito", "Rol guardado correctamente.", parent=self)
            if self.callback:
                self.callback()
            self.destroy()
        else:
            messagebox.showerror("Error", "No se pudo guardar el rol.", parent=self)
