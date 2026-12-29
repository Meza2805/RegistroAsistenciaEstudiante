import re
import tkinter as tk

import database
from views import tema, ui
from views.portada import VentanaAcceso
from views.usuarios_view import ReglasClave, validar_clave

PASOS = [("Cree su cuenta", "Con ella entrará y administrará SPAE"),
         ("Complete sus datos", "Sede, año, asignatura y turno. La pantalla de Inicio lo guía"),
         ("Inscriba a su grupo", "Uno por uno o desde una lista de Excel"),
         ("Pase lista", "Un clic por estudiante")]


class SetupView(VentanaAcceso):
    """Primer arranque: crea el usuario administrador (rol 'Creador')."""

    def __init__(self, parent, on_success):
        """on_success recibe el usuario creado."""
        super().__init__(parent, "SPAE - Configuración Inicial")
        self.on_success = on_success
        self._construir()
        self.mostrar(self.entradas["nombre"])

    def _construir(self):
        pasos = tk.Frame(self.portada, bg=tema.TINTA)
        pasos.pack(anchor="w", pady=(40, 0))
        for i, (titulo, texto) in enumerate(PASOS, 1):
            tk.Label(pasos, text=str(i), width=3, pady=4, bg=tema.PRIMARIO if i == 1 else "#2f3b44", fg="white",
                     font=(tema.FUENTE, 11, "bold")).grid(row=i, column=0, sticky="n", pady=(0, 18))
            celda = tk.Frame(pasos, bg=tema.TINTA)
            celda.grid(row=i, column=1, sticky="nw", padx=(14, 0), pady=(0, 18))
            ui.etiqueta(celda, titulo, fg="white" if i == 1 else "#c8d1d8", font=(tema.FUENTE, 11, "bold")).pack(anchor="w")
            ui.ayuda(celda, texto, fg="#a9b5be", wraplength=tema.px(220)).pack(anchor="w")

        self.encabezado("Bienvenido a SPAE", "Cree la cuenta que lo administrará")
        self.entradas = {}
        for fila in ([("nombre", "Nombre *"), ("apellido", "Apellido")],
                     [("username", "Usuario *"), ("email", "Correo electrónico")],
                     [("password", "Contraseña *"), ("confirma", "Repita la contraseña *")]):
            f = tk.Frame(self.form, bg="white")
            f.pack(fill="x", pady=(0, 12))
            for i, (clave, texto) in enumerate(fila):
                f.columnconfigure(i, weight=1, uniform="c")
                celda = tk.Frame(f, bg="white")
                celda.grid(row=0, column=i, sticky="ew", padx=(7, 0) if i else (0, 7))
                ui.etiqueta(celda, texto).pack(fill="x", pady=(0, 3))
                if clave in ("password", "confirma"):
                    w, ent = ui.clave(celda, width=14)
                else:
                    w = ent = ui.entrada(celda, width=22)
                w.pack(fill="x")
                self.entradas[clave] = ent
        ReglasClave(self.form, self.entradas["password"], self.entradas["confirma"], columnas=2).pack(fill="x")
        self.lbl_error = tk.Label(self.form, bg="white", fg=tema.PELIGRO, font=(tema.FUENTE, 10), anchor="nw", height=2,
                                  justify="left", wraplength=tema.px(420))
        self.lbl_error.pack(fill="x", pady=(8, 4))
        ui.Boton(self.form, "Crear mi cuenta", self.crear_admin, "primario", pady=10,
                 font=(tema.FUENTE, 11, "bold")).pack(fill="x")
        ui.ayuda(self.form, "Anote su contraseña en un lugar seguro: si es el único administrador, no se puede recuperar.",
                 wraplength=tema.px(420)).pack(fill="x", pady=(12, 0))
        self.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Button) else self.crear_admin())

    def crear_admin(self):
        # Las contraseñas no se recortan: los espacios son válidos
        v = {k: (e.get() if k in ("password", "confirma") else e.get().strip()) for k, e in self.entradas.items()}
        error = None
        if not v["nombre"] or not v["username"] or not v["password"]:
            error = "Complete los campos obligatorios (*)."
        elif v["email"] and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v["email"]):
            error = "El correo electrónico no es válido."
        elif v["password"] != v["confirma"]:
            error = "Las contraseñas no coinciden."
        error = error or validar_clave(v["password"])
        if not error and not database.crear_usuario_inicial(v["username"], v["password"], v["email"] or None,
                                                            v["nombre"], v["apellido"] or None):
            error = "No se pudo crear el administrador."
        if error:
            self.lbl_error.config(text=error)
            return
        self.destroy()
        self.on_success(v["username"])
