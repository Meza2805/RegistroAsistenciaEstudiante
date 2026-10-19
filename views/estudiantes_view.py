import tkinter as tk
from tkinter import ttk, messagebox
import database
from views.permisos import verificar_permiso
import re
from views import tema

class EstudiantesView(tk.Frame):
    """
    Contenedor principal del módulo de Estudiantes.
    Incluye un sidebar (similar a Configuración) y un área de trabajo dinámica.
    """
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="white")
        self.usuario_id = usuario_id
        self.buttons = {}
        self.menu_expandido = True 

        # --- SIDEBAR DINÁMICO ---
        self.sidebar = tk.Frame(self, bg="#2f3640", width=220)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self.header_frame = tk.Frame(self.sidebar, bg="#2f3640")
        self.header_frame.pack(fill="x", pady=(10, 20))

        self.btn_toggle = tk.Button(self.header_frame, text="☰", font=(tema.FUENTE, 12, "bold"),
                                   bg="#2f3640", fg="white", relief="flat", cursor="hand2",
                                   activebackground="#353b48", activeforeground="white",
                                   command=self.toggle_menu)
        self.btn_toggle.pack(side="right", padx=10)

        self.lbl_titulo = tk.Label(self.header_frame, text=" ESTUDIANTES", 
                                  font=(tema.FUENTE, 9, "bold"), bg="#2f3640", fg="#dcdde1")
        self.lbl_titulo.pack(side="left", padx=10)

        self.menu_options = [
            ("Registro Maestro", "registro", "📝", self.mostrar_registro_maestro),
            ("Asignación de Carnets", "carnets", "🪪", self.mostrar_asignacion_carnets),
            ("Historial / Bajas", "historial", "📂", lambda: self.mostrar_proximamente("Historial"))
        ]

        for text, key, icon, command in self.menu_options:
            btn = tk.Button(self.sidebar, text=f"{icon}   {text}", font=(tema.FUENTE, 10),
                            relief="flat", bg="#2f3640", fg="#95a5a6",
                            anchor="w", padx=20, pady=12, cursor="hand2",
                            activebackground="#353b48", activeforeground="white",
                            command=command)
            btn.pack(fill="x")
            self.buttons[key] = {"btn": btn, "text": text, "icon": icon}

        self.work_area = tk.Frame(self, bg="#f5f6fa")
        self.work_area.pack(side="right", expand=True, fill="both")
        
        self.mostrar_registro_maestro()

    def toggle_menu(self):
        if self.menu_expandido:
            self.sidebar.configure(width=60)
            self.lbl_titulo.pack_forget() 
            for key in self.buttons:
                self.buttons[key]["btn"].configure(text=self.buttons[key]["icon"], anchor="center", padx=0)
            self.menu_expandido = False
        else:
            self.sidebar.configure(width=220)
            self.lbl_titulo.pack(side="left", padx=10) 
            for key in self.buttons:
                txt = self.buttons[key]["text"]
                ico = self.buttons[key]["icon"]
                self.buttons[key]["btn"].configure(text=f"{ico}   {txt}", anchor="w", padx=20)
            self.menu_expandido = True

    def actualizar_estilo_botones(self, active_key):
        for key in self.buttons:
            btn = self.buttons[key]["btn"]
            if key == active_key:
                btn.configure(bg="#353b48", fg="white")
            else:
                btn.configure(bg="#2f3640", fg="#95a5a6")

    def limpiar_area(self):
        for widget in self.work_area.winfo_children():
            widget.destroy()

    def mostrar_registro_maestro(self):
        self.actualizar_estilo_botones("registro")
        self.limpiar_area()
        view = RegistroEstudianteFrame(self.work_area, self.usuario_id)
        view.pack(expand=True, fill="both")
    
    def mostrar_asignacion_carnets(self):
        self.actualizar_estilo_botones("carnets")
        self.limpiar_area()
        view = AsignacionCarnetsFrame(self.work_area, self.usuario_id)
        view.pack(expand=True, fill="both")

    def mostrar_proximamente(self, modulo):
        self.limpiar_area()
        self.actualizar_estilo_botones(None) 
        tk.Label(self.work_area, text=f"Módulo: {modulo}\nPróximamente...", 
                 bg="#f5f6fa", fg="#7f8c8d", font=(tema.FUENTE, 16)).pack(expand=True)


# =============================================================================
# SUB-VISTA: REGISTRO MAESTRO DE ESTUDIANTES (EL CRUD)
# =============================================================================

class RegistroEstudianteFrame(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="#f5f6fa")
        self.usuario_id = usuario_id
        self.edit_id = None
        self.setup_ui()

    def setup_ui(self):
        # HEADER INTERNO
        header = tk.Frame(self, bg="white", height=60)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)
        tk.Label(header, text="👤 Catálogo General de Estudiantes", 
                 bg="white", font=(tema.FUENTE, 14, "bold"), fg="#2c3e50").pack(side="left", padx=30)

        # CONTENEDOR PRINCIPAL DEL BODY
        self.body = tk.Frame(self, bg="#f5f6fa")
        self.body.pack(expand=True, fill="both", padx=20, pady=20)

        # =====================================================================
        # PANEL IZQUIERDO (FORMULARIO FIJO)
        # =====================================================================
        # MEJORA: Usamos width fijo (ej: 380px) y pack_propagate(False) 
        # para que no se comprima sin importar el tamaño de la ventana.
        self.form_frame = tk.Frame(self.body, bg="white", width=380, highlightbackground="#dcdde1", highlightthickness=1)
        self.form_frame.pack_propagate(False)
        self.form_frame.pack(side="left", fill="y", padx=(0, 15)) # Empaquetado a la izquierda

        # Barra superior del panel izquierdo
        top_bar_form = tk.Frame(self.form_frame, bg="white")
        top_bar_form.pack(fill="x", padx=15, pady=15)
        
        tk.Label(top_bar_form, text="Datos Personales", bg="white", font=(tema.FUENTE, 12, "bold"), fg="#34495e").pack(side="left")
        btn_close_panel = tk.Button(top_bar_form, text="✖", fg="#e74c3c", bg="white", font=(tema.FUENTE, 10, "bold"), 
                                    relief="flat", cursor="hand2", command=self.ocultar_formulario)
        btn_close_panel.pack(side="right")

        # Contenedor del Scroll
        canvas_container = tk.Frame(self.form_frame, bg="white")
        canvas_container.pack(expand=True, fill="both")

        canvas_form = tk.Canvas(canvas_container, bg="white", highlightthickness=0)
        scroll_form = ttk.Scrollbar(canvas_container, orient="vertical", command=canvas_form.yview)
        self.scrollable_form = tk.Frame(canvas_form, bg="white")

        self.scrollable_form.bind("<Configure>", lambda e: canvas_form.configure(scrollregion=canvas_form.bbox("all")))
        # El frame interior debe tener el mismo ancho que el canvas para que no se corte
        canvas_window = canvas_form.create_window((0, 0), window=self.scrollable_form, anchor="nw")
        
        def ajustar_ancho(event):
            canvas_form.itemconfig(canvas_window, width=event.width)
        canvas_form.bind('<Configure>', ajustar_ancho)

        canvas_form.configure(yscrollcommand=scroll_form.set)

        canvas_form.pack(side="left", fill="both", expand=True)
        scroll_form.pack(side="right", fill="y")

        # --- CAMPOS DEL FORMULARIO ---
        container = tk.Frame(self.scrollable_form, bg="white")
        container.pack(fill="both", padx=20, pady=(5, 0))

        tk.Label(container, text="Tipo de Documento *", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.cb_tipo_dni = ttk.Combobox(container, values=["Cédula de Identidad", "Partida de Nacimiento"], state="readonly", font=(tema.FUENTE, 10))
        self.cb_tipo_dni.set("Cédula de Identidad")
        self.cb_tipo_dni.pack(fill="x", pady=(2, 10))
        self.cb_tipo_dni.bind("<<ComboboxSelected>>", self.cambio_tipo_documento)

        tk.Label(container, text="Número de Documento *", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_dni = tk.Entry(container, font=(tema.FUENTE, 11), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_dni.pack(fill="x", pady=(2, 10), ipady=3)
        self.ent_dni.bind("<KeyRelease>", self.auto_formato_cedula)

        # Fila Nombres
        row_nombres = tk.Frame(container, bg="white")
        row_nombres.pack(fill="x", pady=(2, 10))
        col_pn = tk.Frame(row_nombres, bg="white"); col_pn.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Label(col_pn, text="Primer Nombre *", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_p_nombre = tk.Entry(col_pn, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_p_nombre.pack(fill="x", ipady=3)

        col_sn = tk.Frame(row_nombres, bg="white"); col_sn.pack(side="left", fill="x", expand=True)
        tk.Label(col_sn, text="Segundo Nombre", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_s_nombre = tk.Entry(col_sn, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_s_nombre.pack(fill="x", ipady=3)

        # Fila Apellidos
        row_apellidos = tk.Frame(container, bg="white")
        row_apellidos.pack(fill="x", pady=(2, 10))
        col_pa = tk.Frame(row_apellidos, bg="white"); col_pa.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Label(col_pa, text="Primer Apellido *", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_p_apellido = tk.Entry(col_pa, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_p_apellido.pack(fill="x", ipady=3)

        col_sa = tk.Frame(row_apellidos, bg="white"); col_sa.pack(side="left", fill="x", expand=True)
        tk.Label(col_sa, text="Segundo Apellido", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_s_apellido = tk.Entry(col_sa, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_s_apellido.pack(fill="x", ipady=3)

        tk.Label(container, text="Sexo", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.cb_sexo = ttk.Combobox(container, values=["", "Femenino", "Masculino"], state="readonly",
                                    font=(tema.FUENTE, 10))
        self.cb_sexo.pack(fill="x", pady=(2, 10))

        tk.Label(container, text="Teléfono Celular (8 dígitos)", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_tel = tk.Entry(container, font=(tema.FUENTE, 11), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_tel.pack(fill="x", pady=(2, 10), ipady=3)
        self.ent_tel.bind("<FocusOut>", self.validar_telefono)

        tk.Label(container, text="Dirección Exacta", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.txt_dir = tk.Text(container, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat", height=3)
        self.txt_dir.pack(fill="x", pady=(2, 10))

        # Botones Fijos Abajo
        botones_frame = tk.Frame(self.form_frame, bg="white")
        botones_frame.pack(fill="x", side="bottom", padx=20, pady=15)

        self.btn_save = tk.Button(botones_frame, text="GUARDAR ESTUDIANTE", bg="#27ae60", fg="white", 
                                  font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2", command=self.guardar_datos)
        self.btn_save.pack(fill="x", pady=2)

        self.btn_cancel = tk.Button(botones_frame, text="CANCELAR", bg="#95a5a6", fg="white", 
                                    font=(tema.FUENTE, 10), relief="flat", cursor="hand2", command=self.limpiar_formulario)
        self.btn_cancel.pack(fill="x", pady=2)
        self.btn_cancel.pack_forget()

        # =====================================================================
        # PANEL DERECHO (TABLA - Ocupa el resto del espacio)
        # =====================================================================
        self.table_frame = tk.Frame(self.body, bg="white", highlightbackground="#dcdde1", highlightthickness=1)
        self.table_frame.pack(side="left", expand=True, fill="both")

        toolbar = tk.Frame(self.table_frame, bg="white")
        toolbar.pack(fill="x", padx=15, pady=15)

        self.btn_mostrar_form = tk.Button(toolbar, text="➕ Nuevo Estudiante", bg="#3498db", fg="white", 
                                          font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2", 
                                          command=self.mostrar_formulario)
        self.btn_mostrar_form.pack(side="left")
        self.btn_mostrar_form.pack_forget() # Oculto al inicio

        search_frame = tk.Frame(toolbar, bg="white")
        search_frame.pack(side="right")
        tk.Label(search_frame, text="🔍 Buscar:", bg="white", font=(tema.FUENTE, 10, "bold")).pack(side="left", padx=5)
        self.ent_buscar = tk.Entry(search_frame, font=(tema.FUENTE, 11), bg="#f1f2f6", relief="flat", highlightthickness=1, width=30)
        self.ent_buscar.pack(side="left", ipady=3)
        self.ent_buscar.bind("<KeyRelease>", self.filtrar_tabla)

        columnas = ("ID", "DNI", "Nombres", "Apellidos", "Teléfono", "Estado")
        display_cols = ["DNI", "Nombres", "Apellidos", "Teléfono", "Estado"]
        self.tabla = ttk.Treeview(self.table_frame, columns=columnas, show="headings", displaycolumns=display_cols)
        
        titulos = {"DNI": "DOCUMENTO", "Nombres": "NOMBRES", "Apellidos": "APELLIDOS", "Teléfono": "TELÉFONO", "Estado": "ESTADO"}
        for col in display_cols:
            self.tabla.heading(col, text=titulos.get(col))
            self.tabla.column(col, width=120, anchor="w" if col in ["Nombres", "Apellidos"] else "center")
        
        scroll_y = ttk.Scrollbar(self.table_frame, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="right", fill="y")
        self.tabla.pack(expand=True, fill="both", padx=15)

        actions = tk.Frame(self.table_frame, bg="white")
        actions.pack(fill="x", side="bottom", pady=(10, 20), padx=15)
        tk.Button(actions, text="✏️ EDITAR", bg="#f39c12", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", padx=20, pady=8, command=self.preparar_edicion).pack(side="left", padx=(0, 10))

        self.cargar_datos()

    # --- MÉTODOS DE COMPORTAMIENTO ---
    def mostrar_formulario(self):
        if not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        self.form_frame.pack(side="left", fill="y", padx=(0, 15), before=self.table_frame)
        self.btn_mostrar_form.pack_forget()

    def ocultar_formulario(self):
        self.form_frame.pack_forget()
        self.btn_mostrar_form.pack(side="left")

    def cambio_tipo_documento(self, event=None):
        self.ent_dni.delete(0, tk.END)

    def auto_formato_cedula(self, event):
        """Muestra guiones visualmente, pero permite escritura fluida"""
        if self.cb_tipo_dni.get() != "Cédula de Identidad": return
        if event.keysym in ['BackSpace', 'Delete', 'Left', 'Right']: return

        texto = self.ent_dni.get().replace("-", "").upper()
        nuevo_texto = ""
        texto_limpio = "".join([c for i, c in enumerate(texto) if (i < 13 and c.isdigit()) or (i == 13 and c.isalpha())])
        
        for i, char in enumerate(texto_limpio):
            if i == 3 or i == 9: nuevo_texto += "-"
            nuevo_texto += char

        if len(nuevo_texto) > 16: nuevo_texto = nuevo_texto[:16]
        self.ent_dni.delete(0, tk.END)
        self.ent_dni.insert(0, nuevo_texto)

    def validar_telefono(self, event):
        tel = self.ent_tel.get().strip()
        if not tel: return 
        if not tel.isdigit() or len(tel) != 8:
            messagebox.showerror("Teléfono Inválido", "Debe contener exactamente 8 dígitos numéricos.")
            self.ent_tel.focus()
            self.ent_tel.delete(0, tk.END)

    def validar_formato_dni(self, dni_visual, tipo):
        """Valida que el DNI sea correcto antes de guardar"""
        dni_bd = dni_visual.replace("-", "").replace(" ", "") 
        
        if tipo == "Cédula de Identidad":
            if not re.match(r"^\d{13}[A-Z]$", dni_bd):
                return False, "Formato incorrecto. Debe ser 13 números seguidos de 1 letra.", ""
        else:
            if not (8 <= len(dni_bd) <= 15) or not dni_bd.isalnum():
                return False, "Partida debe tener 8-15 caracteres alfanuméricos.", ""
                
        return True, "", dni_bd 

    def cargar_datos(self, filtro=""):
        for item in self.tabla.get_children(): self.tabla.delete(item)
        filtro = filtro.upper()
        self._extra = {}  # id -> (dirección, sexo): datos que no se muestran en la tabla
        try:
            for fila in database.obtener_todos_estudiantes():
                datos = list(fila)
                self._extra[fila[0]] = (fila[10] or "", fila[11])
                
                # Formatear el DNI visualmente en la tabla si es cédula
                if len(datos[1]) == 14 and datos[1][-1].isalpha():
                    datos[1] = f"{datos[1][:3]}-{datos[1][3:9]}-{datos[1][9:]}"

                datos[5] = "ACTIVO" if fila[5] == 1 else "DESACTIVADO"
                cadena_busqueda = f"{datos[1]} {datos[2]} {datos[3]}".upper()
                if filtro in cadena_busqueda:
                    self.tabla.insert("", tk.END, values=(datos[0], datos[1], datos[2], datos[3], datos[4], datos[5]))
        except Exception as e: print("Error cargando tabla:", e)

    def filtrar_tabla(self, event):
        self.cargar_datos(self.ent_buscar.get().strip())

    def guardar_datos(self):
        if not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        dni_visual = self.ent_dni.get().strip().upper()
        tipo = self.cb_tipo_dni.get()
        pn = self.ent_p_nombre.get().strip().upper()
        sn = self.ent_s_nombre.get().strip().upper()
        pa = self.ent_p_apellido.get().strip().upper()
        sa = self.ent_s_apellido.get().strip().upper()
        tel = self.ent_tel.get().strip()
        dir = self.txt_dir.get("1.0", tk.END).strip().upper()
        sexo = {"Femenino": "F", "Masculino": "M"}.get(self.cb_sexo.get())

        if not dni_visual or not pn or not pa:
            messagebox.showwarning("Atención", "Campos con (*) son obligatorios.")
            return

        valido, msg, dni_bd = self.validar_formato_dni(dni_visual, tipo)
        if not valido:
            messagebox.showerror("Error de Documento", msg); self.ent_dni.focus(); return

        nombres_completos = f"{pn} {sn}".strip()
        apellidos_completos = f"{pa} {sa}".strip()

        try:
            if self.edit_id is None:
                database.insertar_estudiante(dni_bd, nombres_completos, apellidos_completos, "", dir, tel, self.usuario_id, sexo)
                messagebox.showinfo("Éxito", "Estudiante registrado.")
            else:
                database.actualizar_estudiante(self.edit_id, dni_bd, nombres_completos, apellidos_completos, dir, tel, self.usuario_id, sexo)
                messagebox.showinfo("Éxito", "Datos actualizados.")
            self.limpiar_formulario()
            self.cargar_datos()
        except Exception as e:
            if "UNIQUE constraint failed" in str(e): messagebox.showerror("Duplicado", "Este DNI ya existe.")
            else: messagebox.showerror("Error", str(e))

    def preparar_edicion(self):
        if not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        sel = self.tabla.selection()
        if not sel: 
            messagebox.showwarning("Atención", "Seleccione un estudiante."); return
        v = self.tabla.item(sel)['values']
        self.edit_id = v[0]
        self.mostrar_formulario()
        self.limpiar_formulario(reset_id=False)
        
        self.ent_dni.insert(0, v[1]) 
        
        nombres = str(v[2]).split()
        self.ent_p_nombre.insert(0, nombres[0] if len(nombres) > 0 else "")
        self.ent_s_nombre.insert(0, " ".join(nombres[1:]) if len(nombres) > 1 else "")
        
        apellidos = str(v[3]).split()
        self.ent_p_apellido.insert(0, apellidos[0] if len(apellidos) > 0 else "")
        self.ent_s_apellido.insert(0, " ".join(apellidos[1:]) if len(apellidos) > 1 else "")
        
        if v[4] != "None": self.ent_tel.insert(0, v[4])
        direccion, sexo = self._extra.get(self.edit_id, ("", None))
        self.txt_dir.insert("1.0", direccion)
        self.cb_sexo.set({"F": "Femenino", "M": "Masculino"}.get(sexo, ""))
        self.btn_save.config(text="ACTUALIZAR ESTUDIANTE", bg="#f39c12")
        self.btn_cancel.pack(fill="x", pady=2)

    def limpiar_formulario(self, reset_id=True):
        if reset_id: self.edit_id = None
        self.cb_tipo_dni.set("Cédula de Identidad")
        self.ent_dni.delete(0, tk.END)
        self.ent_p_nombre.delete(0, tk.END); self.ent_s_nombre.delete(0, tk.END)
        self.ent_p_apellido.delete(0, tk.END); self.ent_s_apellido.delete(0, tk.END)
        self.ent_tel.delete(0, tk.END); self.txt_dir.delete("1.0", tk.END)
        self.cb_sexo.set("")
        self.btn_save.config(text="GUARDAR ESTUDIANTE", bg="#27ae60")
        self.btn_cancel.pack_forget()

# =============================================================================
# SUB-VISTA: ASIGNACIÓN DE CARNETS
# =============================================================================

class AsignacionCarnetsFrame(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="#f5f6fa")
        self.usuario_id = usuario_id
        self.edit_id = None
        self.dict_estudiantes = {} # Para mapear "DNI - Nombre" -> ID
        self.dict_centros = {}     # Para mapear "Nombre Centro" -> ID
        self.lista_estudiantes_completa = [] # NUEVO: Guarda la lista original para el Select2
        self.setup_ui()

    def setup_ui(self):
        # HEADER
        header = tk.Frame(self, bg="white", height=60)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)
        tk.Label(header, text="🪪 Asignación de Carnets por Sede", 
                 bg="white", font=(tema.FUENTE, 14, "bold"), fg="#2c3e50").pack(side="left", padx=30)

        self.body = tk.Frame(self, bg="#f5f6fa")
        self.body.pack(expand=True, fill="both", padx=20, pady=20)

        # --- PANEL IZQUIERDO (FORMULARIO FIJO 380px) ---
        self.form_frame = tk.Frame(self.body, bg="white", width=380, highlightbackground="#dcdde1", highlightthickness=1)
        self.form_frame.pack_propagate(False)
        self.form_frame.pack(side="left", fill="y", padx=(0, 15))

        top_bar_form = tk.Frame(self.form_frame, bg="white")
        top_bar_form.pack(fill="x", padx=15, pady=15)
        
        tk.Label(top_bar_form, text="Vincular Estudiante", bg="white", font=(tema.FUENTE, 12, "bold"), fg="#34495e").pack(side="left")
        btn_close_panel = tk.Button(top_bar_form, text="✖", fg="#e74c3c", bg="white", font=(tema.FUENTE, 10, "bold"), 
                                    relief="flat", cursor="hand2", command=self.ocultar_formulario)
        btn_close_panel.pack(side="right")

        container = tk.Frame(self.form_frame, bg="white")
        container.pack(fill="both", expand=True, padx=20, pady=(10, 0))

        # Selector de Estudiante (ESTILO SELECT2)
        tk.Label(container, text="Buscar Estudiante (DNI o Nombre) *", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        # MEJORA: Ya no es readonly. Permite escribir para buscar.
        self.cb_estudiante = ttk.Combobox(container, font=(tema.FUENTE, 10))
        self.cb_estudiante.pack(fill="x", pady=(2, 15), ipady=3)
        self.cb_estudiante.bind("<KeyRelease>", self.buscar_estudiante_select2) # Evento de búsqueda

        # Selector de Centro/Sede
        tk.Label(container, text="Sede / Centro Educativo *", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.cb_centro = ttk.Combobox(container, state="readonly", font=(tema.FUENTE, 10))
        self.cb_centro.pack(fill="x", pady=(2, 15), ipady=3)

        # Número de Carnet
        tk.Label(container, text="Número de Carnet *", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_carnet = tk.Entry(container, font=(tema.FUENTE, 11), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_carnet.pack(fill="x", pady=(2, 20), ipady=3)

        # Botones Fijos
        botones_frame = tk.Frame(self.form_frame, bg="white")
        botones_frame.pack(fill="x", side="bottom", padx=20, pady=15)

        self.btn_save = tk.Button(botones_frame, text="ASIGNAR CARNET", bg="#27ae60", fg="white", 
                                  font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2", command=self.guardar_datos)
        self.btn_save.pack(fill="x", pady=2)

        self.btn_cancel = tk.Button(botones_frame, text="CANCELAR", bg="#95a5a6", fg="white", 
                                    font=(tema.FUENTE, 10), relief="flat", cursor="hand2", command=self.limpiar_formulario)
        self.btn_cancel.pack(fill="x", pady=2)
        self.btn_cancel.pack_forget()

        # --- PANEL DERECHO (TABLA RESPONSIVA) ---
        self.table_frame = tk.Frame(self.body, bg="white", highlightbackground="#dcdde1", highlightthickness=1)
        self.table_frame.pack(side="left", expand=True, fill="both")

        toolbar = tk.Frame(self.table_frame, bg="white")
        toolbar.pack(fill="x", padx=15, pady=15)

        self.btn_mostrar_form = tk.Button(toolbar, text="➕ Nueva Asignación", bg="#3498db", fg="white", 
                                          font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2", 
                                          command=self.mostrar_formulario)
        self.btn_mostrar_form.pack(side="left")
        self.btn_mostrar_form.pack_forget() 

        search_frame = tk.Frame(toolbar, bg="white")
        search_frame.pack(side="right")
        tk.Label(search_frame, text="🔍 Buscar:", bg="white", font=(tema.FUENTE, 10, "bold")).pack(side="left", padx=5)
        self.ent_buscar = tk.Entry(search_frame, font=(tema.FUENTE, 11), bg="#f1f2f6", relief="flat", highlightthickness=1, width=30)
        self.ent_buscar.pack(side="left", ipady=3)
        self.ent_buscar.bind("<KeyRelease>", self.filtrar_tabla)

        columnas = ("ID_EC", "DNI", "Estudiante", "Sede", "Carnet", "Estado", "ID_EST", "ID_CEN")
        display_cols = ["DNI", "Estudiante", "Sede", "Carnet", "Estado"]
        self.tabla = ttk.Treeview(self.table_frame, columns=columnas, show="headings", displaycolumns=display_cols)
        
        titulos = {"DNI": "DNI", "Estudiante": "ESTUDIANTE", "Sede": "SEDE / CENTRO", "Carnet": "CARNET", "Estado": "ESTADO"}
        for col in display_cols:
            self.tabla.heading(col, text=titulos.get(col))
            self.tabla.column(col, width=120, anchor="w" if col in ["Estudiante", "Sede"] else "center")
        
        scroll_y = ttk.Scrollbar(self.table_frame, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="right", fill="y")
        self.tabla.pack(expand=True, fill="both", padx=15)

        actions = tk.Frame(self.table_frame, bg="white")
        actions.pack(fill="x", side="bottom", pady=(10, 20), padx=15)
        tk.Button(actions, text="✏️ EDITAR CARNET", bg="#f39c12", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", padx=20, pady=8, command=self.preparar_edicion).pack(side="left", padx=(0, 10))

        # Iniciar Carga de datos
        self.cargar_combos()
        self.cargar_datos()

    # --- MÉTODOS DE UX Y CARGA ---
    def cargar_combos(self):
            """Llena los selectores, ordena alfabéticamente por nombre y crea diccionarios."""
            # 1. Estudiantes
            self.dict_estudiantes.clear()
            self.lista_estudiantes_completa.clear()
            
            for e in database.obtener_todos_estudiantes():
                if e[5] == 1: # Solo estudiantes ACTIVOS
                    dni_vis = f"{e[1][:3]}-{e[1][3:9]}-{e[1][9:]}" if len(e[1])==14 and e[1][-1].isalpha() else e[1]
                    texto_combo = f"{dni_vis} | {e[2]} {e[3]}"
                    self.dict_estudiantes[texto_combo] = e[0] # ID
                    self.lista_estudiantes_completa.append(texto_combo)
            
            # Ordenar alfabéticamente por los NOMBRES
            self.lista_estudiantes_completa.sort(key=lambda x: x.split(" | ")[1])
            self.cb_estudiante['values'] = self.lista_estudiantes_completa

            # 2. Centros
            self.dict_centros.clear()
            lista_cen = []
            for c in database.obtener_todos_centros():
                if c[3] == 1: # Solo centros ACTIVOS
                    # NUEVO: Concatenamos el código (c[1]) y el nombre completo (c[2])
                    universidad = c[2] if c[2] else "Sin Nombre Registrado"
                    texto_combo = f"{c[1]} | {universidad}"
                    self.dict_centros[texto_combo] = c[0] # ID
                    lista_cen.append(texto_combo)
            
            lista_cen.sort() # Ordenamos sedes alfabéticamente
            self.cb_centro['values'] = lista_cen

    def cargar_datos(self, filtro=""):
        for item in self.tabla.get_children(): self.tabla.delete(item)
        filtro = filtro.upper()
        try:
            for fila in database.obtener_todos_carnets():
                # fila = (0:id_ec, 1:dni, 2:nombres, 3:apellidos, 4:codigo_centro, 5:carnet, 6:estado, 7:id_est, 8:id_cen, 9:nombre_completo)
                dni_vis = f"{fila[1][:3]}-{fila[1][3:9]}-{fila[1][9:]}" if len(fila[1])==14 and fila[1][-1].isalpha() else fila[1]
                estudiante_nombre = f"{fila[2]} {fila[3]}"
                estado_txt = "ACTIVO" if fila[6] == 1 else "DESACTIVADO"
                
                # NUEVO: Mostrar "CÓDIGO | NOMBRE" también en la tabla
                universidad = fila[9] if fila[9] else "Sin Nombre Registrado"
                centro_completo = f"{fila[4]} | {universidad}"
                
                cadena_busqueda = f"{dni_vis} {estudiante_nombre} {centro_completo} {fila[5]}".upper()
                if filtro in cadena_busqueda:
                    # Insertamos respetando las columnas
                    self.tabla.insert("", tk.END, values=(
                        fila[0], dni_vis, estudiante_nombre, centro_completo, fila[5], estado_txt, fila[7], fila[8]
                    ))
        except Exception as e: print("Error cargando carnets:", e)

    def buscar_estudiante_select2(self, event):
        """Filtra el Combobox con temporizador (Debounce) para evitar que se pegue la UI"""
        # Teclas que no deben activar la búsqueda
        teclas_ignoradas = ['Up', 'Down', 'Left', 'Right', 'Return', 'Escape', 'Tab', 'Shift_L', 'Shift_R', 'Caps_Lock']
        if event.keysym in teclas_ignoradas:
            return
            
        texto = self.cb_estudiante.get()
        pos_cursor = self.cb_estudiante.index(tk.INSERT) # Guardamos dónde está escribiendo
        
        resultados = [] # <--- CORRECCIÓN: Inicializamos la variable aquí
        
        # 1. Filtrar la lista
        if texto.strip() == "":
            self.cb_estudiante['values'] = self.lista_estudiantes_completa
        else:
            resultados = [item for item in self.lista_estudiantes_completa if texto.upper() in item.upper()]
            self.cb_estudiante['values'] = resultados
            
        # 2. TRUCO DE ESTABILIDAD WINDOWS: 
        # Al inyectar nuevos 'values', Tkinter a veces borra el texto visible. Lo forzamos a quedarse:
        self.cb_estudiante.set(texto)
        self.cb_estudiante.icursor(pos_cursor)

        # 3. EFECTO SELECT2 WEB (Debouncing):
        # Si el usuario sigue tecleando, cancelamos la orden anterior de abrir la lista
        if hasattr(self, '_timer_busqueda'):
            self.after_cancel(self._timer_busqueda)
        
        # Programamos abrir la lista 150ms DESPUÉS de su última pulsación
        if resultados and texto.strip() != "":
            self._timer_busqueda = self.after(150, self._desplegar_lista_segura)
    def _desplegar_lista_segura(self):
        """Abre la lista nativa en segundo plano sin robar el foco del teclado"""
        try:
            self.cb_estudiante.tk.call('ttk::combobox::Post', self.cb_estudiante)
        except tk.TclError:
            pass # Falla en silencio si el usuario ya cerró la ventana o cambió de vista
    def mostrar_formulario(self):
        if not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        self.form_frame.pack(side="left", fill="y", padx=(0, 15), before=self.table_frame)
        self.btn_mostrar_form.pack_forget()

    def ocultar_formulario(self):
        self.form_frame.pack_forget()
        self.btn_mostrar_form.pack(side="left")

    def filtrar_tabla(self, event):
        self.cargar_datos(self.ent_buscar.get().strip())

    # --- CRUD ---
    def guardar_datos(self):
            if not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
                return
            sel_est = self.cb_estudiante.get().strip()
            sel_cen = self.cb_centro.get().strip()
            carnet = self.ent_carnet.get().strip().upper()

            if not sel_est or not sel_cen or not carnet:
                messagebox.showwarning("Atención", "Todos los campos son obligatorios.")
                return

            id_estudiante = self.dict_estudiantes.get(sel_est)
            id_centro = self.dict_centros.get(sel_cen)

            # --- NUEVA VALIDACIÓN ---
            if id_estudiante is None:
                messagebox.showerror("Error", "Debe seleccionar un estudiante válido de la lista sugerida.")
                self.cb_estudiante.focus()
                return
                
            if id_centro is None:
                messagebox.showerror("Error", "Debe seleccionar una Sede válida.")
                self.cb_centro.focus()
                return

            # --- VALIDACIONES PROACTIVAS ---
            if database.verificar_asignacion_existente(id_estudiante, id_centro, self.edit_id):
                messagebox.showerror("Error de Asignación", "Este estudiante ya tiene un carnet asignado en esta Sede/Centro.")
                return
                
            if database.verificar_carnet_duplicado(id_centro, carnet, self.edit_id):
                messagebox.showerror("Carnet Duplicado", f"El carnet '{carnet}' ya pertenece a otro estudiante en esta Sede.")
                self.ent_carnet.focus()
                return

            try:
                if self.edit_id is None:
                    database.asignar_carnet_centro(id_estudiante, id_centro, carnet)
                    messagebox.showinfo("Éxito", "Carnet asignado correctamente.")
                else:
                    database.actualizar_carnet_centro(self.edit_id, id_centro, carnet)
                    messagebox.showinfo("Éxito", "Carnet actualizado.")

                self.limpiar_formulario()
                self.cargar_datos()
            except Exception as e:
                messagebox.showerror("Error Interno", str(e))
                
    def preparar_edicion(self):
        if not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        sel = self.tabla.selection()
        if not sel: 
            messagebox.showwarning("Atención", "Seleccione un carnet de la tabla."); return
        
        v = self.tabla.item(sel)['values']
        self.edit_id = v[0] # ID EstudianteCentros
        
        self.mostrar_formulario()
        self.btn_cancel.pack(fill="x", pady=2)
        self.btn_save.config(text="ACTUALIZAR CARNET", bg="#f39c12")
        
        # Buscar en el diccionario el texto exacto para seleccionarlo en el combo
        texto_estudiante = next((k for k, val in self.dict_estudiantes.items() if val == v[6]), "")
        texto_centro = next((k for k, val in self.dict_centros.items() if val == v[7]), "")
        
        self.cb_estudiante.set(texto_estudiante)
        self.cb_estudiante.config(state="disabled") # Bloqueamos cambiar de alumno al editar un carnet existente
        
        self.cb_centro.set(texto_centro)
        self.ent_carnet.delete(0, tk.END)
        self.ent_carnet.insert(0, v[4])

    def limpiar_formulario(self):
        self.edit_id = None
        self.cb_estudiante.config(state="normal") # CORRECCIÓN: Volver a "normal" para permitir escribir
        self.cb_estudiante.set("")
        self.cb_centro.set("")
        self.ent_carnet.delete(0, tk.END)
        self.btn_save.config(text="ASIGNAR CARNET", bg="#27ae60")
        self.btn_cancel.pack_forget()