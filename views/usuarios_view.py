import re
import tkinter as tk
from tkinter import messagebox, ttk

import database
from views import tema, ui
from views.catalogos_view import CatalogoView
from views.permisos import tiene_permiso, verificar_permiso

REQUISITOS = "Mínimo 8 caracteres, con mayúscula, minúscula, número y un carácter especial."


class ListaUsuarios(CatalogoView):
    nuevo, singular = "Nuevo usuario", "usuario"
    modulo = "usuarios"
    columnas = [("usuario", "Usuario", 140, "w"), ("nombre", "Nombre", 220, "w"), ("email", "Correo", 220, "w"),
                ("rol", "Rol", 120, "w"), ("creado", "Creado", 100, "w")]
    k_estado = 5
    auditable = False
    estados = "Activo", "Bloqueado"
    acciones_estado = "Bloquear", "Desbloquear"
    al_desactivar = "No podrá iniciar sesión hasta que lo desbloquee."

    def __init__(self, parent, usuario_id):
        self.es_creador = database.obtener_rol_usuario(usuario_id) == "Creador"
        super().__init__(parent, usuario_id)

    def acciones(self):
        return [("Restablecer contraseña", self.restablecer)]

    def datos(self):
        return database.obtener_todos_usuarios()

    def valores(self, f):
        nombre = " ".join(p for p in f[3:5] if p) + ("  (usted)" if f[0] == self.usuario_id else "")
        return f[1], nombre, f[2] or "", f[8] or "Sin rol", ui.fecha_corta(f[6])

    def puede_cambiar(self, id_reg):
        """Solo un 'Creador' puede modificar, restablecer o bloquear a otro 'Creador'."""
        if not self.es_creador and database.obtener_rol_usuario(id_reg) == "Creador":
            messagebox.showerror("Acceso denegado", "Solo un usuario 'Creador' puede gestionar a otro 'Creador'.")
            return False
        return True

    def campos(self, f):
        # Solo un 'Creador' puede otorgar el rol 'Creador' (evita escalar privilegios)
        self._roles = {r[1]: r[0] for r in database.obtener_todos_roles()
                       if r[3] and (self.es_creador or r[1] != "Creador")}
        id_rol = f and database.obtener_rol_id_usuario(f[0])
        campos = [[("nombre", "Nombre *", "texto", f and f[3], None), ("apellido", "Apellido", "texto", f and f[4], None)],
                  ("usuario", "Usuario *", "texto", f and f[1], "Con el que inicia sesión"),
                  ("email", "Correo electrónico", "texto", f and f[2], None),
                  ("rol", "Rol *", "combo", next((k for k, v in self._roles.items() if v == id_rol), ""),
                   list(self._roles))]
        if not f:
            campos.append(("clave", "Contraseña *", "clave", "", REQUISITOS))
        return campos

    def validar(self, d, id_reg):
        id_rol = self._roles.get(d["rol"])
        if not d["nombre"] or not d["usuario"] or not id_rol:
            return "Escriba el nombre y el usuario, y elija un rol."
        if id_reg == self.usuario_id and id_rol != database.obtener_rol_id_usuario(id_reg):
            return "No puede cambiar su propio rol."
        if d["email"] and not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", d["email"]):
            return "El correo electrónico no es válido."
        if database.verificar_username_duplicado(d["usuario"], excluir_id=id_reg):
            return f"El usuario «{d['usuario']}» ya está en uso."
        if database.verificar_email_duplicado(d["email"], excluir_id=id_reg):
            return f"El correo «{d['email']}» ya está registrado."
        return UsuariosView._validar_password(d["clave"]) if not id_reg else None

    def guardar(self, d, id_reg):
        datos = d["email"], d["nombre"], d["apellido"], self._roles[d["rol"]], self.usuario_id
        if id_reg:
            return bool(database.actualizar_usuario(id_reg, d["usuario"], *datos))
        return bool(database.insertar_usuario(d["usuario"], d["clave"], *datos))

    def cambiar_estado(self):
        if self.tabla.id() == self.usuario_id:
            messagebox.showwarning("Atención", "No puede bloquearse a sí mismo.")
            return
        super().cambiar_estado()

    def poner_estado(self, id_reg, activo):
        (database.desbloquear_usuario if activo else database.bloquear_usuario)(id_reg, self.usuario_id)

    def restablecer(self):
        id_u = self.tabla.id()
        if id_u is None or not verificar_permiso(self.usuario_id, "usuarios", "editar") or not self.puede_cambiar(id_u):
            return
        if id_u == self.usuario_id:
            messagebox.showwarning("Atención", "Cambie su propia contraseña en la pestaña «Mi cuenta».")
            return
        usuario = self._filas[id_u][1]
        if messagebox.askyesno("Restablecer contraseña", f"¿Crear una contraseña temporal para «{usuario}»?\n\n"
                               "La actual dejará de servir y deberá cambiar la temporal al entrar.", icon="warning"):
            VentanaPasswordTemporal(self, usuario, database.resetear_password(id_u, self.usuario_id))


class UsuariosView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        ui.cabecera(self, "Usuarios y mi cuenta", f"Su rol: {database.obtener_rol_usuario(usuario_id)}")
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(expand=True, fill="both", padx=20, pady=(0, 20))
        # La lista de usuarios requiere permiso; "Mi cuenta" está disponible para todos
        if tiene_permiso(usuario_id, "usuarios", "ver"):
            self.tab_usuarios = ListaUsuarios(self.notebook, usuario_id)
            self.notebook.add(self.tab_usuarios, text="Usuarios")
        self.tab_mi_cuenta = tk.Frame(self.notebook, bg="white")
        self.notebook.add(self.tab_mi_cuenta, text="Mi cuenta")
        self._construir_mi_cuenta()

    def ir_a_mi_cuenta(self):
        self.notebook.select(self.tab_mi_cuenta)

    def _construir_mi_cuenta(self):
        f = tk.Frame(self.tab_mi_cuenta, bg="white", padx=30, pady=24)
        f.pack(anchor="w")
        tk.Label(f, text="Cambiar mi contraseña", bg="white", fg=tema.TINTA,
                 font=(tema.FUENTE, 13, "bold")).pack(anchor="w", pady=(0, 14))
        self.claves = []
        for texto, nota in (("Contraseña actual", ""), ("Nueva contraseña", REQUISITOS),
                            ("Repita la nueva contraseña", "")):
            ui.etiqueta(f, texto).pack(fill="x", pady=(0, 3))
            marco, ent = ui.clave(f, width=38)
            marco.pack(fill="x", pady=(0, 0 if nota else 14))
            if nota:
                ui.ayuda(f, nota, wraplength=380).pack(fill="x", pady=(2, 14))
            self.claves.append(ent)
        self.lbl_error = tk.Label(f, bg="white", fg=tema.PELIGRO, font=(tema.FUENTE, 10), anchor="w")
        self.lbl_error.pack(fill="x")
        ui.Boton(f, "Cambiar contraseña", self._cambiar_password, "exito").pack(anchor="w", pady=(8, 0))

    def _cambiar_password(self):
        actual, nueva, confirma = (e.get() for e in self.claves)
        error = None if actual and nueva and confirma else "Complete los tres campos."
        if not error:
            # Verificar la contraseña actual cuenta para el límite de intentos fallidos
            try:
                valida = database.login_usuario(
                    next(r[1] for r in database.obtener_todos_usuarios() if r[0] == self.usuario_id), actual)
            except database.CuentaBloqueada as e:
                messagebox.showerror("Cuenta Bloqueada", "Demasiados intentos fallidos.\n"
                                     f"Intente de nuevo en {e.minutos} minuto(s).")
                return
            error = ("La contraseña actual es incorrecta." if not valida else
                     self._validar_password(nueva) or
                     ("Las contraseñas nuevas no coinciden." if nueva != confirma else
                      "La nueva contraseña debe ser diferente a la actual." if nueva == actual else None))
        self.lbl_error.config(text=error or "")
        if error:
            return
        database.cambiar_password(self.usuario_id, nueva)
        for e in self.claves:
            e.delete(0, tk.END)
        ui.avisar(self, "Contraseña cambiada")

    @staticmethod
    def _validar_password(pwd):
        if len(pwd) < 8:
            return "La contraseña debe tener al menos 8 caracteres."
        if not re.search(r'[A-Z]', pwd):
            return "Debe incluir al menos una letra mayúscula."
        if not re.search(r'[a-z]', pwd):
            return "Debe incluir al menos una letra minúscula."
        if not re.search(r'\d', pwd):
            return "Debe incluir al menos un número."
        if not re.search(r'[!@#$%^&*()_+\-=\[\]{};:\'",.<>?/\\|`~]', pwd):
            return "Debe incluir al menos un carácter especial."
        return None


class VentanaPasswordTemporal(ui.Dialogo):
    """Muestra la contraseña temporal tras un reset — solo visible una vez."""

    def __init__(self, parent, usuario, password_temp):
        super().__init__(parent, "Contraseña temporal", f"Usuario: {usuario}")
        ent = ui.entrada(self.cuerpo, font=(tema.FUENTE_MONO, 16, "bold"), justify="center")
        ent.insert(0, password_temp)
        ent.config(state="readonly", readonlybackground=tema.CAMPO)
        ent.pack(fill="x", pady=(0, 10))
        ui.ayuda(self.cuerpo, "Solo se muestra esta vez. Entréguela de forma segura:\n"
                 "deberá cambiarla la próxima vez que inicie sesión.").pack(fill="x")

        def copiar():
            self.clipboard_clear()
            self.clipboard_append(password_temp)
            ui.avisar(self, "Contraseña copiada")
        self.botones("Copiar", copiar, "Cerrar")
        self.mostrar(ancho=420)
