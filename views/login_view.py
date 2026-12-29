import tkinter as tk
from datetime import datetime

import database
from version import VERSION
from views import tema, ui
from views.portada import ListaAnimada, VentanaAcceso
from views.usuarios_view import ReglasClave, validar_clave


class LoginView(VentanaAcceso):
    def __init__(self, parent, on_success, usuario="", aviso=""):
        """usuario: el que se propone; aviso: mensaje de bienvenida, por ejemplo tras crear la cuenta."""
        super().__init__(parent, f"SPAE {VERSION} - Inicio de Sesión")
        self.on_success = on_success
        recordado = database.usuario_recordado()
        self._construir(usuario or recordado, aviso, bool(recordado))
        self.mostrar(self.ent_pass if self.ent_user.get() else self.ent_user)

    def _construir(self, usuario, aviso, recordar):
        ListaAnimada(self.portada).pack(side="bottom", anchor="w", pady=(36, 0))
        self.encabezado(ui.saludo(datetime.now().hour), aviso or "Entre para pasar lista y llevar sus grupos")
        f = self.form
        ui.etiqueta(f, "Usuario").pack(fill="x", pady=(0, 3))
        self.ent_user = ui.entrada(f, width=34)
        self.ent_user.insert(0, usuario)
        self.ent_user.pack(fill="x", pady=(0, 14))
        ui.etiqueta(f, "Contraseña").pack(fill="x", pady=(0, 3))
        marco, self.ent_pass = ui.clave(f)
        marco.pack(fill="x")
        self.ent_pass.bind("<KeyRelease>", self._mayusculas)
        self.ent_pass.bind("<FocusOut>", lambda e: self._mensaje(), add="+")
        # Siempre ocupa dos líneas: la ventana no salta cuando hay un error
        self.lbl_error = tk.Label(f, bg="white", font=(tema.FUENTE, 10), anchor="nw", justify="left", height=2,
                                  wraplength=tema.px(265))
        self.lbl_error.pack(fill="x", pady=(6, 2))
        self._error = ""
        self.var_recordar = tk.BooleanVar(self, recordar)
        fila = tk.Frame(f, bg="white")
        fila.pack(fill="x", pady=(0, 12))
        ui.casilla(fila, "", self.var_recordar).pack(side="left")
        lbl = ui.ayuda(fila, "Recordar mi usuario en esta computadora", cursor="hand2")
        lbl.pack(side="left")
        lbl.bind("<Button-1>", lambda e: self.var_recordar.set(not self.var_recordar.get()))
        self.btn_entrar = ui.Boton(f, "Iniciar sesión", self.intentar_login, "primario", pady=10,
                                   font=(tema.FUENTE, 11, "bold"))
        self.btn_entrar.pack(fill="x")
        pie = tk.Frame(f, bg="white")
        pie.pack(fill="x", pady=(14, 0))
        for texto, comando, lado in (("¿Olvidó su contraseña?", self._olvido, "left"), ("Salir", self.salir_sistema, "right")):
            tk.Button(pie, text=texto, bg="white", fg=tema.PRIMARIO if lado == "left" else tema.GRIS, padx=0,
                      activebackground="white", relief="flat", bd=0, font=(tema.FUENTE, 10), cursor="hand2",
                      command=comando).pack(side=lado)
        self.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Button) else self.intentar_login())

    def _mensaje(self, error=None, aviso=""):
        """Muestra el error (que se queda hasta el próximo intento) o, si no hay, el aviso."""
        if error is not None:
            self._error = error
        self.lbl_error.config(text=self._error or aviso, fg=tema.PELIGRO if self._error else "#8a5a0b")

    def _mayusculas(self, e):
        if e.keysym not in ("Return", "Caps_Lock", "Tab"):
            self._mensaje("", "⚠ Bloq Mayús está activado" if e.state & 0x2 else "")

    def _olvido(self):
        d = ui.Dialogo(self, "¿Olvidó su contraseña?", "Por seguridad, SPAE no puede mostrarla ni enviarla")
        for titulo, texto in (
                ("Si otra persona administra SPAE", "Pídale que abra Configuración → Usuarios, elija su usuario y pulse "
                 "«Restablecer contraseña». Le dará una temporal para entrar."),
                ("Si solo usted lo administra", "No hay forma de recuperarla desde aquí. Pruebe con las que suele usar y revise "
                 "que Bloq Mayús esté apagado: tras 5 intentos fallidos hay que esperar 5 minutos.")):
            ui.etiqueta(d.cuerpo, titulo, font=(tema.FUENTE, 10, "bold")).pack(fill="x")
            ui.ayuda(d.cuerpo, texto, font=(tema.FUENTE, 10), wraplength=tema.px(370)).pack(fill="x", pady=(2, 14))
        d.botones("Entendido", d.destroy, None)
        d.bind("<Destroy>", lambda e: self.winfo_exists() and e.widget is d and self.grab_set())
        d.mostrar()

    def intentar_login(self):
        user = self.ent_user.get().strip()
        pssw = self.ent_pass.get()  # La contraseña no se recorta: los espacios son válidos
        if not user or not pssw:
            self._mensaje("Escriba su usuario y su contraseña.")
            (self.ent_pass if user else self.ent_user).focus()
            return
        self.btn_entrar.config(text="Entrando…")
        self.update_idletasks()
        try:
            resultado, error = database.login_usuario(user, pssw), "Usuario o contraseña incorrectos."
        except database.CuentaBloqueada as e:
            resultado = None
            error = f"Demasiados intentos fallidos. Espere {e.minutos} minuto{'s' if e.minutos > 1 else ''} y pruebe otra vez."
        self.btn_entrar.config(text="Iniciar sesión")
        if not resultado:
            self.ent_pass.delete(0, tk.END)
            self.ent_pass.focus()
            self._mensaje(error)
            return
        self._mensaje("")
        database.recordar_usuario(user if self.var_recordar.get() else "")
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
        self.ent_nueva = self._campo("Nueva contraseña")
        self.ent_confirma = self._campo("Repita la contraseña")
        ReglasClave(self.cuerpo, self.ent_nueva, self.ent_confirma, columnas=2).pack(fill="x", pady=(0, 6))
        self.botones("Guardar y entrar", self._guardar)
        self.mostrar(self.ent_nueva, 420)

    def _campo(self, texto):
        ent = []

        def crear(p):
            marco, e = ui.clave(p)
            ent.append(e)
            return marco
        self.campo(texto, crear)
        return ent[0]

    def _guardar(self):
        nueva, confirma = self.ent_nueva.get(), self.ent_confirma.get()
        error = validar_clave(nueva)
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
