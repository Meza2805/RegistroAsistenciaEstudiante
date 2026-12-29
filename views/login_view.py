import os
import sys
import tkinter as tk
from tkinter import messagebox

import database
from views import tema, ui
from views.usuarios_view import REQUISITOS, UsuariosView


def portada(ventana, texto):
    """Franja con el logo, común al acceso y a la configuración inicial."""
    f = tk.Frame(ventana, bg=tema.TINTA, padx=40, pady=22)
    f.pack(fill="x")
    try:
        ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "asistencia.png")
        img = tk.PhotoImage(master=ventana, file=ruta)
        ventana._logo = img.subsample(max(1, round(img.height() / 72)))
        tk.Label(f, image=ventana._logo, bg=tema.TINTA).pack()
    except tk.TclError:
        pass  # Sin logo la ventana sigue siendo útil
    tk.Label(f, text="SPAE", bg=tema.TINTA, fg="white", font=(tema.FUENTE, 20, "bold")).pack(pady=(6, 0))
    tk.Label(f, text=texto, bg=tema.TINTA, fg="#c8d1d8", font=(tema.FUENTE, 10)).pack()


def centrar(ventana, ancho=400):
    """El alto se ajusta al contenido y a la escala de la pantalla."""
    ventana.update_idletasks()
    w, h = max(ancho, ventana.winfo_reqwidth()), ventana.winfo_reqheight()
    ventana.geometry(f"{w}x{h}+{(ventana.winfo_screenwidth() - w) // 2}+"
                     f"{max(0, (ventana.winfo_screenheight() - h) // 2 - 30)}")


class LoginView(tk.Toplevel):
    def __init__(self, parent, on_success):
        super().__init__(parent)
        self.on_success = on_success
        self.title("SPAE - Inicio de Sesión")
        self.resizable(False, False)
        self.configure(bg="white")
        self.protocol("WM_DELETE_WINDOW", self.salir_sistema)
        self._construir()
        centrar(self)
        self.focus_force()
        self.grab_set()
        self.ent_user.focus()

    def _construir(self):
        portada(self, "Sistema Profesional de Asistencia Estudiantil")
        form = tk.Frame(self, bg="white", padx=40, pady=24)
        form.pack(fill="both", expand=True)
        ui.etiqueta(form, "Usuario").pack(fill="x", pady=(0, 3))
        self.ent_user = ui.entrada(form)
        self.ent_user.pack(fill="x", pady=(0, 14))
        ui.etiqueta(form, "Contraseña").pack(fill="x", pady=(0, 3))
        marco, self.ent_pass = ui.clave(form)
        marco.pack(fill="x")
        # Siempre ocupa su línea: la ventana no salta cuando hay un error
        self.lbl_error = tk.Label(form, bg="white", fg=tema.PELIGRO, font=(tema.FUENTE, 10), anchor="w")
        self.lbl_error.pack(fill="x", pady=(6, 6))
        ui.Boton(form, "Iniciar sesión", self.intentar_login, "primario", pady=10,
                 font=(tema.FUENTE, 11, "bold")).pack(fill="x")
        tk.Button(form, text="Salir", bg="white", fg=tema.GRIS, activebackground="white", relief="flat", bd=0,
                  font=(tema.FUENTE, 10), cursor="hand2", command=self.salir_sistema).pack(pady=(12, 0))
        self.bind("<Return>", lambda e: self.intentar_login())

    def salir_sistema(self):
        """Cierra completamente la aplicación"""
        self.master.destroy()
        sys.exit()

    def intentar_login(self):
        user = self.ent_user.get().strip()
        pssw = self.ent_pass.get()  # La contraseña no se recorta: los espacios son válidos
        if not user or not pssw:
            self.lbl_error.config(text="Escriba su usuario y su contraseña.")
            (self.ent_pass if user else self.ent_user).focus()
            return
        try:
            resultado = database.login_usuario(user, pssw)
        except database.CuentaBloqueada as e:
            self.ent_pass.delete(0, tk.END)
            messagebox.showerror("Cuenta Bloqueada", "Demasiados intentos fallidos.\n"
                                 f"Intente de nuevo en {e.minutos} minuto(s).", parent=self)
            return
        if not resultado:
            self.lbl_error.config(text="Usuario o contraseña incorrectos.")
            self.ent_pass.delete(0, tk.END)
            self.ent_pass.focus()
            return
        id_u, nombre = resultado
        if database.debe_cambiar_password(id_u):
            # Contraseña temporal: debe cambiarla antes de entrar al sistema
            CambioPasswordObligatorio(self, id_u, pssw, lambda: self._entrar(id_u, nombre))
            return
        self._entrar(id_u, nombre)

    def _entrar(self, id_u, nombre):
        self.on_success(id_u, nombre)
        self.destroy()


class CambioPasswordObligatorio(ui.Dialogo):
    """Obliga a reemplazar una contraseña temporal antes de entrar al sistema."""

    def __init__(self, parent, id_usuario, password_actual, on_success):
        super().__init__(parent, "Cambie su contraseña",
                         "Un administrador le asignó la actual. Defina una nueva para continuar.")
        self.id_usuario, self.password_actual, self.on_success = id_usuario, password_actual, on_success
        self.ent_nueva = self._campo("Nueva contraseña", REQUISITOS)
        self.ent_confirma = self._campo("Repita la contraseña")
        self.botones("Guardar y entrar", self._guardar)
        self.mostrar(self.ent_nueva, 420)

    def _campo(self, texto, nota=""):
        ent = []

        def crear(p):
            marco, e = ui.clave(p)
            ent.append(e)
            return marco
        self.campo(texto, crear, nota)
        return ent[0]

    def _guardar(self):
        nueva, confirma = self.ent_nueva.get(), self.ent_confirma.get()
        error = UsuariosView._validar_password(nueva)
        if not error and nueva != confirma:
            error = "Las contraseñas no coinciden."
        if not error and nueva == self.password_actual:
            error = "La nueva contraseña debe ser diferente a la temporal."
        if error:
            self.error(error)
            return
        database.cambiar_password(self.id_usuario, nueva)
        self.destroy()
        self.on_success()
