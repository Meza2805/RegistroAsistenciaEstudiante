"""Sección Estudiantes: el registro general, con la ficha del estudiante elegido, y los carnets de cada sede."""
import tkinter as tk

import database
from cuaderno.generador import PRESENTE
from views import ficha_estudiante as ficha
from views import tema, ui
from views.carnets_view import CarnetsView
from views.catalogos_view import CatalogoView
from views.permisos import tiene_permiso


class ListaEstudiantes(CatalogoView):
    titulo, texto = "Estudiantes", "Todos los que ha registrado, estén o no en un grupo"
    nuevo, singular = "Nuevo estudiante", "estudiante"
    modulo = "estudiantes"
    columnas = [("est", "Estudiante", 220, "w"), ("doc", "Documento", 138, "w"), ("tel", "Teléfono", 85, "w"),
                ("sexo", "Sexo", 50, "w"), ("grupos", "Grupos", 65, "center")]
    opcionales = "sexo", "tel"
    minimo_larga = 190
    k_estado = 5
    col_estado = auditable = False  # Van en la ficha
    al_desactivar = "Deja de ofrecerse para inscribirlo en grupos. Su asistencia y sus notas se conservan."
    FILTROS = [("todos", "Todos"), ("libres", "Sin grupo"), ("inactivos", "Inactivos"), ("sexo", "Sin sexo"),
               ("tel", "Sin teléfono")]
    avisos = "sexo", "tel"
    ancho_panel = 290
    ayuda_buscar = "Nombre, cédula o teléfono…"

    def __init__(self, parent, usuario_id):
        self._edita = tiene_permiso(usuario_id, "estudiantes", "editar")
        self._ve_grupos = tiene_permiso(usuario_id, "grupos", "ver")
        self._ve_autor = database.obtener_rol_usuario(usuario_id) == "Creador"
        super().__init__(parent, usuario_id)

    # --- lista ---
    def datos(self):
        self._grupos = {}
        for i in database.obtener_inscripciones():
            if i[2] and i[3]:  # Solo los grupos donde está ahora
                self._grupos[i[0]] = self._grupos.get(i[0], 0) + 1
        return sorted(database.obtener_todos_estudiantes(), key=lambda f: ui.normalizar(f"{f[3]} {f[2]}"))

    def filtros_de(self, f):
        if not f[5]:
            return ["inactivos"]
        return [k for k, si in (("libres", f[0] not in self._grupos), ("sexo", not f[11]), ("tel", not f[4])) if si]

    def valores(self, f):
        return (f"{f[3]}, {f[2]}" + ("" if f[5] else "  (inactivo)"), ui.cedula(f[1]), f[4] or "", f[11] or "",
                self._grupos.get(f[0], "—"))

    def nombre(self, f):
        return f"{f[2]} {f[3]}"

    def campos(self, f):
        return ficha.campos(f)

    def pedir_datos(self, titulo, campos, validar):
        return ficha.pedir(self, titulo, campos, validar)

    def validar(self, d, id_reg):
        return ficha.validar(d, self._filas.get(id_reg))

    def guardar(self, d, id_reg):
        return ficha.guardar(d, self._filas.get(id_reg), self.usuario_id)

    def poner_estado(self, id_reg, activo):
        (database.activar_estudiante if activo else database.desactivar_estudiante)(id_reg, self.usuario_id)

    # --- ficha ---
    def detalle(self, f):
        for w in self.panel.winfo_children():
            w.destroy()
        if not f:
            tk.Label(self.panel, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 10), justify="center",
                     text="Elija un estudiante para ver\nsus datos, carnets y grupos." if self._filas else "").pack(expand=True)
            return
        m = tk.Frame(ui.desplazable(self.panel), bg="white", padx=18, pady=16)
        m.pack(fill="both", expand=True)
        ancho = tema.px(self.ancho_panel - 60)
        ui.etiqueta(m, f"{f[2]} {f[3]}", font=(tema.FUENTE, 14, "bold"), wraplength=ancho, justify="left").pack(fill="x")
        ui.ayuda(m, " · ".join(p for p in (ui.cedula(f[1]), next(k for k, v in ficha.SEXOS.items() if v == f[11])
                                           if f[11] else "", "" if f[5] else "Inactivo") if p)).pack(fill="x")

        self._titulo(m, "TELÉFONO")
        if f[4]:
            fila = self._fila(m, "Copiar", lambda: self._copiar(f[4]))
            ui.etiqueta(fila, f[4], font=(tema.FUENTE, 13, "bold")).pack(side="left")
        else:
            fila = self._fila(m, "Agregar" if self._edita else "", self.editar)
            ui.ayuda(fila, "Sin registrar").pack(side="left")
        if f[10]:
            self._titulo(m, "DIRECCIÓN")
            ui.etiqueta(m, f[10], font=(tema.FUENTE, 10), wraplength=ancho, justify="left").pack(fill="x")

        self._titulo(m, "CARNETS")
        for c in (c for c in database.obtener_todos_carnets() if c[7] == f[0]):
            fila = self._fila(m, "Cambiar" if self._edita else "", lambda s=c[8]: self._carnet(f[0], s))
            ui.etiqueta(fila, c[5], font=(tema.FUENTE, 11, "bold")).pack(anchor="w")
            ui.ayuda(fila, ficha.nombre_sede(c[4], c[9])).pack(anchor="w")
        if self._edita:
            self._enlace(m, "＋ Asignar carnet", lambda: self._carnet(f[0])).pack(anchor="w")

        if self._ve_grupos:
            self._titulo(m, "GRUPOS")
            asistencia, inscripciones = database.obtener_asistencia_estudiante(f[0]), database.obtener_inscripciones(f[0])
            for i in inscripciones:
                self._grupo(m, i, asistencia[i[1]], ancho)
            if not inscripciones:
                ui.ayuda(m, "Todavía no está en ningún grupo. Inscríbalo en Grupos → Inscripciones.",
                         wraplength=ancho).pack(fill="x")
        if self._ve_autor:
            for texto, k in (("Registrado", 6), ("Modificado", 8)):
                if f[k]:
                    ui.ayuda(m, f"{texto}: " + " · ".join(p for p in (ui.fecha_corta(f[k]), f[k + 1]) if p)).pack(
                        fill="x", pady=(16 if k == 6 else 0, 0))

    def _grupo(self, m, i, asistencia, ancho):
        fila = self._fila(m, "Abrir" if getattr(self.master.master, "ir_a", None) else "", lambda: self._abrir(i[1]))
        estado = "" if i[2] and i[3] else "Retirado" if not i[2] else "Grupo inactivo"
        ui.etiqueta(fila, i[5], font=(tema.FUENTE, 10, "bold"), fg=tema.GRIS if estado else tema.TINTA,
                    wraplength=ancho - tema.px(60), justify="left").pack(anchor="w")
        ui.ayuda(fila, " · ".join(str(p) for p in (estado, i[6], i[7], i[8], i[9]) if p),
                 wraplength=ancho - tema.px(60)).pack(anchor="w")
        clases = asistencia["clases"]
        if clases:
            asistio = sum(asistencia.get(e, 0) for e in PRESENTE)
            c = tk.Canvas(fila, height=5, width=ancho - tema.px(60), bg="#e8edf1", highlightthickness=0)
            c.pack(anchor="w", pady=(4, 0))
            c.create_rectangle(0, 0, (ancho - tema.px(60)) * asistio / clases, 6, width=0,
                               fill="#a9b4bd" if estado else tema.PRIMARIO)
            ui.ayuda(fila, f"Asistió a {asistio} de {clases} clases").pack(anchor="w")

    @staticmethod
    def _titulo(m, texto):
        ui.etiqueta(m, texto, font=(tema.FUENTE, 8, "bold"), fg=tema.GRIS).pack(fill="x", pady=(16, 4))

    @staticmethod
    def _enlace(m, texto, comando):
        return tk.Button(m, text=texto, command=comando, bg="white", fg=tema.PRIMARIO, activebackground="white", relief="flat",
                         bd=0, padx=0, font=(tema.FUENTE, 9, "bold"), cursor="hand2")

    def _fila(self, m, accion, comando):
        """Renglón con su acción a la derecha. Devuelve el marco de la izquierda."""
        fila = tk.Frame(m, bg="white")
        fila.pack(fill="x", pady=(0, 10))
        if accion:
            self._enlace(fila, accion, comando).pack(side="right", anchor="n")
        izq = tk.Frame(fila, bg="white")
        izq.pack(side="left", fill="x", expand=True)
        return izq

    def _copiar(self, telefono):
        self.clipboard_clear()
        self.clipboard_append(telefono)
        ui.avisar(self, "Teléfono copiado")

    def _carnet(self, id_est, id_centro=None):
        if ficha.pedir_carnet(self, id_est, id_centro, cambiar=id_centro is not None):
            self.detalle(self._filas[id_est])
            ui.avisar(self, "Carnet guardado")

    def _abrir(self, id_grupo):
        ui.Sesion.grupo = id_grupo
        self.master.master.ir_a("groups", 1)


class EstudiantesView(ui.SeccionesView):
    titulo = "ESTUDIANTES"
    SECCIONES = [("Registro", "registro", ListaEstudiantes, None), ("Carnets por sede", "carnets", CarnetsView, None)]
