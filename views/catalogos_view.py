"""Listas con alta, edición y desactivación. Aquí, las de Configuración: sedes, años, asignaturas y turnos."""
import re
import tkinter as tk
from datetime import date
from tkinter import messagebox

import database
from views import tema, ui
from views.permisos import verificar_permiso


class CatalogoView(tk.Frame):
    """Lista con buscador y acciones. Cada catálogo define sus columnas, su formulario y sus funciones de datos."""
    titulo = texto = nuevo = singular = ""  # Sin título se muestra dentro de una pestaña
    modulo = "configuracion"
    columnas = []
    k_estado = 3  # Posición del estado en cada fila de datos; le siguen las fechas y usuarios de auditoría
    auditable = True
    col_estado = True
    FILTROS, avisos = [], ()  # Partes de la lista (clave, texto); la primera es «Todos». Ver filtros_de
    ancho_panel = 0  # Mayor que cero: a la derecha va una ficha con el detalle de lo elegido
    opcionales = "modificado", "creado"
    minimo_larga = 120
    ayuda_buscar = "Buscar…"
    estados = "Activo", "Inactivo"
    acciones_estado = "Desactivar", "Activar"
    al_desactivar = "No se borra: deja de ofrecerse al crear grupos y puede activarse de nuevo."

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO if self.titulo else "white")
        self.usuario_id = usuario_id
        self._filas = {}
        self.auditoria = self.auditable and database.obtener_rol_usuario(usuario_id) == "Creador"
        self._filtro = self.FILTROS[0][0] if self.FILTROS else None
        t = self
        if self.titulo:
            cab = ui.cabecera(self, self.titulo, self.texto)
            cuerpo = tk.Frame(self, bg=tema.FONDO)
            cuerpo.pack(expand=True, fill="both", padx=20, pady=(0, 20))
            if self.ancho_panel:
                self.panel = ui.tarjeta(cuerpo, width=tema.px(self.ancho_panel))
                self.panel.pack_propagate(False)
                self.panel.pack(side="right", fill="y", padx=(14, 0))
            t = ui.tarjeta(cuerpo)
            t.pack(side="left", expand=True, fill="both")
        barra = tk.Frame(t, bg="white", padx=14, pady=12)
        barra.pack(fill="x")
        ui.Boton(cab if self.titulo else barra, f"＋  {self.nuevo}", self.crear, "primario").pack(side="right")

        columnas = list(self.columnas)
        if self.k_estado is not None and self.col_estado:
            columnas.append(("estado", "Estado", 90, "w"))
        if self.auditoria:
            columnas += [("creado", "Creado", 150, "w"), ("modificado", "Modificado", 150, "w")]
        pie = tk.Frame(t, bg="white", padx=14, pady=12)
        pie.pack(side="bottom", fill="x")
        self.tabla = ui.Tabla(t, columnas, self._elegido, self.editar,
                              vacio=f"Todavía no hay registros.\nPulse «{self.nuevo}» para empezar.",
                              opcionales=self.opcionales, minimo_larga=self.minimo_larga)
        self.lbl_total = ui.ayuda(barra, "")
        if self.FILTROS:
            ui.buscador(barra, self.tabla.filtrar, self.ayuda_buscar)[0].pack(fill="x")
            self.filtros = ui.Filtros(t, self.FILTROS, self.filtrar, self.avisos)
            self.filtros.pack(fill="x", padx=14, pady=(0, 10))
        else:
            ui.buscador(barra, self.tabla.filtrar, self.ayuda_buscar)[0].pack(side="left")
            self.lbl_total.pack(side="left", padx=14)
        self.tabla.pack(expand=True, fill="both", padx=14)

        self.botones = [ui.Boton(pie, texto, comando) for texto, comando in [("Editar", self.editar), *self.acciones()]]
        for b in self.botones:
            b.pack(side="left", padx=(0, 8))
        if self.k_estado is not None:
            self.btn_estado = ui.Boton(pie, self.acciones_estado[0], self.cambiar_estado)
            self.btn_estado.pack(side="right")
            self.botones.append(self.btn_estado)
        self.cargar()

    # --- lo que define cada catálogo ---
    def acciones(self):
        return []

    def datos(self):
        raise NotImplementedError

    def valores(self, fila):
        raise NotImplementedError

    def nombre(self, fila):
        return fila[1]

    def campos(self, fila):
        raise NotImplementedError

    def validar(self, d, id_reg):
        return None

    def guardar(self, d, id_reg):
        raise NotImplementedError

    def poner_estado(self, id_reg, activo):
        raise NotImplementedError

    def filtros_de(self, fila):
        """Claves de FILTROS a las que pertenece la fila, además de la primera."""
        return ()

    def detalle(self, fila):
        """Llena self.panel con lo elegido (o None)."""

    def puede_cambiar(self, id_reg):
        return True

    # --- comportamiento común ---
    def cargar(self):
        filas = self.datos()
        self._filas = {f[0]: f for f in filas}
        if self.FILTROS:
            partes = {f[0]: {self.FILTROS[0][0], *self.filtros_de(f)} for f in filas}
            cantidades = {k: sum(k in p for p in partes.values()) for k, _ in self.FILTROS}
            if not cantidades[self._filtro]:
                self._filtro = self.FILTROS[0][0]
            self.filtros.pintar(cantidades, self._filtro)
            filas = [f for f in filas if self._filtro in partes[f[0]]]
        salida = []
        for f in filas:
            v, activo = list(self.valores(f)), True
            if self.k_estado is not None:
                activo = f[self.k_estado]
                if self.col_estado:
                    v.append(self.estados[0 if activo else 1])
            if self.auditoria:
                k = self.k_estado + 1
                v += [" · ".join(p for p in (ui.fecha_corta(f[i]), f[i + 1]) if p) for i in (k, k + 2)]
            salida.append((f[0], v, "" if activo else "inactivo"))
        self.tabla.poner(sorted(salida, key=lambda s: s[2] != ""))  # Los inactivos, al final
        self.lbl_total.config(text=f"{len(filas)} {'registro' if len(filas) == 1 else 'registros'}")

    def filtrar(self, clave):
        self._filtro = clave
        self.cargar()

    def _elegido(self, id_reg):
        for b in self.botones:
            b.habilitar(id_reg is not None)
        if self.k_estado is not None:
            fila = self._filas.get(id_reg)
            self.btn_estado.config(text=self.acciones_estado[1 if fila and not fila[self.k_estado] else 0])
        if self.ancho_panel:
            self.detalle(self._filas.get(id_reg))

    def crear(self):
        self._formulario(None)

    def editar(self):
        if self.tabla.id() is not None:
            self._formulario(self.tabla.id())

    def pedir_datos(self, titulo, campos, validar):
        return ui.pedir(self, titulo, campos, validar)

    def _formulario(self, id_reg):
        if not verificar_permiso(self.usuario_id, self.modulo, "editar") or \
                (id_reg and not self.puede_cambiar(id_reg)):
            return
        d = self.pedir_datos(f"Editar {self.singular}" if id_reg else self.nuevo, self.campos(self._filas.get(id_reg)),
                             lambda v: self.validar(v, id_reg))
        if not d:
            return
        try:
            guardado = self.guardar(d, id_reg)
        except database.sqlite3.Error as e:
            messagebox.showerror("Error", f"No se pudo guardar.\n\nDetalle: {e}")
            return
        if guardado is False:
            messagebox.showerror("Error", "No se pudo guardar. Revise que los datos no estén repetidos.")
            return
        if self.FILTROS and not id_reg:
            self._filtro = self.FILTROS[0][0]
        self.cargar()
        self.tabla.elegir(id_reg or guardado)
        ui.avisar(self, "Cambios guardados" if id_reg else "Registro creado")

    def cambiar_estado(self):
        id_reg = self.tabla.id()
        if id_reg is None or not verificar_permiso(self.usuario_id, self.modulo, "eliminar") or \
                not self.puede_cambiar(id_reg):
            return
        fila = self._filas[id_reg]
        activo = fila[self.k_estado]
        if activo and not messagebox.askyesno(self.acciones_estado[0], f"¿{self.acciones_estado[0]} «{self.nombre(fila)}»?"
                                              f"\n\n{self.al_desactivar}"):
            return
        self.poner_estado(id_reg, not activo)
        self.cargar()
        ui.avisar(self, f"{self.nombre(fila)}: {self.estados[1 if activo else 0].lower()}")


class CentrosView(CatalogoView):
    titulo, texto = "Sedes", "Los lugares donde imparte clases"
    nuevo, singular = "Nueva sede", "sede"
    columnas = [("sede", "Sede", 220, "w"), ("inst", "Institución", 220, "w"), ("cuaderno", "Cuaderno Docente", 130, "w")]

    def datos(self):
        return database.obtener_todos_centros()

    def valores(self, f):
        return f[1], f[2] or "", "Sí" if f[8] else ""

    def campos(self, f):
        return [("nombre", "Sede *", "texto", f and f[1], "Ej. CI Nicaragua"),
                ("inst", "Institución *", "texto", f and f[2], "Ej. INATEC"),
                ("cuaderno", "Genera Cuaderno Docente (INATEC)", "casilla", f and f[8], None)]

    def validar(self, d, id_reg):
        if not d["nombre"] or not d["inst"]:
            return "Escriba la sede y la institución."
        if database.verificar_duplicado_centro(d["nombre"], d["inst"], id_reg):
            return f"La sede «{d['nombre']}» de {d['inst']} ya existe."

    def guardar(self, d, id_reg):
        if id_reg:
            database.actualizar_centro(id_reg, d["nombre"], d["inst"], self.usuario_id, d["cuaderno"])
        else:
            database.insertar_centro(d["nombre"], d["inst"], self.usuario_id, d["cuaderno"])

    def poner_estado(self, id_reg, activo):
        (database.activar_centro if activo else database.desactivar_centro)(id_reg, self.usuario_id)


class AniosLectivosView(CatalogoView):
    titulo, texto = "Años lectivos", "El año marcado como actual es el que está en curso"
    nuevo, singular = "Nuevo año", "año lectivo"
    columnas = [("anio", "Año", 120, "w"), ("vigencia", "Vigencia", 160, "w")]

    def acciones(self):
        return [("Marcar como actual", self.marcar_actual)]

    def datos(self):
        return database.obtener_todos_anios()

    def valores(self, f):
        return f[1], "★ Actual" if f[2] else ""

    def campos(self, f):
        return [("anio", "Año *", "texto", f and str(f[1]), f"Cuatro cifras. Ej. {date.today().year}")]

    def validar(self, d, id_reg):
        siguiente = date.today().year + 1  # El curso próximo se prepara antes de que empiece el año
        if not re.fullmatch(r"\d{4}", d["anio"]) or not 2000 <= int(d["anio"]) <= siguiente:
            return f"Escriba un año entre 2000 y {siguiente}."
        if database.verificar_duplicado_anio(d["anio"], id_reg):
            return f"El año {d['anio']} ya existe."

    def guardar(self, d, id_reg):
        if id_reg:
            database.actualizar_anio(id_reg, d["anio"], self.usuario_id)
        else:
            database.insertar_anio(d["anio"], self.usuario_id)

    def poner_estado(self, id_reg, activo):
        (database.activar_anio if activo else database.desactivar_anio)(id_reg, self.usuario_id)

    def marcar_actual(self):
        id_reg = self.tabla.id()
        if id_reg is None or not verificar_permiso(self.usuario_id, "configuracion", "editar"):
            return
        fila = self._filas[id_reg]
        if not fila[3]:
            messagebox.showwarning("Año inactivo", "Active el año antes de marcarlo como actual.")
            return
        database.establecer_anio_actual(id_reg, self.usuario_id)
        self.cargar()
        ui.avisar(self, f"{fila[1]} es el año actual")


class AsignaturasView(CatalogoView):
    titulo, texto = "Asignaturas", "Los cursos o módulos que imparte"
    nuevo, singular = "Nueva asignatura", "asignatura"
    columnas = [("nombre", "Asignatura", 320, "w"), ("codigo", "Código", 120, "w")]

    def datos(self):
        return database.obtener_todas_asignaturas()

    def valores(self, f):
        return f[1], f[2]

    def campos(self, f):
        return [("nombre", "Nombre *", "texto", f and f[1], "Se guarda en mayúsculas"),
                ("codigo", "Código o siglas *", "texto", f and f[2], "Letras y números, hasta 10. Ej. JAVA1")]

    def validar(self, d, id_reg):
        if not d["nombre"] or not d["codigo"]:
            return "Escriba el nombre y el código."
        if not d["codigo"].isalnum() or len(d["codigo"]) > 10:
            return "El código solo lleva letras y números, hasta 10 caracteres."
        if database.verificar_duplicado_asignatura(d["nombre"].upper(), d["codigo"].upper(), id_reg):
            return "Ya existe una asignatura con ese nombre o ese código."

    def guardar(self, d, id_reg):
        nombre, codigo = d["nombre"].upper(), d["codigo"].upper()
        if id_reg:
            database.actualizar_asignatura(id_reg, nombre, codigo, self.usuario_id)
        else:
            database.insertar_asignatura(nombre, codigo, self.usuario_id)

    def poner_estado(self, id_reg, activo):
        (database.activar_asignatura if activo else database.desactivar_asignatura)(id_reg, self.usuario_id)


def leer_hora(texto):
    """'6 pm', '6:30 PM' o '18:00' -> (minutos del día, '06:00 PM'). None si no se entiende."""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*([ap])?\.?\s*(?:m\.?)?", texto.strip().lower())
    if not m:
        return None
    h, minuto, periodo = int(m[1]), int(m[2] or 0), m[3]
    if minuto > 59 or h > 23 or (periodo and not 1 <= h <= 12):
        return None
    if periodo:
        h = h % 12 + (12 if periodo == "p" else 0)
    return h * 60 + minuto, f"{(h % 12) or 12:02d}:{minuto:02d} {'PM' if h >= 12 else 'AM'}"


class TurnosView(CatalogoView):
    titulo, texto = "Turnos", "Los horarios en que imparte clases"
    nuevo, singular = "Nuevo turno", "turno"
    columnas = [("nombre", "Turno", 240, "w"), ("inicio", "Empieza", 120, "w"), ("fin", "Termina", 120, "w")]
    k_estado = 4

    def datos(self):
        return database.obtener_todos_turnos()

    def valores(self, f):
        return f[1], f[2], f[3]

    def campos(self, f):
        return [("nombre", "Nombre *", "texto", f and f[1], "Ej. NOCTURNO. Se guarda en mayúsculas"),
                [("inicio", "Empieza *", "texto", f and f[2], "Ej. 6:00 PM"),
                 ("fin", "Termina *", "texto", f and f[3], "Ej. 8:00 PM")]]

    def validar(self, d, id_reg):
        if not d["nombre"]:
            return "Escriba el nombre del turno."
        inicio, fin = leer_hora(d["inicio"]), leer_hora(d["fin"])
        if not inicio or not fin:
            return "Escriba las horas como 6:00 PM o 18:00."
        if fin[0] <= inicio[0]:
            return "La hora en que termina debe ser posterior a la de inicio."
        if database.verificar_duplicado_turno(d["nombre"].upper(), inicio[1], fin[1], id_reg):
            return "Ya existe ese turno con el mismo horario."

    def guardar(self, d, id_reg):
        datos = d["nombre"].upper(), leer_hora(d["inicio"])[1], leer_hora(d["fin"])[1], self.usuario_id
        if id_reg:
            database.actualizar_turno(id_reg, *datos)
        else:
            database.insertar_turno(*datos)

    def poner_estado(self, id_reg, activo):
        (database.activar_turno if activo else database.desactivar_turno)(id_reg, self.usuario_id)
