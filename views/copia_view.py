"""Copia de seguridad: guarda toda la base en otro lugar, sin cerrar el programa."""
import os
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, messagebox

import database
from views import tema, ui

DIAS_AVISO = 30


class CopiaView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        ui.cabecera(self, "Copia de seguridad", "Si esta computadora falla, la copia le devuelve todo su trabajo")
        t = ui.tarjeta(self, padx=26, pady=22)
        t.pack(fill="x", padx=20)
        self.lbl_estado = tk.Label(t, bg="white", font=(tema.FUENTE, 14, "bold"), anchor="w")
        self.lbl_estado.pack(fill="x")
        self.lbl_lugar = ui.ayuda(t, "", font=(tema.FUENTE, 10), wraplength=tema.px(620))
        self.lbl_lugar.pack(fill="x", pady=(2, 16))
        ui.Boton(t, "Guardar una copia ahora", self.copiar, "primario").pack(anchor="w")
        self.lbl_contenido = ui.ayuda(t, "")
        self.lbl_contenido.pack(fill="x", pady=(10, 0))

        n = ui.tarjeta(self, padx=26, pady=18)
        n.pack(fill="x", padx=20, pady=14)
        for titulo, texto in (
                ("Dónde guardarla", "En una memoria USB o en la nube. En esta misma computadora no la protege si el disco falla."),
                ("Cuídela", "Lleva cédulas, teléfonos y notas de sus estudiantes. No la envíe a nadie."),
                ("Cómo recuperarla", "Cierre SPAE y ponga la copia en esta ruta, con este mismo nombre:")):
            ui.etiqueta(n, titulo, font=(tema.FUENTE, 10, "bold")).pack(anchor="w")
            ui.ayuda(n, texto, font=(tema.FUENTE, 10), wraplength=tema.px(620)).pack(anchor="w", pady=(0, 10))
        ruta = ui.entrada(n, font=(tema.FUENTE_MONO, 9))
        ruta.insert(0, os.path.normpath(database.DB_NAME))
        ruta.config(state="readonly", readonlybackground=tema.CAMPO)
        ruta.pack(fill="x")
        self._pintar()

    def _pintar(self):
        ultima = database.ultima_copia()
        dias = (date.today() - ultima[0].date()).days if ultima else None
        vieja = dias is None or dias > DIAS_AVISO
        cuando = "hoy" if dias == 0 else "ayer" if dias == 1 else f"hace {dias} días"
        self.lbl_estado.config(text=f"{'⚠' if vieja else '✔'}  " + (f"Última copia: {cuando}" if ultima else
                                                                    "Todavía no ha guardado ninguna copia"),
                               fg="#8a5a0b" if vieja else tema.EXITO)
        self.lbl_lugar.config(text=f"{ultima[0]:%d/%m/%Y %H:%M} en {ultima[1]}" if ultima else
                              "Es un solo archivo y se guarda en unos segundos.")
        peso = os.path.getsize(database.DB_NAME) / 1024
        self.lbl_contenido.config(text=f"Incluye {len(database.obtener_todos_estudiantes())} estudiantes y "
                                  f"{len(database.obtener_todos_grupos())} grupos, con su asistencia, notas y cuadernos  ·  "
                                  + (f"{peso / 1024:.1f} MB" if peso > 1024 else f"{peso:.0f} KB"))

    def copiar(self):
        ultima = database.ultima_copia()
        carpeta = os.path.dirname(ultima[1]) if ultima and os.path.isdir(os.path.dirname(ultima[1])) else os.path.expanduser("~")
        ruta = filedialog.asksaveasfilename(title="Guardar copia de seguridad", initialdir=carpeta,
                                            initialfile=f"Copia SPAE {datetime.now():%Y-%m-%d}.db", defaultextension=".db",
                                            filetypes=[("Copia de SPAE", "*.db")])
        if not ruta:
            return
        try:
            database.copiar_base(ruta)
        except (OSError, ValueError, database.sqlite3.Error) as e:
            messagebox.showerror("No se pudo guardar la copia", f"Pruebe con otra carpeta.\n\nDetalle: {e}")
            return
        self._pintar()
        ui.avisar(self, "Copia guardada")
