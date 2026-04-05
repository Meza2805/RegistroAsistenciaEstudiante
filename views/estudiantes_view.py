import tkinter as tk
from tkinter import ttk, messagebox
import database
import re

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

        self.btn_toggle = tk.Button(self.header_frame, text="☰", font=("Segoe UI", 12, "bold"),
                                   bg="#2f3640", fg="white", relief="flat", cursor="hand2",
                                   activebackground="#353b48", activeforeground="white",
                                   command=self.toggle_menu)
        self.btn_toggle.pack(side="right", padx=10)

        self.lbl_titulo = tk.Label(self.header_frame, text=" ESTUDIANTES", 
                                  font=("Segoe UI", 9, "bold"), bg="#2f3640", fg="#dcdde1")
        self.lbl_titulo.pack(side="left", padx=10)

        self.menu_options = [
            ("Registro Maestro", "registro", "📝", self.mostrar_registro_maestro),
            ("Asignación de Carnets", "carnets", "🪪", lambda: self.mostrar_proximamente("Asignación de Carnets")),
            ("Historial / Bajas", "historial", "📂", lambda: self.mostrar_proximamente("Historial"))
        ]

        for text, key, icon, command in self.menu_options:
            btn = tk.Button(self.sidebar, text=f"{icon}   {text}", font=("Segoe UI", 10),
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

    def mostrar_proximamente(self, modulo):
        self.limpiar_area()
        self.actualizar_estilo_botones(None) 
        tk.Label(self.work_area, text=f"Módulo: {modulo}\nPróximamente...", 
                 bg="#f5f6fa", fg="#7f8c8d", font=("Segoe UI", 16)).pack(expand=True)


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
                 bg="white", font=("Segoe UI", 14, "bold"), fg="#2c3e50").pack(side="left", padx=30)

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
        
        tk.Label(top_bar_form, text="Datos Personales", bg="white", font=("Segoe UI", 12, "bold"), fg="#34495e").pack(side="left")
        btn_close_panel = tk.Button(top_bar_form, text="✖", fg="#e74c3c", bg="white", font=("Segoe UI", 10, "bold"), 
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

        tk.Label(container, text="Tipo de Documento *", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.cb_tipo_dni = ttk.Combobox(container, values=["Cédula de Identidad", "Partida de Nacimiento"], state="readonly", font=("Segoe UI", 10))
        self.cb_tipo_dni.set("Cédula de Identidad")
        self.cb_tipo_dni.pack(fill="x", pady=(2, 10))
        self.cb_tipo_dni.bind("<<ComboboxSelected>>", self.cambio_tipo_documento)

        tk.Label(container, text="Número de Documento *", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.ent_dni = tk.Entry(container, font=("Segoe UI", 11), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_dni.pack(fill="x", pady=(2, 10), ipady=3)
        self.ent_dni.bind("<KeyRelease>", self.auto_formato_cedula)

        # Fila Nombres
        row_nombres = tk.Frame(container, bg="white")
        row_nombres.pack(fill="x", pady=(2, 10))
        col_pn = tk.Frame(row_nombres, bg="white"); col_pn.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Label(col_pn, text="Primer Nombre *", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.ent_p_nombre = tk.Entry(col_pn, font=("Segoe UI", 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_p_nombre.pack(fill="x", ipady=3)

        col_sn = tk.Frame(row_nombres, bg="white"); col_sn.pack(side="left", fill="x", expand=True)
        tk.Label(col_sn, text="Segundo Nombre", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.ent_s_nombre = tk.Entry(col_sn, font=("Segoe UI", 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_s_nombre.pack(fill="x", ipady=3)

        # Fila Apellidos
        row_apellidos = tk.Frame(container, bg="white")
        row_apellidos.pack(fill="x", pady=(2, 10))
        col_pa = tk.Frame(row_apellidos, bg="white"); col_pa.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Label(col_pa, text="Primer Apellido *", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.ent_p_apellido = tk.Entry(col_pa, font=("Segoe UI", 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_p_apellido.pack(fill="x", ipady=3)

        col_sa = tk.Frame(row_apellidos, bg="white"); col_sa.pack(side="left", fill="x", expand=True)
        tk.Label(col_sa, text="Segundo Apellido", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.ent_s_apellido = tk.Entry(col_sa, font=("Segoe UI", 10), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_s_apellido.pack(fill="x", ipady=3)

        tk.Label(container, text="Teléfono Celular (8 dígitos)", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.ent_tel = tk.Entry(container, font=("Segoe UI", 11), bg="#f1f2f6", relief="flat", highlightthickness=1)
        self.ent_tel.pack(fill="x", pady=(2, 10), ipady=3)
        self.ent_tel.bind("<FocusOut>", self.validar_telefono)

        tk.Label(container, text="Dirección Exacta", bg="white", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.txt_dir = tk.Text(container, font=("Segoe UI", 10), bg="#f1f2f6", relief="flat", height=3)
        self.txt_dir.pack(fill="x", pady=(2, 10))

        # Botones Fijos Abajo
        botones_frame = tk.Frame(self.form_frame, bg="white")
        botones_frame.pack(fill="x", side="bottom", padx=20, pady=15)

        self.btn_save = tk.Button(botones_frame, text="GUARDAR ESTUDIANTE", bg="#27ae60", fg="white", 
                                  font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2", command=self.guardar_datos)
        self.btn_save.pack(fill="x", pady=2)

        self.btn_cancel = tk.Button(botones_frame, text="CANCELAR", bg="#95a5a6", fg="white", 
                                    font=("Segoe UI", 10), relief="flat", cursor="hand2", command=self.limpiar_formulario)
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
                                          font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2", 
                                          command=self.mostrar_formulario)
        self.btn_mostrar_form.pack(side="left")
        self.btn_mostrar_form.pack_forget() # Oculto al inicio

        search_frame = tk.Frame(toolbar, bg="white")
        search_frame.pack(side="right")
        tk.Label(search_frame, text="🔍 Buscar:", bg="white", font=("Segoe UI", 10, "bold")).pack(side="left", padx=5)
        self.ent_buscar = tk.Entry(search_frame, font=("Segoe UI", 11), bg="#f1f2f6", relief="flat", highlightthickness=1, width=30)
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
        tk.Button(actions, text="✏️ EDITAR", bg="#f39c12", fg="white", font=("Segoe UI", 9, "bold"),
                  relief="flat", padx=20, pady=8, command=self.preparar_edicion).pack(side="left", padx=(0, 10))

        self.cargar_datos()

    # --- MÉTODOS DE COMPORTAMIENTO ---
    def mostrar_formulario(self):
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
        try:
            for fila in database.obtener_todos_estudiantes():
                datos = list(fila)
                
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
        dni_visual = self.ent_dni.get().strip().upper()
        tipo = self.cb_tipo_dni.get()
        pn = self.ent_p_nombre.get().strip().upper()
        sn = self.ent_s_nombre.get().strip().upper()
        pa = self.ent_p_apellido.get().strip().upper()
        sa = self.ent_s_apellido.get().strip().upper()
        tel = self.ent_tel.get().strip()
        dir = self.txt_dir.get("1.0", tk.END).strip().upper()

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
                database.insertar_estudiante(dni_bd, nombres_completos, apellidos_completos, "", dir, tel, self.usuario_id)
                messagebox.showinfo("Éxito", "Estudiante registrado.")
            else:
                database.actualizar_estudiante(self.edit_id, dni_bd, nombres_completos, apellidos_completos, dir, tel, self.usuario_id)
                messagebox.showinfo("Éxito", "Datos actualizados.")
            self.limpiar_formulario()
            self.cargar_datos()
        except Exception as e:
            if "UNIQUE constraint failed" in str(e): messagebox.showerror("Duplicado", "Este DNI ya existe.")
            else: messagebox.showerror("Error", str(e))

    def preparar_edicion(self):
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
        self.btn_save.config(text="ACTUALIZAR ESTUDIANTE", bg="#f39c12")
        self.btn_cancel.pack(fill="x", pady=2)

    def limpiar_formulario(self, reset_id=True):
        if reset_id: self.edit_id = None
        self.cb_tipo_dni.set("Cédula de Identidad")
        self.ent_dni.delete(0, tk.END)
        self.ent_p_nombre.delete(0, tk.END); self.ent_s_nombre.delete(0, tk.END)
        self.ent_p_apellido.delete(0, tk.END); self.ent_s_apellido.delete(0, tk.END)
        self.ent_tel.delete(0, tk.END); self.txt_dir.delete("1.0", tk.END)
        self.btn_save.config(text="GUARDAR ESTUDIANTE", bg="#27ae60")
        self.btn_cancel.pack_forget()