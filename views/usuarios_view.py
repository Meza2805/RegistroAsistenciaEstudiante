import tkinter as tk
from tkinter import ttk, messagebox
import re
import database
from views.permisos import tiene_permiso, verificar_permiso
from views import tema


# =============================================================================
# VISTA PRINCIPAL
# =============================================================================

class UsuariosView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="#f1f2f6")
        self.usuario_id  = usuario_id
        self.rol_actual  = database.obtener_rol_usuario(usuario_id)
        self.puede_ver   = tiene_permiso(usuario_id, "usuarios", "ver")
        self.es_gestor   = tiene_permiso(usuario_id, "usuarios", "editar")
        self._setup_ui()

    def _setup_ui(self):
        # Header
        header = tk.Frame(self, bg="#1e272e", height=55)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="👤  Gestión de Usuarios",
                 bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 14, "bold")).pack(side="left", padx=25, pady=12)
        tk.Label(header, text=f"Rol: {self.rol_actual}",
                 bg="#1e272e", fg="#95a5a6",
                 font=(tema.FUENTE, 9)).pack(side="right", padx=25)

        # Notebook
        style = ttk.Style()
        style.configure("Usr.TNotebook", background="#f1f2f6", borderwidth=0)
        style.configure("Usr.TNotebook.Tab", font=(tema.FUENTE, 10, "bold"),
                        padding=[18, 8], background="#dfe6e9", foreground="#636e72")
        style.map("Usr.TNotebook.Tab",
                  background=[("selected", "#ffffff")],
                  foreground=[("selected", "#2d3436")])

        self.notebook = ttk.Notebook(self, style="Usr.TNotebook")
        self.notebook.pack(expand=True, fill="both", padx=15, pady=15)

        self.tab_usuarios = tk.Frame(self.notebook, bg="white")
        self.tab_mi_cuenta = tk.Frame(self.notebook, bg="white")

        # La lista de usuarios requiere permiso; "Mi Cuenta" está disponible para todos
        if self.puede_ver:
            self.notebook.add(self.tab_usuarios,  text="  👥  Usuarios  ")
            self._build_tab_usuarios()
        self.notebook.add(self.tab_mi_cuenta, text="  🔑  Mi Cuenta  ")
        self._build_tab_mi_cuenta()

    # =========================================================================
    # TAB 1 — LISTA DE USUARIOS
    # =========================================================================

    def _build_tab_usuarios(self):
        f = self.tab_usuarios

        # Toolbar
        toolbar = tk.Frame(f, bg="white", pady=12)
        toolbar.pack(fill="x", padx=15)

        if self.es_gestor:
            tk.Button(toolbar, text="＋  Nuevo Usuario",
                      bg="#27ae60", fg="white", font=(tema.FUENTE, 10, "bold"),
                      relief="flat", cursor="hand2", padx=14, pady=6,
                      command=self._nuevo_usuario).pack(side="left", padx=(0, 8))

            tk.Button(toolbar, text="✏  Editar",
                      bg="#2980b9", fg="white", font=(tema.FUENTE, 10, "bold"),
                      relief="flat", cursor="hand2", padx=14, pady=6,
                      command=self._editar_usuario).pack(side="left", padx=(0, 8))

            tk.Button(toolbar, text="🔄  Resetear Contraseña",
                      bg="#e67e22", fg="white", font=(tema.FUENTE, 10, "bold"),
                      relief="flat", cursor="hand2", padx=14, pady=6,
                      command=self._resetear_password).pack(side="left", padx=(0, 8))

            tk.Button(toolbar, text="🔒  Bloquear / Desbloquear",
                      bg="#e74c3c", fg="white", font=(tema.FUENTE, 10, "bold"),
                      relief="flat", cursor="hand2", padx=14, pady=6,
                      command=self._toggle_bloqueo).pack(side="left", padx=(0, 8))
        else:
            tk.Label(toolbar,
                     text="ℹ️  Solo visualización — contacte al Admin para cambios.",
                     bg="white", fg="#7f8c8d", font=(tema.FUENTE, 9, "italic")).pack(side="left")

        tk.Button(toolbar, text="⟳  Actualizar",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 10),
                  relief="flat", cursor="hand2", padx=14, pady=6,
                  command=self._cargar_usuarios).pack(side="right")

        # Filtro
        filtro_f = tk.Frame(f, bg="white")
        filtro_f.pack(fill="x", padx=15, pady=(0, 8))
        tk.Label(filtro_f, text="🔍 Buscar:", bg="white",
                 font=(tema.FUENTE, 9)).pack(side="left")
        self.var_filtro = tk.StringVar()
        self.var_filtro.trace_add("write", lambda *a: self._filtrar())
        tk.Entry(filtro_f, textvariable=self.var_filtro,
                 font=(tema.FUENTE, 10), relief="flat", bg="#f1f2f6",
                 highlightthickness=1, highlightbackground="#dfe6e9",
                 width=35).pack(side="left", padx=8, ipady=4)

        # Tabla
        cols = ("ID", "Usuario", "Nombre Completo", "Email", "Rol", "Estado", "Creado")
        self.tree = ttk.Treeview(f, columns=cols, show="headings",
                                  selectmode="browse", height=18)
        anchos = [45, 130, 200, 220, 120, 100, 130]
        for col, w in zip(cols, anchos):
            self.tree.heading(col, text=col, anchor="w")
            self.tree.column(col, width=w, anchor="w")

        self.tree.tag_configure("activo",    background="#ffffff")
        self.tree.tag_configure("bloqueado", background="#fadbd8", foreground="#922b21")
        self.tree.tag_configure("par",       background="#f8f9fa")
        self.tree.tag_configure("yo",        foreground="#1a5276", font=(tema.FUENTE, 9, "bold"))

        sc = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sc.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(15, 0), pady=(0, 10))
        sc.pack(side="left", fill="y", pady=(0, 10))

        self.tree.bind("<Double-1>", lambda e: self._editar_usuario() if self.es_gestor else None)

        self._cargar_usuarios()

    def _cargar_usuarios(self):
        self._usuarios_data = database.obtener_todos_usuarios()
        self._filtrar()

    def _filtrar(self):
        filtro = self.var_filtro.get().lower()
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(self._usuarios_data):
            id_u, uname, email, pnom, pape, estado, f_crea, f_mod, roles = row
            nombre_completo = f"{pnom or ''} {pape or ''}".strip()
            texto = f"{uname} {nombre_completo} {email or ''} {roles or ''}".lower()
            if filtro and filtro not in texto:
                continue
            estado_txt = "✅ Activo" if estado else "🔒 Bloqueado"
            es_yo = (id_u == self.usuario_id)
            tag = "bloqueado" if not estado else ("yo" if es_yo else ("par" if i % 2 else "activo"))
            nombre_display = f"{nombre_completo} {'(tú)' if es_yo else ''}"
            self.tree.insert("", "end", iid=str(id_u),
                values=(id_u, uname, nombre_display, email or "-",
                        roles or "Sin rol", estado_txt, f_crea or "-"),
                tags=(tag,))

    def _get_seleccionado(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Atención", "Seleccione un usuario de la lista.")
            return None
        return int(sel[0])

    def _nuevo_usuario(self):
        if not verificar_permiso(self.usuario_id, "usuarios", "editar"):
            return
        FormUsuario(self, self.usuario_id, id_usuario=None, callback=self._cargar_usuarios)

    def _editar_usuario(self):
        if not verificar_permiso(self.usuario_id, "usuarios", "editar"):
            return
        id_u = self._get_seleccionado()
        if id_u:
            FormUsuario(self, self.usuario_id, id_usuario=id_u, callback=self._cargar_usuarios)

    def _puede_gestionar(self, id_u):
        """Solo un 'Creador' puede resetear o bloquear a otro 'Creador'."""
        if self.rol_actual != "Creador" and database.obtener_rol_usuario(id_u) == "Creador":
            messagebox.showerror("Acceso denegado",
                                 "Solo un usuario 'Creador' puede gestionar a otro 'Creador'.")
            return False
        return True

    def _resetear_password(self):
        if not verificar_permiso(self.usuario_id, "usuarios", "editar"):
            return
        id_u = self._get_seleccionado()
        if not id_u:
            return
        if not self._puede_gestionar(id_u):
            return
        if id_u == self.usuario_id:
            messagebox.showwarning("Atención",
                "No puede resetear su propia contraseña desde aquí.\n"
                "Use la pestaña 'Mi Cuenta'.")
            return
        uname = next((r[1] for r in self._usuarios_data if r[0] == id_u), "")
        if not messagebox.askyesno("Confirmar Reset",
                f"¿Resetear la contraseña de '{uname}'?\n\n"
                "Se generará una contraseña temporal aleatoria.\n"
                "El usuario deberá cambiarla en su próximo inicio de sesión.",
                icon="warning"):
            return
        password_temp = database.resetear_password(id_u, self.usuario_id)
        # Mostrar ventana de confirmación con contraseña temporal visible
        VentanaPasswordTemporal(self, uname, password_temp)
        self._cargar_usuarios()

    def _toggle_bloqueo(self):
        if not verificar_permiso(self.usuario_id, "usuarios", "eliminar"):
            return
        id_u = self._get_seleccionado()
        if not id_u:
            return
        if not self._puede_gestionar(id_u):
            return
        if id_u == self.usuario_id:
            messagebox.showwarning("Atención", "No puede bloquearse a sí mismo.")
            return
        row = next((r for r in self._usuarios_data if r[0] == id_u), None)
        if not row:
            return
        uname, estado_actual = row[1], row[5]
        accion = "bloquear" if estado_actual else "desbloquear"
        if messagebox.askyesno("Confirmar",
                f"¿Desea {accion} al usuario '{uname}'?", icon="warning"):
            if estado_actual:
                database.bloquear_usuario(id_u, self.usuario_id)
            else:
                database.desbloquear_usuario(id_u, self.usuario_id)
            self._cargar_usuarios()

    # =========================================================================
    # TAB 2 — MI CUENTA
    # =========================================================================

    def _build_tab_mi_cuenta(self):
        f = self.tab_mi_cuenta

        # Card central
        card = tk.Frame(f, bg="white", padx=50, pady=40)
        card.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(card, text="🔑  Cambiar Mi Contraseña",
                 bg="white", fg="#1e272e",
                 font=(tema.FUENTE, 14, "bold")).pack(pady=(0, 5))

        tk.Label(card,
                 text="Ingresa tu contraseña actual y la nueva para actualizar tus credenciales.",
                 bg="white", fg="#7f8c8d", font=(tema.FUENTE, 9),
                 wraplength=380).pack(pady=(0, 25))

        def campo_pwd(label, var):
            tk.Label(card, text=label, bg="white",
                     font=(tema.FUENTE, 9, "bold"), anchor="w",
                     width=38).pack(fill="x")
            frame = tk.Frame(card, bg="white")
            frame.pack(fill="x", pady=(3, 15))
            ent = tk.Entry(frame, textvariable=var, show="●",
                           font=(tema.FUENTE, 11), relief="flat", bg="#f1f2f6",
                           highlightthickness=1, highlightbackground="#dfe6e9",
                           width=32)
            ent.pack(side="left", ipady=6)
            # Toggle mostrar/ocultar
            var_show = tk.BooleanVar(value=False)
            def toggle(e=ent, v=var_show):
                e.config(show="" if v.get() else "●")
            tk.Checkbutton(frame, text="👁", variable=var_show,
                           bg="white", font=(tema.FUENTE, 10),
                           relief="flat", cursor="hand2",
                           command=lambda e=ent, v=var_show: e.config(
                               show="" if v.get() else "●")).pack(side="left", padx=6)
            return ent

        self.var_pwd_actual  = tk.StringVar()
        self.var_pwd_nueva   = tk.StringVar()
        self.var_pwd_confirma = tk.StringVar()

        campo_pwd("Contraseña Actual *", self.var_pwd_actual)
        campo_pwd("Nueva Contraseña *",  self.var_pwd_nueva)
        campo_pwd("Confirmar Nueva Contraseña *", self.var_pwd_confirma)

        # Requisitos
        req = tk.Frame(card, bg="#eaf4fb", padx=12, pady=10)
        req.pack(fill="x", pady=(0, 20))
        tk.Label(req, text="Requisitos de contraseña:",
                 bg="#eaf4fb", fg="#2980b9",
                 font=(tema.FUENTE, 8, "bold")).pack(anchor="w")
        for r in ["• Mínimo 8 caracteres",
                  "• Al menos una mayúscula y una minúscula",
                  "• Al menos un número",
                  "• Al menos un carácter especial (!@#$%^&*)"]:
            tk.Label(req, text=r, bg="#eaf4fb", fg="#2980b9",
                     font=(tema.FUENTE, 8)).pack(anchor="w")

        tk.Button(card, text="💾  Actualizar Contraseña",
                  bg="#27ae60", fg="white",
                  font=(tema.FUENTE, 11, "bold"),
                  relief="flat", cursor="hand2",
                  padx=20, pady=9,
                  command=self._cambiar_password).pack()

    def _cambiar_password(self):
        actual   = self.var_pwd_actual.get()
        nueva    = self.var_pwd_nueva.get()
        confirma = self.var_pwd_confirma.get()

        if not all([actual, nueva, confirma]):
            messagebox.showwarning("Campos incompletos",
                                   "Complete todos los campos.", parent=self)
            return

        # Verificar contraseña actual (cuenta para el límite de intentos fallidos)
        try:
            valida = database.login_usuario(
                next(r[1] for r in database.obtener_todos_usuarios()
                     if r[0] == self.usuario_id), actual)
        except database.CuentaBloqueada as e:
            messagebox.showerror("Cuenta Bloqueada",
                                 f"Demasiados intentos fallidos.\n"
                                 f"Intente de nuevo en {e.minutos} minuto(s).", parent=self)
            return
        if not valida:
            messagebox.showerror("Error",
                                 "La contraseña actual es incorrecta.", parent=self)
            return

        # Validar nueva contraseña
        error = self._validar_password(nueva)
        if error:
            messagebox.showerror("Contraseña inválida", error, parent=self)
            return

        if nueva != confirma:
            messagebox.showerror("Error",
                                 "La nueva contraseña y la confirmación no coinciden.", parent=self)
            return

        if nueva == actual:
            messagebox.showwarning("Atención",
                                   "La nueva contraseña debe ser diferente a la actual.", parent=self)
            return

        database.cambiar_password(self.usuario_id, nueva)
        self.var_pwd_actual.set("")
        self.var_pwd_nueva.set("")
        self.var_pwd_confirma.set("")
        messagebox.showinfo("Éxito", "Contraseña actualizada correctamente.", parent=self)

    @staticmethod
    def _validar_password(pwd):
        if len(pwd) < 8:
            return "La contraseña debe tener al menos 8 caracteres."
        if not re.search(r'[A-Z]', pwd):
            return "Debe incluir al menos una letra mayúscula."
        if not re.search(r'[a-z]', pwd):
            return "Debe incluir al menos una letra minúscula."
        if not re.search(r'\d', pwd):
            return "Debe incluir al menos un número."
        if not re.search(r'[!@#$%^&*()_+\-=\[\]{};:\'",.<>?/\\|`~]', pwd):
            return "Debe incluir al menos un carácter especial."
        return None


# =============================================================================
# FORMULARIO NUEVO / EDITAR USUARIO
# =============================================================================

class FormUsuario(tk.Toplevel):
    def __init__(self, parent, usuario_id_sesion, id_usuario=None, callback=None):
        super().__init__(parent)
        self.usuario_id_sesion = usuario_id_sesion
        self.id_usuario  = id_usuario
        self.callback    = callback
        self.editando    = id_usuario is not None

        self.title("Editar Usuario" if self.editando else "Nuevo Usuario")
        self.resizable(False, False)
        self.configure(bg="white")
        self.grab_set()
        self.focus_force()

        w, h = 520, 560 if not self.editando else 500
        sx, sy = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sx-w)//2}+{(sy-h)//2}")

        self._cargar_roles()
        self._build_ui()
        if self.editando:
            self._precargar()

    def _cargar_roles(self):
        # Solo un 'Creador' puede otorgar el rol 'Creador' (evita escalar privilegios)
        self.es_creador = database.obtener_rol_usuario(self.usuario_id_sesion) == "Creador"
        self.roles_lista = [(r[0], r[1]) for r in database.obtener_todos_roles()
                            if r[3] and (self.es_creador or r[1] != "Creador")]

    def _build_ui(self):
        titulo = "✏  Editar Usuario" if self.editando else "➕  Nuevo Usuario"
        tk.Label(self, text=titulo, bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 12, "bold")).pack(fill="x", ipady=10)

        form = tk.Frame(self, bg="white", padx=35, pady=20)
        form.pack(fill="both", expand=True)

        def lbl(t):
            tk.Label(form, text=t, bg="white",
                     font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")

        def entrada(var, placeholder=""):
            e = tk.Entry(form, textvariable=var, font=(tema.FUENTE, 10),
                         relief="flat", bg="#f1f2f6",
                         highlightthickness=1, highlightbackground="#dfe6e9")
            e.pack(fill="x", pady=(3, 12), ipady=5)
            return e

        # Fila nombre
        fila_nombre = tk.Frame(form, bg="white")
        fila_nombre.pack(fill="x")
        col1 = tk.Frame(fila_nombre, bg="white")
        col1.pack(side="left", expand=True, fill="x", padx=(0, 8))
        col2 = tk.Frame(fila_nombre, bg="white")
        col2.pack(side="left", expand=True, fill="x")

        self.var_pnom = tk.StringVar()
        self.var_pape = tk.StringVar()
        tk.Label(col1, text="Primer Nombre *", bg="white",
                 font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")
        tk.Entry(col1, textvariable=self.var_pnom, font=(tema.FUENTE, 10),
                 relief="flat", bg="#f1f2f6",
                 highlightthickness=1, highlightbackground="#dfe6e9").pack(
                 fill="x", pady=(3, 12), ipady=5)

        tk.Label(col2, text="Primer Apellido", bg="white",
                 font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")
        tk.Entry(col2, textvariable=self.var_pape, font=(tema.FUENTE, 10),
                 relief="flat", bg="#f1f2f6",
                 highlightthickness=1, highlightbackground="#dfe6e9").pack(
                 fill="x", pady=(3, 12), ipady=5)

        lbl("Nombre de Usuario *")
        self.var_uname = tk.StringVar()
        entrada(self.var_uname)

        lbl("Email")
        self.var_email = tk.StringVar()
        entrada(self.var_email)

        lbl("Rol *")
        self.var_rol = tk.StringVar()
        self._rol_display = [r[1] for r in self.roles_lista]
        self.cmb_rol = ttk.Combobox(form, textvariable=self.var_rol,
                                     state="readonly", values=self._rol_display,
                                     font=(tema.FUENTE, 10))
        self.cmb_rol.pack(fill="x", pady=(3, 12), ipady=4)

        # Contraseña solo en modo nuevo
        if not self.editando:
            lbl("Contraseña *")
            pwd_frame = tk.Frame(form, bg="white")
            pwd_frame.pack(fill="x", pady=(3, 4))
            self.var_pwd = tk.StringVar()
            self.ent_pwd = tk.Entry(pwd_frame, textvariable=self.var_pwd,
                                    show="●", font=(tema.FUENTE, 10),
                                    relief="flat", bg="#f1f2f6",
                                    highlightthickness=1, highlightbackground="#dfe6e9")
            self.ent_pwd.pack(side="left", fill="x", expand=True, ipady=5)
            var_show = tk.BooleanVar()
            tk.Checkbutton(pwd_frame, text="👁", variable=var_show, bg="white",
                           font=(tema.FUENTE, 10), relief="flat", cursor="hand2",
                           command=lambda: self.ent_pwd.config(
                               show="" if var_show.get() else "●")).pack(side="left", padx=6)

            tk.Label(form,
                     text="Mín. 8 chars · mayúscula · número · carácter especial",
                     bg="white", fg="#7f8c8d", font=(tema.FUENTE, 8)).pack(anchor="w", pady=(0, 8))

        # Botones
        btn_f = tk.Frame(self, bg="white", pady=12)
        btn_f.pack(fill="x", padx=35)
        tk.Button(btn_f, text="💾  Guardar",
                  bg="#27ae60", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2", padx=20, pady=7,
                  command=self._guardar).pack(side="left", padx=(0, 10))
        tk.Button(btn_f, text="Cancelar",
                  bg="#ecf0f1", fg="#2d3436", font=(tema.FUENTE, 10),
                  relief="flat", cursor="hand2", padx=20, pady=7,
                  command=self.destroy).pack(side="left")

    def _precargar(self):
        row = database.obtener_usuario_por_id(self.id_usuario)
        if not row:
            return
        _, uname, email, pnom, pape, _ = row
        self.var_pnom.set(pnom or "")
        self.var_pape.set(pape or "")
        self.var_uname.set(uname)
        self.var_email.set(email or "")
        id_rol = database.obtener_rol_id_usuario(self.id_usuario)
        if id_rol:
            for i, (rid, rnom) in enumerate(self.roles_lista):
                if rid == id_rol:
                    self.var_rol.set(rnom)
                    break

    def _get_id_rol(self):
        nombre = self.var_rol.get()
        for rid, rnom in self.roles_lista:
            if rnom == nombre:
                return rid
        return None

    def _guardar(self):
        pnom  = self.var_pnom.get().strip()
        pape  = self.var_pape.get().strip()
        uname = self.var_uname.get().strip()
        email = self.var_email.get().strip()
        id_rol = self._get_id_rol()

        # Reglas de seguridad sobre roles
        if self.editando:
            if not self.es_creador and database.obtener_rol_usuario(self.id_usuario) == "Creador":
                messagebox.showerror("Acceso denegado",
                                     "Solo un usuario 'Creador' puede modificar a otro 'Creador'.", parent=self)
                return
            if (self.id_usuario == self.usuario_id_sesion and
                    id_rol != database.obtener_rol_id_usuario(self.id_usuario)):
                messagebox.showerror("Acceso denegado",
                                     "No puede cambiar su propio rol.", parent=self)
                return

        # Validaciones
        if not pnom:
            messagebox.showwarning("Campo requerido", "El nombre es obligatorio.", parent=self)
            return
        if not uname:
            messagebox.showwarning("Campo requerido", "El nombre de usuario es obligatorio.", parent=self)
            return
        if not id_rol:
            messagebox.showwarning("Campo requerido", "Seleccione un rol.", parent=self)
            return
        if email and not re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', email):
            messagebox.showerror("Email inválido", "El formato del email no es válido.", parent=self)
            return
        if database.verificar_username_duplicado(uname, excluir_id=self.id_usuario):
            messagebox.showerror("Duplicado",
                                 f"El nombre de usuario '{uname}' ya está en uso.", parent=self)
            return
        if database.verificar_email_duplicado(email, excluir_id=self.id_usuario):
            messagebox.showerror("Duplicado",
                                 f"El email '{email}' ya está registrado.", parent=self)
            return

        if not self.editando:
            pwd = self.var_pwd.get()
            error_pwd = UsuariosView._validar_password(pwd)
            if error_pwd:
                messagebox.showerror("Contraseña inválida", error_pwd, parent=self)
                return
            ok = database.insertar_usuario(uname, pwd, email, pnom, pape,
                                           id_rol, self.usuario_id_sesion)
        else:
            ok = database.actualizar_usuario(self.id_usuario, uname, email,
                                             pnom, pape, id_rol, self.usuario_id_sesion)

        if ok:
            messagebox.showinfo("Éxito", "Usuario guardado correctamente.", parent=self)
            if self.callback:
                self.callback()
            self.destroy()
        else:
            messagebox.showerror("Error",
                                 "No se pudo guardar. Verifique los datos.", parent=self)


# =============================================================================
# VENTANA CONTRASEÑA TEMPORAL
# =============================================================================

class VentanaPasswordTemporal(tk.Toplevel):
    """Muestra la contraseña temporal tras un reset — solo visible una vez."""
    def __init__(self, parent, username, password_temp):
        super().__init__(parent)
        self.title("Contraseña Temporal Generada")
        self.resizable(False, False)
        self.configure(bg="white")
        self.grab_set()
        self.focus_force()

        w, h = 420, 280
        sx, sy = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sx-w)//2}+{(sy-h)//2}")

        tk.Label(self, text="🔄  Contraseña Reseteada",
                 bg="#e67e22", fg="white",
                 font=(tema.FUENTE, 12, "bold")).pack(fill="x", ipady=12)

        body = tk.Frame(self, bg="white", padx=30, pady=20)
        body.pack(fill="both", expand=True)

        tk.Label(body, text=f"Usuario: {username}",
                 bg="white", fg="#2d3436",
                 font=(tema.FUENTE, 10, "bold")).pack(anchor="w", pady=(0, 15))

        tk.Label(body, text="Contraseña temporal:",
                 bg="white", fg="#7f8c8d",
                 font=(tema.FUENTE, 9)).pack(anchor="w")

        pwd_frame = tk.Frame(body, bg="#fef9e7", relief="solid", bd=1)
        pwd_frame.pack(fill="x", pady=(5, 15), ipady=10)
        tk.Label(pwd_frame, text=password_temp,
                 bg="#fef9e7", fg="#1e272e",
                 font=(tema.FUENTE_MONO, 14, "bold")).pack()

        tk.Label(body,
                 text="⚠  Comparta esta contraseña con el usuario de forma segura.\n"
                      "El usuario deberá cambiarla en su próximo acceso.",
                 bg="white", fg="#e74c3c",
                 font=(tema.FUENTE, 8),
                 justify="left", wraplength=360).pack(anchor="w", pady=(0, 15))

        tk.Button(body, text="✅  Entendido — Cerrar",
                  bg="#27ae60", fg="white",
                  font=(tema.FUENTE, 10, "bold"),
                  relief="flat", cursor="hand2",
                  padx=20, pady=7,
                  command=self.destroy).pack()
