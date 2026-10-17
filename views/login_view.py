import tkinter as tk
from tkinter import ttk, messagebox
import database
import sys
from views import tema

class LoginView(tk.Toplevel):
    def __init__(self, parent, on_success):
        super().__init__(parent)
        self.on_success = on_success 
        self.title("SPAE - Inicio de Sesión")
        
        # --- CONFIGURACIÓN DE GEOMETRÍA ---
        width = 400
        height = 580 # Incrementado un poco para dar espacio al nuevo botón
        
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width // 2) - (width // 2)
        y = (screen_height // 2) - (height // 2)
        
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.resizable(False, False)
        self.configure(bg="white")
        
        # Protocolo para cuando cierran la ventana desde la "X" roja
        self.protocol("WM_DELETE_WINDOW", self.salir_sistema)
        
        self.focus_force()
        self.grab_set() 
        
        self.mostrar_pssw = False
        self.setup_ui()

    def setup_ui(self):
        # Logo o Ícono Título
        tk.Label(self, text="🔑", font=(tema.FUENTE, 50), bg="white").pack(pady=(40, 10))
        tk.Label(self, text="Bienvenido al Sistema", font=(tema.FUENTE, 16, "bold"), 
                 bg="white", fg="#2c3e50").pack()
        tk.Label(self, text="Por favor, identifíquese", font=(tema.FUENTE, 10), 
                 bg="white", fg="#7f8c8d").pack(pady=(0, 30))

        # Contenedor de campos
        form_frame = tk.Frame(self, bg="white", padx=40)
        form_frame.pack(fill="x")

        # --- USUARIO ---
        tk.Label(form_frame, text="Usuario", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        self.ent_user = tk.Entry(form_frame, font=(tema.FUENTE, 12), relief="flat", bg="#f1f2f6", highlightthickness=1)
        self.ent_user.config(highlightbackground="#f1f2f6", highlightcolor="#3498db")
        self.ent_user.pack(fill="x", pady=(5, 15), ipady=5)

        # --- CONTRASEÑA (ESTILO WEB) ---
        tk.Label(form_frame, text="Contraseña", bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        
        pass_container = tk.Frame(form_frame, bg="#f1f2f6", highlightthickness=1)
        pass_container.config(highlightbackground="#f1f2f6", highlightcolor="#3498db")
        pass_container.pack(fill="x", pady=(5, 25))

        self.ent_pass = tk.Entry(pass_container, font=(tema.FUENTE, 12), relief="flat", 
                                 bg="#f1f2f6", show="●", bd=0)
        self.ent_pass.pack(side="left", fill="x", expand=True, padx=(10, 0), ipady=5)
        
        self.btn_ojo = tk.Button(pass_container, text="👁️", font=(tema.FUENTE, 12), 
                                 bg="#f1f2f6", relief="flat", activebackground="#f1f2f6",
                                 cursor="hand2", command=self.toggle_password, bd=0)
        self.btn_ojo.pack(side="right", padx=5)
        
        self.ent_user.focus()

        # --- BOTONES DE ACCIÓN ---
        # Botón Entrar
        btn_login = tk.Button(self, text="INICIAR SESIÓN", bg="#3498db", fg="white", 
                                font=(tema.FUENTE, 11, "bold"), relief="flat", cursor="hand2",
                                command=self.intentar_login)
        btn_login.pack(fill="x", padx=40, pady=(10, 5), ipady=8)

        # Botón Cancelar/Salir
        btn_cancelar = tk.Button(self, text="SALIR DEL SISTEMA", bg="white", fg="#95a5a6", 
                                font=(tema.FUENTE, 9), relief="flat", cursor="hand2",
                                activebackground="white", activeforeground="#c0392b",
                                command=self.salir_sistema)
        btn_cancelar.pack(fill="x", padx=40, pady=5)

        self.bind('<Return>', lambda e: self.intentar_login())

    def toggle_password(self):
        if self.mostrar_pssw:
            self.ent_pass.config(show="●")
            self.btn_ojo.config(text="👁️")
            self.mostrar_pssw = False
        else:
            self.ent_pass.config(show="")
            self.btn_ojo.config(text="🙈")
            self.mostrar_pssw = True

    def salir_sistema(self):
        """Cierra completamente la aplicación"""
        self.master.destroy()
        sys.exit()

    def intentar_login(self):
        user = self.ent_user.get().strip()
        pssw = self.ent_pass.get()  # La contraseña no se recorta: los espacios son válidos

        if not user or not pssw:
            messagebox.showwarning("Atención", "Ingrese sus credenciales completas.")
            return

        try:
            resultado = database.login_usuario(user, pssw)
        except database.CuentaBloqueada as e:
            messagebox.showerror("Cuenta Bloqueada",
                                 f"Demasiados intentos fallidos.\n"
                                 f"Intente de nuevo en {e.minutos} minuto(s).")
            self.ent_pass.delete(0, tk.END)
            return

        if resultado:
            id_u, nombre = resultado
            if database.debe_cambiar_password(id_u):
                # Contraseña temporal: debe cambiarla antes de entrar al sistema
                CambioPasswordObligatorio(self, id_u, pssw, lambda: self._entrar(id_u, nombre))
                return
            self._entrar(id_u, nombre)
        else:
            messagebox.showerror("Error de Acceso", "Usuario o contraseña incorrectos.")
            self.ent_pass.delete(0, tk.END)
            self.ent_pass.focus()

    def _entrar(self, id_u, nombre):
        messagebox.showinfo("Acceso Concedido", f"Bienvenido, {nombre}")
        self.on_success(id_u, nombre)
        self.destroy()


class CambioPasswordObligatorio(tk.Toplevel):
    """Obliga a reemplazar una contraseña temporal antes de entrar al sistema."""
    def __init__(self, parent, id_usuario, password_actual, on_success):
        super().__init__(parent)
        self.id_usuario = id_usuario
        self.password_actual = password_actual
        self.on_success = on_success
        self.title("Cambio de Contraseña Obligatorio")
        self.resizable(False, False)
        self.configure(bg="white")

        w, h = 400, 400
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth()-w)//2}+{(self.winfo_screenheight()-h)//2}")
        self.transient(parent)
        self.grab_set()
        self.focus_force()

        tk.Label(self, text="🔒  Cambie su contraseña", bg="#e67e22", fg="white",
                 font=(tema.FUENTE, 12, "bold")).pack(fill="x", ipady=12)
        tk.Label(self, text="Su contraseña fue asignada por un administrador.\n"
                            "Debe definir una nueva para continuar.",
                 bg="white", fg="#7f8c8d", font=(tema.FUENTE, 9)).pack(pady=(15, 10))

        form = tk.Frame(self, bg="white", padx=40)
        form.pack(fill="x")
        self.ent_nueva = self._campo(form, "Nueva contraseña")
        self.ent_confirma = self._campo(form, "Confirmar contraseña")
        tk.Label(form, text="Mín. 8 caracteres, con mayúscula, minúscula, número y carácter especial.",
                 bg="white", fg="#95a5a6", font=(tema.FUENTE, 8), wraplength=320,
                 justify="left").pack(anchor="w")

        tk.Button(self, text="GUARDAR Y ENTRAR", bg="#27ae60", fg="white",
                  font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2",
                  command=self._guardar).pack(fill="x", padx=40, pady=(15, 5), ipady=6)
        tk.Button(self, text="Cancelar", bg="white", fg="#95a5a6", font=(tema.FUENTE, 9),
                  relief="flat", cursor="hand2", command=self.destroy).pack()

        self.ent_nueva.focus()
        self.bind('<Return>', lambda e: self._guardar())

    def _campo(self, parent, texto):
        tk.Label(parent, text=texto, bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
        ent = tk.Entry(parent, font=(tema.FUENTE, 11), relief="flat", bg="#f1f2f6",
                       highlightthickness=1, show="●")
        ent.config(highlightbackground="#f1f2f6", highlightcolor="#3498db")
        ent.pack(fill="x", pady=(3, 10), ipady=4)
        return ent

    def _guardar(self):
        from views.usuarios_view import UsuariosView
        nueva, confirma = self.ent_nueva.get(), self.ent_confirma.get()
        error = UsuariosView._validar_password(nueva)
        if error:
            messagebox.showwarning("Contraseña inválida", error, parent=self)
            return
        if nueva != confirma:
            messagebox.showwarning("Atención", "Las contraseñas no coinciden.", parent=self)
            return
        if nueva == self.password_actual:
            messagebox.showwarning("Atención", "La nueva contraseña debe ser diferente a la temporal.",
                                   parent=self)
            return
        database.cambiar_password(self.id_usuario, nueva)
        self.destroy()
        self.on_success()