import database
from views import ficha_estudiante as ficha
from views import ui
from views.catalogos_view import CatalogoView


class ListaEstudiantes(CatalogoView):
    titulo, texto = "Estudiantes", "Registro general. Para inscribirlos en un grupo vaya a Grupos → Inscripciones"
    nuevo, singular = "Nuevo estudiante", "estudiante"
    modulo = "estudiantes"
    columnas = [("doc", "Documento", 150, "w"), ("apellidos", "Apellidos", 200, "w"), ("nombres", "Nombres", 200, "w"),
                ("sexo", "Sexo", 60, "w"), ("tel", "Teléfono", 100, "w")]
    k_estado = 5
    al_desactivar = "Deja de ofrecerse para inscribirlo en grupos. Su asistencia y sus notas se conservan."

    def datos(self):
        return sorted(database.obtener_todos_estudiantes(), key=lambda f: ui.normalizar(f"{f[3]} {f[2]}"))

    def valores(self, f):
        return ui.cedula(f[1]), f[3], f[2], f[11] or "", f[4] or ""

    def nombre(self, f):
        return f"{f[2]} {f[3]}"

    def campos(self, f):
        return ficha.campos(f)

    def pedir_datos(self, titulo, campos, validar):
        return ficha.pedir(self, titulo, campos, validar)

    def validar(self, d, id_reg):
        return ficha.validar(d, self._filas.get(id_reg))

    def guardar(self, d, id_reg):
        ficha.guardar(d, self._filas.get(id_reg), self.usuario_id)

    def poner_estado(self, id_reg, activo):
        (database.activar_estudiante if activo else database.desactivar_estudiante)(id_reg, self.usuario_id)


class CarnetsView(CatalogoView):
    titulo, texto = "Carnets por sede", "El número de carnet que cada institución da a sus estudiantes"
    nuevo, singular = "Asignar carnet", "carnet"
    modulo = "estudiantes"
    columnas = [("doc", "Documento", 150, "w"), ("est", "Estudiante", 260, "w"), ("sede", "Sede", 220, "w"),
                ("carnet", "Carnet", 140, "w")]
    k_estado = None
    auditable = False

    def datos(self):
        return sorted(database.obtener_todos_carnets(), key=lambda f: ui.normalizar(f"{f[3]} {f[2]}"))

    def valores(self, f):
        return ui.cedula(f[1]), f"{f[3]}, {f[2]}", self._sede(f[4], f[9]), f[5]

    @staticmethod
    def _sede(nombre, institucion):
        return " · ".join(p for p in (nombre, institucion) if p)

    def campos(self, f):
        self._sedes = {self._sede(c[1], c[2]): c[0] for c in database.obtener_todos_centros()
                       if c[3] or (f and c[0] == f[8])}
        sede = next((k for k, v in self._sedes.items() if f and v == f[8]), "")
        if f:  # El carnet es de quien es: solo cambian la sede y el número
            texto = f"{f[3]}, {f[2]}"
            self._estudiantes = {texto: f[7]}
            est = ("est", "Estudiante", "fijo", texto, None)
        else:
            self._estudiantes = {f"{e[3]}, {e[2]}  ({ui.cedula(e[1])})": e[0]
                                 for e in database.obtener_todos_estudiantes() if e[5]}
            est = ("est", "Estudiante *", "buscar", "", sorted(self._estudiantes, key=ui.normalizar))
        return [est, ("sede", "Sede *", "combo", sede or (next(iter(self._sedes)) if len(self._sedes) == 1 else ""),
                      list(self._sedes)),
                ("carnet", "Número de carnet *", "texto", f and f[5], None)]

    def validar(self, d, id_reg):
        id_est, id_centro, carnet = self._estudiantes.get(d["est"]), self._sedes.get(d["sede"]), d["carnet"].upper()
        if not id_est:
            return "Elija un estudiante de la lista."
        if not id_centro or not carnet:
            return "Elija la sede y escriba el número de carnet."
        if database.verificar_asignacion_existente(id_est, id_centro, id_reg):
            return "Este estudiante ya tiene un carnet en esa sede."
        if database.verificar_carnet_duplicado(id_centro, carnet, id_reg):
            return f"El carnet {carnet} ya es de otro estudiante de esa sede."

    def guardar(self, d, id_reg):
        id_centro, carnet = self._sedes[d["sede"]], d["carnet"].upper()
        if id_reg:
            return database.actualizar_carnet_centro(id_reg, id_centro, carnet)
        return database.asignar_carnet_centro(self._estudiantes[d["est"]], id_centro, carnet)


class EstudiantesView(ui.SeccionesView):
    titulo = "ESTUDIANTES"
    SECCIONES = [("Registro", "registro", ListaEstudiantes, None), ("Carnets por sede", "carnets", CarnetsView, None)]
