import tkinter as tk
from tkinter import messagebox

import database
from views import tema, ui
from views.catalogos_view import CatalogoView
from views.permisos import MODULOS, verificar_permiso

ACCIONES = {"ver": "Ver", "editar": "Crear y editar", "eliminar": "Desactivar o eliminar"}
ROLES_PROTEGIDOS = {"Docente", "Admin", "Creador"}


class ListaRoles(CatalogoView):
    nuevo, singular = "Nuevo rol", "rol"
    modulo = "roles"
    columnas = [("rol", "Rol", 130, "w"), ("desc", "Descripción", 230, "w"), ("usuarios", "Usuarios", 75, "center")]
    auditable = False
    al_desactivar = "No podrá asignarse a más usuarios hasta que lo active de nuevo."

    def __init__(self, parent, usuario_id, al_elegir):
        self.al_elegir = al_elegir
        super().__init__(parent, usuario_id)

    def datos(self):
        self._usuarios = [r for f in database.obtener_todos_usuarios() for r in (f[8] or "").split(", ")]
        return database.obtener_todos_roles()

    def valores(self, f):
        return f[1], f[2] or "", self._usuarios.count(f[1])

    def campos(self, f):
        protegido = f and f[1] in ROLES_PROTEGIDOS
        return [("nombre", "Nombre *", "fijo" if protegido else "texto", f and f[1],
                 "Los roles del sistema no cambian de nombre" if protegido else None),
                ("desc", "Descripción", "texto", f and f[2], None)]

    def validar(self, d, id_reg):
        if not d["nombre"]:
            return "Escriba el nombre del rol."
        if database.verificar_duplicado_rol(d["nombre"], excluir_id=id_reg):
            return f"Ya existe un rol «{d['nombre']}»."

    def guardar(self, d, id_reg):
        if id_reg:
            return bool(database.actualizar_rol(id_reg, d["nombre"], d["desc"], self.usuario_id))
        return bool(database.insertar_rol(d["nombre"], d["desc"], self.usuario_id))

    def poner_estado(self, id_reg, activo):
        (database.activar_rol if activo else database.desactivar_rol)(id_reg, self.usuario_id)

    def _elegido(self, id_reg):
        super()._elegido(id_reg)
        if id_reg and self._filas[id_reg][1] in ROLES_PROTEGIDOS:
            self.btn_estado.habilitar(False)
        self.al_elegir(id_reg)


class RolesView(tk.Frame):
    """Roles a la izquierda y, a la derecha, los permisos del rol elegido."""

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        self.id_rol = None
        self._inicial = {}
        ui.cabecera(self, "Roles y permisos", "Elija un rol para ver o cambiar lo que puede hacer")
        cuerpo = tk.Frame(self, bg=tema.FONDO)
        cuerpo.pack(expand=True, fill="both", padx=20, pady=(0, 20))
        cuerpo.rowconfigure(0, weight=1)
        cuerpo.columnconfigure(0, weight=1)
        izq = ui.tarjeta(cuerpo)
        izq.grid(row=0, column=0, sticky="nsew")
        der = ui.tarjeta(cuerpo)
        der.grid(row=0, column=1, sticky="nsew", padx=(14, 0))
        self._construir_permisos(der)
        self.lista = ListaRoles(izq, usuario_id, self._rol_elegido)
        self.lista.pack(expand=True, fill="both")
        self.lista.tabla.elegir(next(iter(self.lista._filas)))

    def _construir_permisos(self, f):
        f = tk.Frame(f, bg="white", padx=20, pady=16)
        f.pack(fill="both")
        self.lbl_rol = tk.Label(f, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 13, "bold"), anchor="w")
        self.lbl_rol.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.lbl_nota = ui.ayuda(f, "")
        self.lbl_nota.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(0, 12))
        for k, texto in enumerate(ACCIONES.values(), 1):
            ui.etiqueta(f, texto.replace(" o ", "\no ").replace(" y ", "\ny "), fg=tema.GRIS, anchor="center",
                        width=11).grid(row=2, column=k)
        self.vars = {}
        for i, (modulo, nombre) in enumerate(MODULOS.items()):
            tk.Frame(f, bg="#eef1f4", height=1).grid(row=3 + i * 2, column=0, columnspan=4, sticky="ew")
            tk.Label(f, text=nombre, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 10), anchor="w",
                     width=14).grid(row=4 + i * 2, column=0, sticky="w", pady=5)
            for k, accion in enumerate(ACCIONES, 1):
                var = self.vars[modulo, accion] = tk.BooleanVar(self)
                ui.casilla(f, "", var, command=lambda m=modulo, a=accion: self._marcada(m, a)).grid(row=4 + i * 2, column=k)
        pie = tk.Frame(f, bg="white")
        pie.grid(row=99, column=0, columnspan=4, sticky="ew", pady=(16, 0))
        self.btn_guardar = ui.Boton(pie, "Guardar permisos", self.guardar, "exito")
        self.btn_guardar.pack(side="right")
        ui.Boton(pie, "Todo", lambda: self._marcar(True)).pack(side="left")
        ui.Boton(pie, "Nada", lambda: self._marcar(False)).pack(side="left", padx=8)

    def _valores(self):
        return {k: bool(v.get()) for k, v in self.vars.items()}

    def _marcar(self, valor):
        for v in self.vars.values():
            v.set(valor)
        self._cambio()

    def _marcada(self, modulo, accion):
        """Sin «Ver» lo demás no sirve: van juntos."""
        if accion == "ver" and not self.vars[modulo, "ver"].get():
            for a in ACCIONES:
                self.vars[modulo, a].set(False)
        elif self.vars[modulo, accion].get():
            self.vars[modulo, "ver"].set(True)
        self._cambio()

    def _cambio(self):
        self.btn_guardar.habilitar(self.id_rol is not None and self._valores() != self._inicial)

    def _rol_elegido(self, id_rol):
        if id_rol is None or id_rol == self.id_rol or not hasattr(self, "lista") or not self.puede_salir():
            return
        self._mostrar_rol(id_rol)

    def _mostrar_rol(self, id_rol):
        self.id_rol = id_rol
        nombre = self.lista._filas[id_rol][1]
        self.lbl_rol.config(text=f"Permisos de {nombre}")
        self.lbl_nota.config(text="Rol del sistema: se recomienda no cambiar sus permisos." if nombre in ROLES_PROTEGIDOS
                             else "Se aplican de inmediato a todos sus usuarios.")
        permisos = database.obtener_permisos_rol(id_rol)
        for (modulo, accion), v in self.vars.items():
            v.set(bool(permisos.get(modulo, {}).get(accion)))
        self._inicial = self._valores()
        self._cambio()

    def puede_salir(self):
        """Ofrece guardar los permisos cambiados. False si el usuario decide quedarse."""
        if self.id_rol is None or self._valores() == self._inicial:
            return True
        r = messagebox.askyesnocancel("Permisos sin guardar", f"{self.lbl_rol['text']}: hay cambios sin guardar.\n\n"
                                      "¿Desea guardarlos?")
        if r:
            return self.guardar()
        if r is None:
            self.lista.tabla.elegir(self.id_rol)
            return False
        self._mostrar_rol(self.id_rol)  # Se descartan
        return True

    def guardar(self):
        if not verificar_permiso(self.usuario_id, "roles", "editar"):
            return False
        nombre = self.lista._filas[self.id_rol][1]
        if self.id_rol == database.obtener_rol_id_usuario(self.usuario_id) and \
                not (self.vars["roles", "ver"].get() and self.vars["roles", "editar"].get()):
            messagebox.showerror("No se puede guardar", "Es su propio rol: sin permiso para ver y editar Roles, no podría "
                                 "volver a entrar aquí para corregirlo.")
            return False
        if nombre in ROLES_PROTEGIDOS and not messagebox.askyesno(
                "Rol del sistema", f"«{nombre}» es un rol del sistema.\n\n¿Seguro que desea cambiar sus permisos?"):
            return False
        database.guardar_permisos_rol(self.id_rol, {
            m: {a: int(self.vars[m, a].get()) for a in ACCIONES} for m in MODULOS})
        self._inicial = self._valores()
        self._cambio()
        ui.avisar(self, f"Permisos de {nombre} guardados")
        return True
