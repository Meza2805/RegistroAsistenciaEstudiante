import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, date
import database
from views.permisos import verificar_permiso
from views import tema


# Colores por estado de asistencia
ESTADO_CONFIG = {
    "P": {"label": "Presente",    "color": "#27ae60", "fg": "white",   "short": "P"},
    "A": {"label": "Ausente",     "color": "#e74c3c", "fg": "white",   "short": "A"},
    "T": {"label": "Tardía",      "color": "#f39c12", "fg": "white",   "short": "T"},
    "E": {"label": "Excusa",      "color": "#8e44ad", "fg": "white",   "short": "E"},
    "J": {"label": "Justificada", "color": "#2980b9", "fg": "white",   "short": "J"},
}
ESTADOS = list(ESTADO_CONFIG.keys())


# =============================================================================
# VISTA PRINCIPAL
# =============================================================================

class AsistenciaView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="#f1f2f6")
        self.usuario_id = usuario_id
        self.setup_ui()

    def setup_ui(self):
        # Header
        header = tk.Frame(self, bg="#1e272e", height=55)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="📋  Control de Asistencia",
                 bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 14, "bold")).pack(side="left", padx=25, pady=12)

        # Notebook
        style = ttk.Style()
        style.configure("Asist.TNotebook", background="#f1f2f6", borderwidth=0)
        style.configure("Asist.TNotebook.Tab", font=(tema.FUENTE, 10, "bold"),
                        padding=[18, 8], background="#dfe6e9", foreground="#636e72")
        style.map("Asist.TNotebook.Tab",
                  background=[("selected", "#ffffff")],
                  foreground=[("selected", "#2d3436")])

        self.notebook = ttk.Notebook(self, style="Asist.TNotebook")
        self.notebook.pack(expand=True, fill="both", padx=15, pady=15)

        self.tab_lista    = tk.Frame(self.notebook, bg="white")
        self.tab_historial = tk.Frame(self.notebook, bg="white")

        self.notebook.add(self.tab_lista,    text="  ✏  Pasar Lista  ")
        self.notebook.add(self.tab_historial, text="  📊  Historial  ")

        self._build_tab_lista()
        self._build_tab_historial()

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    # =========================================================================
    # TAB 1 — PASAR LISTA
    # =========================================================================

    def _build_tab_lista(self):
        f = self.tab_lista

        # --- Panel de selección (arriba) ---
        sel = tk.Frame(f, bg="#f8f9fa", pady=14, padx=20)
        sel.pack(fill="x")

        # Grupo
        tk.Label(sel, text="Grupo:", bg="#f8f9fa",
                 font=(tema.FUENTE, 10, "bold")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.var_grupo_lista = tk.StringVar()
        self.cmb_grupo_lista = ttk.Combobox(sel, textvariable=self.var_grupo_lista,
                                             state="readonly", width=52,
                                             font=(tema.FUENTE, 10))
        self.cmb_grupo_lista.grid(row=0, column=1, padx=(0, 15))
        self.cmb_grupo_lista.bind("<<ComboboxSelected>>", lambda e: self._verificar_sesion())

        # Fecha
        tk.Label(sel, text="Fecha:", bg="#f8f9fa",
                 font=(tema.FUENTE, 10, "bold")).grid(row=0, column=2, sticky="w", padx=(0, 8))
        self.var_fecha = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        ent_fecha = tk.Entry(sel, textvariable=self.var_fecha,
                             font=(tema.FUENTE, 10), width=13, relief="flat",
                             bg="white", highlightthickness=1,
                             highlightbackground="#dfe6e9")
        ent_fecha.grid(row=0, column=3, padx=(0, 10), ipady=4)

        tk.Button(sel, text="🔍 Cargar",
                  bg="#2980b9", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", cursor="hand2", padx=12, pady=4,
                  command=self._cargar_lista).grid(row=0, column=4, padx=(0, 8))

        tk.Button(sel, text="⟳",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", cursor="hand2", padx=8, pady=4,
                  command=self._refrescar_grupos_lista).grid(row=0, column=5)

        # Leyenda de estados
        leyenda = tk.Frame(f, bg="white", pady=8)
        leyenda.pack(fill="x", padx=20)
        tk.Label(leyenda, text="Estados:", bg="white",
                 font=(tema.FUENTE, 9, "bold")).pack(side="left", padx=(0, 10))
        for cod, cfg in ESTADO_CONFIG.items():
            tk.Label(leyenda, text=f" {cfg['short']} = {cfg['label']} ",
                     bg=cfg["color"], fg=cfg["fg"],
                     font=(tema.FUENTE, 8, "bold"),
                     relief="flat", padx=6, pady=2).pack(side="left", padx=3)

        # Banner de estado sesión
        self.lbl_banner = tk.Label(f, text="", bg="white",
                                    font=(tema.FUENTE, 9, "italic"), fg="#636e72")
        self.lbl_banner.pack(fill="x", padx=20)

        # Acciones rápidas
        acc = tk.Frame(f, bg="white", pady=6)
        acc.pack(fill="x", padx=20)
        tk.Label(acc, text="Marcar todos:", bg="white",
                 font=(tema.FUENTE, 9)).pack(side="left", padx=(0, 8))
        for cod, cfg in ESTADO_CONFIG.items():
            tk.Button(acc, text=cfg["label"],
                      bg=cfg["color"], fg=cfg["fg"],
                      font=(tema.FUENTE, 8, "bold"),
                      relief="flat", cursor="hand2", padx=10, pady=3,
                      command=lambda c=cod: self._marcar_todos(c)).pack(side="left", padx=3)

        # Tabla de lista
        cols = ("N°", "DNI", "Nombres", "Apellidos", "Estado", "Observación")
        self.tree_lista = ttk.Treeview(f, columns=cols, show="headings",
                                        selectmode="browse", height=16)
        anchos = [40, 90, 180, 180, 100, 200]
        for col, w in zip(cols, anchos):
            self.tree_lista.heading(col, text=col, anchor="w")
            self.tree_lista.column(col, width=w, anchor="w")

        # Tags de color por estado (colores sólidos, Tkinter no soporta alpha)
        tag_colors = {
            "P": "#d5f5e3",  # verde claro
            "A": "#fadbd8",  # rojo claro
            "T": "#fdebd0",  # naranja claro
            "E": "#e8daef",  # morado claro
            "J": "#d6eaf8",  # azul claro
        }
        for cod in ESTADO_CONFIG:
            self.tree_lista.tag_configure(cod, background=tag_colors[cod],
                                          foreground="#2d3436")
        self.tree_lista.tag_configure("par", background="#f8f9fa")

        sc = ttk.Scrollbar(f, orient="vertical", command=self.tree_lista.yview)
        self.tree_lista.configure(yscrollcommand=sc.set)
        self.tree_lista.pack(side="left", fill="both", expand=True,
                              padx=(20, 0), pady=(0, 10))
        sc.pack(side="left", fill="y", pady=(0, 10), padx=(0, 5))

        # Doble clic → cambiar estado
        self.tree_lista.bind("<Double-1>", self._ciclar_estado)
        self.tree_lista.bind("<Return>",   self._ciclar_estado)

        # Botón guardar
        self.btn_guardar = tk.Button(f, text="💾  Guardar Asistencia",
                                      bg="#27ae60", fg="white",
                                      font=(tema.FUENTE, 11, "bold"),
                                      relief="flat", cursor="hand2",
                                      padx=20, pady=9,
                                      command=self._guardar_asistencia,
                                      state="disabled")
        self.btn_guardar.pack(pady=(0, 12))

        # Estado interno
        self._lista_estudiantes = []   # [(id_est, dni, nom, ape)]
        self._estados_lista     = {}   # {id_est: estado_cod}
        self._id_sesion_actual  = None
        self._modo_edicion      = False

        self._refrescar_grupos_lista()

    def _refrescar_grupos_lista(self):
        grupos = database.obtener_todos_grupos()
        self._mapa_grupos_lista = {}
        opciones = []
        for row in grupos:
            if not row[9]:  # solo activos
                continue
            id_g = row[0]
            label = database.etiqueta_grupo(row)
            opciones.append(label)
            self._mapa_grupos_lista[label] = id_g
        self.cmb_grupo_lista["values"] = opciones
        if opciones and self.var_grupo_lista.get() not in self._mapa_grupos_lista:
            self.cmb_grupo_lista.current(0)

    def _grupo_id_lista(self):
        return self._mapa_grupos_lista.get(self.var_grupo_lista.get())

    def _verificar_sesion(self):
        """Al cambiar el grupo, limpia la lista."""
        self.tree_lista.delete(*self.tree_lista.get_children())
        self._lista_estudiantes = []
        self._estados_lista = {}
        self._id_sesion_actual = None
        self.lbl_banner.config(text="")
        self.btn_guardar.config(state="disabled")

    def _cargar_lista(self):
        id_g  = self._grupo_id_lista()
        fecha = self.var_fecha.get().strip()

        if not id_g:
            messagebox.showwarning("Atención", "Seleccione un grupo.")
            return
        if not self._validar_fecha(fecha):
            messagebox.showerror("Fecha inválida",
                                 "Formato de fecha incorrecto. Use AAAA-MM-DD.")
            return

        # ¿Ya existe sesión?
        sesion = database.obtener_sesion(id_g, fecha)
        self._id_sesion_actual = None
        self._modo_edicion     = False

        # r: id_ins, id_est, dni, nom, ape, tel, f_ins, estado
        inscritos = database.obtener_estudiantes_de_grupo(id_g)
        activos   = [(r[1], r[2], r[3], r[4]) for r in inscritos if r[7]]  # solo estado=1

        # d: id_detalle, id_est, dni, nom, ape, estado_asistencia, observacion
        detalle = database.obtener_detalle_sesion(sesion[0]) if sesion else []

        # En una sesión existente se muestran también los estudiantes registrados ese día,
        # aunque después hayan sido dados de baja del grupo
        lista = {d[1]: (d[1], d[2], d[3], d[4]) for d in detalle}
        for est in activos:
            lista.setdefault(est[0], est)

        if not lista:
            messagebox.showinfo("Sin estudiantes",
                                "Este grupo no tiene estudiantes inscritos activos.")
            return

        self._lista_estudiantes = sorted(lista.values(), key=lambda e: (e[3], e[2]))  # apellidos, nombres
        det_map = {d[1]: d[5] for d in detalle}  # {id_est: estado}

        if sesion:
            # Modo edición — cargar estados existentes
            self._id_sesion_actual = sesion[0]
            self._modo_edicion     = True
            self._estados_lista = {e[0]: det_map.get(e[0], "A") for e in self._lista_estudiantes}
            self.lbl_banner.config(
                text=f"⚠  Ya existe una sesión registrada el {fecha}. Puede corregir y volver a guardar.",
                fg="#e67e22")
        else:
            # Modo nuevo — todos Ausente por defecto
            self._estados_lista = {e[0]: "A" for e in self._lista_estudiantes}
            self.lbl_banner.config(
                text=f"✅  Nueva sesión para el {fecha}. Marque la asistencia y guarde.",
                fg="#27ae60")

        self._renderizar_lista()
        self.btn_guardar.config(state="normal")

    def _renderizar_lista(self):
        self.tree_lista.delete(*self.tree_lista.get_children())
        for i, (id_est, dni, nom, ape) in enumerate(self._lista_estudiantes):
            estado = self._estados_lista.get(id_est, "A")
            cfg    = ESTADO_CONFIG[estado]
            self.tree_lista.insert("", "end", iid=str(id_est),
                values=(i + 1, dni, nom, ape, cfg["label"], ""),
                tags=(estado,))

    def _ciclar_estado(self, event=None):
        """Doble clic o Enter → cicla al siguiente estado."""
        sel = self.tree_lista.selection()
        if not sel:
            return
        id_est = int(sel[0])
        actual = self._estados_lista.get(id_est, "A")
        idx    = ESTADOS.index(actual)
        nuevo  = ESTADOS[(idx + 1) % len(ESTADOS)]
        self._estados_lista[id_est] = nuevo
        cfg = ESTADO_CONFIG[nuevo]
        self.tree_lista.item(str(id_est),
                              values=self.tree_lista.item(str(id_est))["values"][:4]
                              + (cfg["label"], ""),
                              tags=(nuevo,))

    def _marcar_todos(self, estado):
        for id_est, _, _, _ in self._lista_estudiantes:
            self._estados_lista[id_est] = estado
        self._renderizar_lista()

    def _guardar_asistencia(self):
        if not verificar_permiso(self.usuario_id, "asistencia", "editar"):
            return
        id_g  = self._grupo_id_lista()
        fecha = self.var_fecha.get().strip()

        if not self._lista_estudiantes:
            return

        registros = [(id_est, self._estados_lista.get(id_est, "A"), "")
                     for id_est, *_ in self._lista_estudiantes]

        if self._modo_edicion and self._id_sesion_actual:
            # Solo actualizar detalles
            try:
                database.guardar_detalle_asistencia(self._id_sesion_actual, registros)
            except database.sqlite3.Error as e:
                messagebox.showerror("Error", f"No se guardó ningún cambio.\n\nDetalle: {e}")
                return
            messagebox.showinfo("Guardado", "Asistencia actualizada correctamente.")
        else:
            # Crear sesión nueva (sesión + detalle en una sola transacción)
            try:
                id_sesion = database.registrar_asistencia(id_g, fecha, "", self.usuario_id, registros)
            except database.sqlite3.Error as e:
                messagebox.showerror("Error", f"No se guardó la asistencia.\n\nDetalle: {e}")
                return
            if not id_sesion:
                messagebox.showerror("Error",
                    "Ya existe una sesión para este grupo y fecha.\nCargue primero para editar.")
                return
            self._id_sesion_actual = id_sesion
            self._modo_edicion     = True
            self.lbl_banner.config(
                text=f"✅  Asistencia guardada el {fecha}.",
                fg="#27ae60")
            messagebox.showinfo("Guardado", "Asistencia registrada correctamente.")

        # Resumen rápido
        totales = {}
        for _, estado, _ in registros:
            totales[estado] = totales.get(estado, 0) + 1
        resumen = "  |  ".join(
            f"{ESTADO_CONFIG[k]['label']}: {v}" for k, v in totales.items())
        self.lbl_banner.config(text=f"✅  {fecha}  —  {resumen}", fg="#27ae60")

    @staticmethod
    def _validar_fecha(fecha):
        try:
            datetime.strptime(fecha, "%Y-%m-%d")
            return True
        except ValueError:
            return False

    # =========================================================================
    # TAB 2 — HISTORIAL
    # =========================================================================

    def _build_tab_historial(self):
        f = self.tab_historial

        # Panel filtros
        filtros = tk.Frame(f, bg="#f8f9fa", pady=12, padx=20)
        filtros.pack(fill="x")

        tk.Label(filtros, text="Grupo:", bg="#f8f9fa",
                 font=(tema.FUENTE, 10, "bold")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.var_grupo_hist = tk.StringVar()
        self.cmb_grupo_hist = ttk.Combobox(filtros, textvariable=self.var_grupo_hist,
                                            state="readonly", width=52,
                                            font=(tema.FUENTE, 10))
        self.cmb_grupo_hist.grid(row=0, column=1, padx=(0, 15))

        tk.Button(filtros, text="📊 Ver Historial",
                  bg="#2980b9", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", cursor="hand2", padx=12, pady=4,
                  command=self._cargar_historial).grid(row=0, column=2, padx=(0, 8))

        tk.Button(filtros, text="⟳",
                  bg="#636e72", fg="white", font=(tema.FUENTE, 9, "bold"),
                  relief="flat", cursor="hand2", padx=8, pady=4,
                  command=self._refrescar_grupos_hist).grid(row=0, column=3)

        sep = tk.Frame(f, bg="#dfe6e9", height=1)
        sep.pack(fill="x")

        # Panel dividido: sesiones arriba, detalle abajo
        paned = tk.PanedWindow(f, orient="vertical", bg="#f1f2f6",
                                sashwidth=6, sashrelief="flat")
        paned.pack(expand=True, fill="both", padx=10, pady=10)

        # --- Panel superior: lista de sesiones ---
        top = tk.Frame(paned, bg="white")
        paned.add(top, height=220)

        tk.Label(top, text="📅  Sesiones Registradas",
                 bg="#2d3436", fg="white",
                 font=(tema.FUENTE, 10, "bold")).pack(fill="x", ipady=6)

        cols_s = ("ID", "Fecha", "Total", "Presentes", "Ausentes",
                  "Tardías", "Excusas", "Justificadas", "% Asistencia", "Registrado por")
        self.tree_sesiones = ttk.Treeview(top, columns=cols_s, show="headings",
                                           selectmode="browse", height=8)
        anchos_s = [45, 100, 60, 80, 80, 70, 70, 90, 100, 130]
        for col, w in zip(cols_s, anchos_s):
            self.tree_sesiones.heading(col, text=col, anchor="w")
            self.tree_sesiones.column(col, width=w, anchor="w")

        self.tree_sesiones.tag_configure("par", background="#f8f9fa")

        sc_s = ttk.Scrollbar(top, orient="vertical", command=self.tree_sesiones.yview)
        self.tree_sesiones.configure(yscrollcommand=sc_s.set)
        self.tree_sesiones.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sc_s.pack(side="left", fill="y", pady=8)

        self.tree_sesiones.bind("<<TreeviewSelect>>", self._ver_detalle_sesion)

        # Botón eliminar sesión
        tk.Button(top, text="🗑  Eliminar sesión seleccionada",
                  bg="#e74c3c", fg="white", font=(tema.FUENTE, 9),
                  relief="flat", cursor="hand2", padx=10, pady=4,
                  command=self._eliminar_sesion).pack(pady=(0, 6))

        # --- Panel inferior: detalle de sesión ---
        bot = tk.Frame(paned, bg="white")
        paned.add(bot)

        self.lbl_detalle_titulo = tk.Label(bot, text="🎓  Detalle de Sesión",
                                            bg="#636e72", fg="white",
                                            font=(tema.FUENTE, 10, "bold"))
        self.lbl_detalle_titulo.pack(fill="x", ipady=6)

        cols_d = ("DNI", "Nombres", "Apellidos", "Estado", "Observación")
        self.tree_detalle = ttk.Treeview(bot, columns=cols_d, show="headings",
                                          selectmode="none", height=8)
        anchos_d = [90, 200, 200, 110, 250]
        for col, w in zip(cols_d, anchos_d):
            self.tree_detalle.heading(col, text=col, anchor="w")
            self.tree_detalle.column(col, width=w, anchor="w")

        tag_colors_d = {
            "P": "#d5f5e3", "A": "#fadbd8", "T": "#fdebd0",
            "E": "#e8daef", "J": "#d6eaf8",
        }
        for cod in ESTADO_CONFIG:
            self.tree_detalle.tag_configure(cod, background=tag_colors_d[cod])

        sc_d = ttk.Scrollbar(bot, orient="vertical", command=self.tree_detalle.yview)
        self.tree_detalle.configure(yscrollcommand=sc_d.set)
        self.tree_detalle.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sc_d.pack(side="left", fill="y", pady=8)

        self._refrescar_grupos_hist()

    def _refrescar_grupos_hist(self):
        grupos = database.obtener_todos_grupos()
        self._mapa_grupos_hist = {}
        opciones = []
        for row in grupos:
            id_g  = row[0]
            label = database.etiqueta_grupo(row)
            opciones.append(label)
            self._mapa_grupos_hist[label] = id_g
        self.cmb_grupo_hist["values"] = opciones
        if opciones and self.var_grupo_hist.get() not in self._mapa_grupos_hist:
            self.cmb_grupo_hist.current(0)

    def _cargar_historial(self):
        id_g = self._mapa_grupos_hist.get(self.var_grupo_hist.get())
        if not id_g:
            messagebox.showwarning("Atención", "Seleccione un grupo.")
            return

        sesiones = database.obtener_historial_grupo(id_g)
        self.tree_sesiones.delete(*self.tree_sesiones.get_children())
        self.tree_detalle.delete(*self.tree_detalle.get_children())

        for i, row in enumerate(sesiones):
            id_ses, fecha, obs, f_crea, usr, total, pres, aus, tard, exc, just = row
            pct = round((pres / total * 100), 1) if total else 0
            tag = "par" if i % 2 else ""
            self.tree_sesiones.insert("", "end", iid=str(id_ses),
                values=(id_ses, fecha, total, pres, aus, tard, exc, just,
                        f"{pct}%", usr or "-"),
                tags=(tag,))

    def _ver_detalle_sesion(self, event=None):
        sel = self.tree_sesiones.selection()
        if not sel:
            return
        id_ses = int(sel[0])
        fecha  = self.tree_sesiones.item(str(id_ses))["values"][1]
        self.lbl_detalle_titulo.config(
            text=f"🎓  Detalle de Sesión  —  {fecha}")

        detalle = database.obtener_detalle_sesion(id_ses)
        self.tree_detalle.delete(*self.tree_detalle.get_children())
        for row in detalle:
            _, id_est, dni, nom, ape, estado, obs = row
            cfg = ESTADO_CONFIG.get(estado, ESTADO_CONFIG["A"])
            self.tree_detalle.insert("", "end",
                values=(dni, nom, ape, cfg["label"], obs or ""),
                tags=(estado,))

    def _eliminar_sesion(self):
        if not verificar_permiso(self.usuario_id, "asistencia", "eliminar"):
            return
        sel = self.tree_sesiones.selection()
        if not sel:
            messagebox.showwarning("Atención", "Seleccione una sesión para eliminar.")
            return
        id_ses = int(sel[0])
        fecha  = self.tree_sesiones.item(str(id_ses))["values"][1]
        if messagebox.askyesno("Confirmar eliminación",
                               f"¿Eliminar la sesión del {fecha}?\n"
                               "Esta acción no se puede deshacer.",
                               icon="warning"):
            database.eliminar_sesion(id_ses)
            self._cargar_historial()
            self.tree_detalle.delete(*self.tree_detalle.get_children())
            self.lbl_detalle_titulo.config(text="🎓  Detalle de Sesión")

    def _on_tab_change(self, event):
        tab = self.notebook.index(self.notebook.select())
        if tab == 1:
            self._refrescar_grupos_hist()
