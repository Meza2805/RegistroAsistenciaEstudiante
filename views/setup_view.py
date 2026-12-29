import re
import sys
import tkinter as tk

import database
from views import tema, ui
from views.login_view import centrar, portada
from views.usuarios_view import REQUISITOS, UsuariosView


class SetupView(tk.Toplevel):
    """Primer arranque: crea el usuario administrador (rol 'Creador')."""

    def __init__(self, parent, on_success):
        super().__init__(parent)
        self.on_success = on_success
        self.title("SPAE - Configuración Inicial")
        self.resizable(False, False)
        self.configure(bg="white")
        self.protocol("WM_DELETE_WINDOW", self.salir_sistema)
        self._construir()
        centrar(self, 460)
        self.focus_force()
        self.grab_set()
        self.entradas["nombre"].focus()

    def _construir(self):
        portada(self, "Bienvenido. Cree su cuenta de administrador para empezar.")
        form = tk.Frame(self, bg="white", padx=40, pady=20)
        form.pack(fill="both", expand=True)
        self.entradas = {}
        for fila in ([("nombre", "Nombre *"), ("apellido", "Apellido")], [("email", "Correo electrónico")],
                     [("username", "Usuario *")], [("password", "Contraseña *"), ("confirma", "Repita la contraseña *")]):
            f = tk.Frame(form, bg="white")
            f.pack(fill="x", pady=(0, 11))
            for i, (clave, texto) in enumerate(fila):
                celda = tk.Frame(f, bg="white")
                celda.pack(side="left", expand=True, fill="x", padx=(12 if i else 0, 0))
                ui.etiqueta(celda, texto).pack(fill="x", pady=(0, 3))
                w = ent = ui.entrada(celda, width=18)
                if clave in ("password", "confirma"):
                    ent.destroy()
                    w, ent = ui.clave(celda, width=12)
                w.pack(fill="x")
                self.entradas[clave] = ent
        ui.ayuda(form, REQUISITOS, wraplength=400).pack(fill="x")
        self.lbl_error = tk.Label(form, bg="white", fg=tema.PELIGRO, font=(tema.FUENTE, 10), anchor="w")
        self.lbl_error.pack(fill="x", pady=(8, 6))
        ui.Boton(form, "Crear administrador", self.crear_admin, "exito", pady=10,
                 font=(tema.FUENTE, 11, "bold")).pack(fill="x")
        tk.Button(form, text="Salir", bg="white", fg=tema.GRIS, activebackground="white", relief="flat", bd=0,
                  font=(tema.FUENTE, 10), cursor="hand2", command=self.salir_sistema).pack(pady=(10, 0))
        self.bind("<Return>", lambda e: self.crear_admin())

    def salir_sistema(self):
        self.master.destroy()
        sys.exit()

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
        error = error or UsuariosView._validar_password(v["password"])
        if not error and not database.crear_usuario_inicial(v["username"], v["password"], v["email"] or None,
                                                            v["nombre"], v["apellido"] or None):
            error = "No se pudo crear el administrador."
        if error:
            self.lbl_error.config(text=error)
            return
        self.destroy()
        self.on_success()
