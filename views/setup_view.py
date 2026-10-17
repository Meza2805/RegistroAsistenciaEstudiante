import tkinter as tk
from tkinter import messagebox
import re
import sys
import database
from views.usuarios_view import UsuariosView
from views import tema


class SetupView(tk.Toplevel):
    """Primer arranque: crea el usuario administrador (rol 'Creador')."""
    def __init__(self, parent, on_success):
        super().__init__(parent)
        self.on_success = on_success
        self.title("SPAE - Configuración Inicial")

        width, height = 420, 640
        x = (self.winfo_screenwidth() // 2) - (width // 2)
        y = (self.winfo_screenheight() // 2) - (height // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.resizable(False, False)
        self.configure(bg="white")

        self.protocol("WM_DELETE_WINDOW", self.salir_sistema)
        self.focus_force()
        self.grab_set()

        self.setup_ui()

    def setup_ui(self):
        tk.Label(self, text="🛠️", font=(tema.FUENTE, 40), bg="white").pack(pady=(25, 5))
        tk.Label(self, text="Configuración Inicial", font=(tema.FUENTE, 16, "bold"),
                 bg="white", fg="#2c3e50").pack()
        tk.Label(self, text="Cree la cuenta de administrador del sistema",
                 font=(tema.FUENTE, 10), bg="white", fg="#7f8c8d").pack(pady=(0, 15))

        form = tk.Frame(self, bg="white", padx=40)
        form.pack(fill="x")

        self.entradas = {}
        campos = [
            ("nombre",    "Nombre *",                 ""),
            ("apellido",  "Apellido",                 ""),
            ("email",     "Correo electrónico",       ""),
            ("username",  "Usuario *",                ""),
            ("password",  "Contraseña *",             "●"),
            ("confirma",  "Confirmar contraseña *",   "●"),
        ]
        for key, texto, show in campos:
            tk.Label(form, text=texto, bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
            ent = tk.Entry(form, font=(tema.FUENTE, 11), relief="flat", bg="#f1f2f6",
                           highlightthickness=1, show=show)
            ent.config(highlightbackground="#f1f2f6", highlightcolor="#3498db")
            ent.pack(fill="x", pady=(3, 10), ipady=4)
            self.entradas[key] = ent

        tk.Label(form, text="Mín. 8 caracteres, con mayúscula, minúscula, número y carácter especial.",
                 bg="white", fg="#95a5a6", font=(tema.FUENTE, 8), wraplength=340,
                 justify="left").pack(anchor="w")

        tk.Button(self, text="CREAR ADMINISTRADOR", bg="#27ae60", fg="white",
                  font=(tema.FUENTE, 11, "bold"), relief="flat", cursor="hand2",
                  command=self.crear_admin).pack(fill="x", padx=40, pady=(15, 5), ipady=8)
        tk.Button(self, text="SALIR DEL SISTEMA", bg="white", fg="#95a5a6",
                  font=(tema.FUENTE, 9), relief="flat", cursor="hand2",
                  activebackground="white", activeforeground="#c0392b",
                  command=self.salir_sistema).pack(fill="x", padx=40)

        self.entradas["nombre"].focus()
        self.bind('<Return>', lambda e: self.crear_admin())

    def salir_sistema(self):
        self.master.destroy()
        sys.exit()

    def crear_admin(self):
        # Las contraseñas no se recortan: los espacios son válidos
        v = {k: (e.get() if k in ("password", "confirma") else e.get().strip())
             for k, e in self.entradas.items()}

        if not v["nombre"] or not v["username"] or not v["password"]:
            messagebox.showwarning("Atención", "Complete los campos obligatorios (*).", parent=self)
            return
        if v["email"] and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v["email"]):
            messagebox.showwarning("Atención", "El correo electrónico no es válido.", parent=self)
            return
        if v["password"] != v["confirma"]:
            messagebox.showwarning("Atención", "Las contraseñas no coinciden.", parent=self)
            return
        error = UsuariosView._validar_password(v["password"])
        if error:
            messagebox.showwarning("Contraseña débil", error, parent=self)
            return

        id_u = database.crear_usuario_inicial(v["username"], v["password"], v["email"] or None,
                                              v["nombre"], v["apellido"] or None)
        if not id_u:
            messagebox.showerror("Error", "No se pudo crear el administrador.", parent=self)
            return

        messagebox.showinfo("Listo", f"Administrador '{v['username']}' creado.\nYa puede iniciar sesión.",
                            parent=self)
        self.destroy()
        self.on_success()
