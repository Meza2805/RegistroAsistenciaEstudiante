"""Usuarios del programa, con lo que puede hacer cada uno, y la cuenta de quien inició sesión."""
import re
import tkinter as tk
from tkinter import messagebox

import database
from views import tema, ui
from views.catalogos_view import CatalogoView
from views.permisos import MODULOS, verificar_permiso

REGLAS_CLAVE = [("8 caracteres o más", r".{8}"), ("Una mayúscula", r"[A-Z]"), ("Una minúscula", r"[a-z]"),
                ("Un número", r"\d"), ("Un símbolo, como # o !", r"[!@#$%^&*()_+\-=\[\]{};:'\",.<>?/\\|`~]")]
REQUISITOS = "Mínimo 8 caracteres, con mayúscula, minúscula, número y un carácter especial."


def validar_clave(clave):
    """Lo que le falta a una contraseña nueva, o None si cumple."""
    falta = [texto for texto, regla in REGLAS_CLAVE if not re.search(regla, clave)]
    return "A la contraseña le falta: " + ", ".join(t[0].lower() + t[1:] for t in falta) + "." if falta else None


class ReglasClave(tk.Frame):
    """Lista de requisitos que se marcan mientras se escribe la contraseña."""

    def __init__(self, parent, nueva, repetida, columnas=1):
        super().__init__(parent, bg="white")
        self._nueva, self._repetida = nueva, repetida
        self.lineas = [ui.ayuda(self, "") for _ in range(len(REGLAS_CLAVE) + 1)]
        for i, lbl in enumerate(self.lineas):
            lbl.grid(row=i // columnas, column=i % columnas, sticky="w", pady=2, padx=(0, 18 if columnas > 1 else 0))
        for ent in (nueva, repetida):
            ent.bind("<KeyRelease>", lambda e: self.pintar(), add="+")
        self.pintar()

    def pintar(self):
        nueva, repetida = self._nueva.get(), self._repetida.get()
        estados = [(t, bool(re.search(regla, nueva))) for t, regla in REGLAS_CLAVE]
        for lbl, (texto, si) in zip(self.lineas, estados + [("Repetida igual", bool(nueva) and nueva == repetida)]):
            lbl.config(text=("✔  " if si else "○  ") + texto, fg=tema.EXITO if si else tema.GRIS)


class UsuariosView(CatalogoView):
    titulo, texto = "Usuarios", "Quiénes pueden entrar a SPAE"
    nuevo, singular = "Nuevo usuario", "usuario"
    modulo = "usuarios"
    columnas = [("usuario", "Usuario", 140, "w"), ("nombre", "Nombre", 220, "w"), ("rol", "Rol", 120, "w")]
    ancho_panel = 290
    elegir_primero = True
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
        return f[1], nombre, f[8] or "Sin rol"

    def detalle(self, m, f, ancho):
        ui.etiqueta(m, " ".join(p for p in f[3:5] if p) or f[1], font=(tema.FUENTE, 14, "bold"), wraplength=ancho,
                    justify="left").pack(fill="x")
        ui.ayuda(m, " · ".join(p for p in (f[8] or "Sin rol", "" if f[5] else "Bloqueado") if p)).pack(fill="x")
        for titulo, valor in (("USUARIO", f[1]), ("CORREO", f[2] or "Sin registrar"), ("DESDE", ui.fecha_corta(f[6]))):
            self._titulo(m, titulo)
            ui.etiqueta(m, valor, font=(tema.FUENTE, 10), wraplength=ancho, justify="left").pack(fill="x")
        self._titulo(m, "QUÉ PUEDE HACER")
        permisos = database.obtener_permisos_usuario(f[0])
        for modulo, nombre in MODULOS.items():
            p = permisos[modulo]
            texto = ("Todo" if all(p.values()) else "Ver y editar" if p["ver"] and p["editar"] else
                     "Ver y desactivar" if p["ver"] and p["eliminar"] else "Solo ver" if p["ver"] else "Sin acceso")
            fila = tk.Frame(m, bg="white")
            fila.pack(fill="x", pady=1)
            ui.ayuda(fila, nombre, fg=tema.TINTA if p["ver"] else tema.GRIS).pack(side="left")
            ui.ayuda(fila, texto).pack(side="right")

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
        return validar_clave(d["clave"]) if not id_reg else None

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
            messagebox.showwarning("Atención", "Cambie su propia contraseña en «Mi cuenta».")
            return
        usuario = self._filas[id_u][1]
        if messagebox.askyesno("Restablecer contraseña", f"¿Crear una contraseña temporal para «{usuario}»?\n\n"
                               "La actual dejará de servir y deberá cambiar la temporal al entrar.", icon="warning"):
            VentanaPasswordTemporal(self, usuario, database.resetear_password(id_u, self.usuario_id))


class MiCuentaView(tk.Frame):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        ui.cabecera(self, "Mi cuenta", "Sus datos y su contraseña")
        cuerpo = tk.Frame(self, bg=tema.FONDO)
        cuerpo.pack(fill="x", padx=20)
        self._construir_datos(cuerpo).pack(side="left", fill="y")
        self._construir_clave(cuerpo).pack(side="left", fill="both", expand=True, padx=(14, 0))

    def _construir_datos(self, parent):
        t = ui.tarjeta(parent, padx=24, pady=20)
        u = next(r for r in database.obtener_todos_usuarios() if r[0] == self.usuario_id)
        self.username = u[1]
        nombre = " ".join(p for p in u[3:5] if p) or u[1]
        tk.Label(t, text="".join(p[0] for p in nombre.split()[:2]).upper(), bg=tema.PRIMARIO, fg="white", width=3, pady=8,
                 font=(tema.FUENTE, 20, "bold")).pack(anchor="w")
        ui.etiqueta(t, nombre, font=(tema.FUENTE, 14, "bold"), wraplength=tema.px(230), justify="left").pack(
            anchor="w", pady=(12, 0))
        for titulo, valor in (("ROL", u[8] or "Sin rol"), ("USUARIO", u[1]), ("CORREO", u[2] or "Sin registrar")):
            ui.etiqueta(t, titulo, font=(tema.FUENTE, 8, "bold"), fg=tema.GRIS).pack(anchor="w", pady=(14, 2))
            ui.etiqueta(t, valor, font=(tema.FUENTE, 10), wraplength=tema.px(230), justify="left").pack(anchor="w")
        tk.Frame(t, bg="white", width=tema.px(230)).pack()
        return t

    def _construir_clave(self, parent):
        t = ui.tarjeta(parent, padx=24, pady=20)
        ui.etiqueta(t, "Cambiar mi contraseña", font=(tema.FUENTE, 13, "bold")).pack(anchor="w", pady=(0, 14))
        cuerpo = tk.Frame(t, bg="white")
        cuerpo.pack(fill="x")
        f = tk.Frame(cuerpo, bg="white")
        f.pack(side="left", anchor="n")
        self.claves = []
        for texto in ("Contraseña actual", "Nueva contraseña", "Repita la nueva contraseña"):
            ui.etiqueta(f, texto).pack(fill="x", pady=(0, 3))
            marco, ent = ui.clave(f, width=30)
            marco.pack(fill="x", pady=(0, 14))
            ent.bind("<Return>", lambda e: self._cambiar_password())
            self.claves.append(ent)
        lista = tk.Frame(cuerpo, bg="white")
        lista.pack(side="left", anchor="n", padx=(28, 0))
        ui.etiqueta(lista, "La nueva debe tener").pack(anchor="w", pady=(0, 6))
        self.reglas = ReglasClave(lista, *self.claves[1:])
        self.reglas.pack(anchor="w")
        self.lbl_error = tk.Label(t, bg="white", fg=tema.PELIGRO, font=(tema.FUENTE, 10), anchor="w", justify="left",
                                  wraplength=tema.px(480))
        self.lbl_error.pack(fill="x")
        ui.Boton(t, "Cambiar contraseña", self._cambiar_password, "exito").pack(anchor="w", pady=(8, 0))
        return t

    def _cambiar_password(self):
        actual, nueva, confirma = (e.get() for e in self.claves)
        error = None if actual and nueva and confirma else "Complete los tres campos."
        if not error:
            # Verificar la contraseña actual cuenta para el límite de intentos fallidos
            try:
                valida = database.login_usuario(self.username, actual)
            except database.CuentaBloqueada as e:
                messagebox.showerror("Cuenta Bloqueada", "Demasiados intentos fallidos.\n"
                                     f"Intente de nuevo en {e.minutos} minuto(s).")
                return
            error = ("La contraseña actual es incorrecta." if not valida else
                     validar_clave(nueva) or
                     ("Las contraseñas nuevas no coinciden." if nueva != confirma else
                      "La nueva contraseña debe ser diferente a la actual." if nueva == actual else None))
        self.lbl_error.config(text=error or "")
        if error:
            return
        database.cambiar_password(self.usuario_id, nueva)
        for e in self.claves:
            e.delete(0, tk.END)
        self.reglas.pintar()
        ui.avisar(self, "Contraseña cambiada")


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
