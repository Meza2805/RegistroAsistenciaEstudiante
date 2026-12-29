import tkinter as tk
from tkinter import ttk, messagebox
import database
from views.permisos import verificar_permiso
from views import tema
from views.pasar_lista import PasarListaTab


# Colores por estado de asistencia
ESTADO_CONFIG = {
    "P": {"label": "Presente",    "color": "#27ae60", "fg": "white",   "short": "P"},
    "A": {"label": "Ausente",     "color": "#e74c3c", "fg": "white",   "short": "A"},
    "T": {"label": "Tardía",      "color": "#f39c12", "fg": "white",   "short": "T"},
    "E": {"label": "Excusa",      "color": "#8e44ad", "fg": "white",   "short": "E"},
    "J": {"label": "Justificada", "color": "#2980b9", "fg": "white",   "short": "J"},
}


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

        self.tab_lista    = PasarListaTab(self.notebook, self.usuario_id)
        self.tab_historial = tk.Frame(self.notebook, bg="white")

        self.notebook.add(self.tab_lista,    text="  ✏  Pasar Lista  ")
        self.notebook.add(self.tab_historial, text="  📊  Historial  ")

        self._build_tab_historial()

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    def puede_salir(self):
        return self.tab_lista.puede_salir()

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
        elif not self.tab_lista.pendiente:
            self.tab_lista.refrescar_grupos()  # Por si se eliminó una clase en el historial
