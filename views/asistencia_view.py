import tkinter as tk
from tkinter import messagebox, ttk

import database
from cuaderno import fechas, reporte
from views import tema, ui
from views.pasar_lista import ESTADOS, PasarListaTab
from views.permisos import verificar_permiso


class AsistenciaView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(expand=True, fill="both", padx=20, pady=16)
        self.tab_lista = PasarListaTab(self.notebook, usuario_id)
        self.tab_historial = HistorialTab(self.notebook, usuario_id, self.corregir)
        self.notebook.add(self.tab_lista, text="Pasar lista")
        self.notebook.add(self.tab_historial, text="Historial")
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    def puede_salir(self):
        return self.tab_lista.puede_salir()

    def corregir(self, fecha):
        """Abre en Pasar lista una clase del historial."""
        if self.tab_lista.puede_salir():
            self.notebook.select(0)
            self.tab_lista.abrir(ui.Sesion.grupo, fecha)

    def _on_tab_change(self, _evento):
        if self.notebook.index("current") == 1:
            self.tab_historial.refrescar()
        elif not self.tab_lista.pendiente:
            self.tab_lista.refrescar_grupos()  # Por si se eliminó una clase en el historial


class HistorialTab(tk.Frame):
    """Clases del grupo a la izquierda y la asistencia de la clase elegida a la derecha."""

    def __init__(self, parent, usuario_id, corregir):
        super().__init__(parent, bg="white")
        self.usuario_id = usuario_id
        self._corregir = corregir
        self._clases = {}
        barra = tk.Frame(self, bg="white", padx=16, pady=12)
        barra.pack(fill="x")
        self.grupo = ui.SelectorGrupo(barra, self._grupo_elegido, inactivos=True)
        self.lbl_resumen = tk.Label(barra, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 10))
        self.btn_reporte = ui.Boton(barra, "Reporte en Excel", self.exportar)
        self.btn_reporte.pack(side="right", padx=(14, 0))
        self.lbl_resumen.pack(side="right", padx=(14, 0))
        self.grupo.pack(side="left")

        cuerpo = tk.Frame(self, bg="white")
        cuerpo.pack(expand=True, fill="both", padx=16, pady=(0, 16))
        cuerpo.rowconfigure(1, weight=1)
        cuerpo.columnconfigure((0, 1), weight=1, uniform="h")
        ui.etiqueta(cuerpo, "Clases registradas", font=(tema.FUENTE, 11, "bold")).grid(row=0, column=0, sticky="w",
                                                                                    pady=(0, 8))
        self.sesiones = ui.Tabla(cuerpo, [
            ("fecha", "Fecha", 120, "w"), ("asisten", "Asisten", 80, "center"), ("pct", "%", 45, "center"),
            ("a", "Aus.", 48, "center"), ("t", "Tard.", 48, "center"), ("e", "Exc.", 48, "center"),
            ("j", "Just.", 48, "center")],
            self._elegida, self.corregir, vacio="Este grupo todavía no tiene clases registradas.")
        self.sesiones.grid(row=1, column=0, sticky="nsew", padx=(0, 16))
        self.lbl_detalle = ui.etiqueta(cuerpo, "", font=(tema.FUENTE, 11, "bold"))
        self.lbl_detalle.grid(row=0, column=1, sticky="w", pady=(0, 8))
        self.lbl_usuario = ui.ayuda(cuerpo, "")
        self.lbl_usuario.grid(row=0, column=1, sticky="e", pady=(0, 8))
        self.detalle = ui.Tabla(cuerpo, [("est", "Estudiante", 260, "w"), ("estado", "Asistencia", 100, "w"),
                                         ("obs", "Observación", 160, "w")], vacio="Elija una clase para ver el detalle.")
        for cod, (_, _, fondo) in ESTADOS.items():
            self.detalle.tree.tag_configure(cod, background=fondo)
        self.detalle.grid(row=1, column=1, sticky="nsew")
        pie = tk.Frame(cuerpo, bg="white")
        pie.grid(row=2, column=0, sticky="ew", padx=(0, 16), pady=(12, 0))
        self.btn_corregir = ui.Boton(pie, "Corregir en Pasar lista", self.corregir)
        self.btn_corregir.pack(side="left")
        self.btn_eliminar = ui.Boton(pie, "Eliminar clase", self.eliminar, "peligro")
        self.btn_eliminar.pack(side="right")
        self.refrescar()

    def refrescar(self):
        self.grupo.refrescar()
        self.cargar()

    def _grupo_elegido(self):
        ui.Sesion.grupo = self.grupo.id()
        self.cargar()

    def cargar(self):
        id_g = self.grupo.id()
        filas, asisten_todo, total_todo = [], 0, 0
        self._clases = {}
        for r in database.obtener_historial_grupo(id_g) if id_g else []:
            id_ses, fecha, _, _, usuario, total, pres, aus, tard, exc, just = r
            pres, aus, tard, exc, just = (x or 0 for x in (pres, aus, tard, exc, just))
            asisten = pres + tard  # La tardía cuenta como asistencia, igual que en el Cuaderno Docente
            asisten_todo, total_todo = asisten_todo + asisten, total_todo + total
            self._clases[id_ses] = fecha, usuario
            dia = fechas.DIAS[ui.fecha(fecha).weekday()][:3] if ui.fecha(fecha) else ""
            filas.append((id_ses, (f"{dia} {ui.fecha_corta(fecha)}", f"{asisten} de {total}",
                                   f"{asisten / total * 100:.0f}" if total else "", aus or "", tard or "", exc or "",
                                   just or ""), ""))
        self.sesiones.poner(filas)
        self.btn_reporte.habilitar(bool(filas))
        self.lbl_resumen.config(text="" if not total_todo else f"{len(filas)} "
                                f"{'clase' if len(filas) == 1 else 'clases'}  ·  asistencia "
                                f"{asisten_todo / total_todo * 100:.1f} %")
        if filas and self.sesiones.id() is None:
            self.sesiones.elegir(filas[0][0])

    def _elegida(self, id_ses):
        for b in (self.btn_corregir, self.btn_eliminar):
            b.habilitar(id_ses is not None)
        fecha, usuario = self._clases.get(id_ses, (None, None))
        self.lbl_detalle.config(text=f"Clase del {ui.fecha_corta(fecha)}" if fecha else "")
        self.lbl_usuario.config(text=f"Registrada por {usuario}" if usuario else "")
        self.detalle.poner((d[1], (f"{d[4]}, {d[3]}", ESTADOS[d[5]][0], d[6] or ""), d[5])
                           for d in (database.obtener_detalle_sesion(id_ses) if fecha else []))

    def corregir(self):
        if self.sesiones.id() is not None:
            ui.Sesion.grupo = self.grupo.id()
            self._corregir(self._clases[self.sesiones.id()][0])

    def exportar(self):
        id_g = self.grupo.id()
        if not id_g or not self._clases:
            return
        datos = database.obtener_datos_cuaderno(id_g)
        if not database.obtener_cuaderno(id_g):
            datos["docente"] = None  # El sugerido viene de otro grupo de la sede: puede ser de otro docente
        ui.guardar_excel("Reporte de asistencia", datos.get("codigo_grupo") or datos.get("temporada")
                         or datos.get("carrera_curso"), lambda ruta: reporte.generar(datos, ruta))

    def eliminar(self):
        id_ses = self.sesiones.id()
        if not verificar_permiso(self.usuario_id, "asistencia", "eliminar") or id_ses is None:
            return
        if messagebox.askyesno("Eliminar clase", f"¿Eliminar la asistencia del {ui.fecha_corta(self._clases[id_ses][0])}?\n\n"
                               "Esta acción no se puede deshacer.", icon="warning"):
            database.eliminar_sesion(id_ses)
            self.cargar()
            ui.avisar(self, "Clase eliminada")
