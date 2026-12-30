import database
from views import ui
from views.catalogos_view import AniosLectivosView, AsignaturasView, CentrosView, TurnosView
from views.copia_view import CopiaView
from views.horario_view import HorarioOpcionView
from views.roles_view import RolesView
from views.usuarios_view import MiCuentaView, UsuariosView


class ConfiguracionView(ui.SeccionesView):
    titulo = "CONFIGURACIÓN"
    SECCIONES = [
        ("Sedes", "centros", CentrosView, "configuracion"),
        ("Años lectivos", "anios", AniosLectivosView, "configuracion"),
        ("Asignaturas", "materias", AsignaturasView, "configuracion"),
        ("Turnos", "turnos", TurnosView, "configuracion"),
        ("Horario de la escuela", "horario", HorarioOpcionView, "configuracion"),
        ("Usuarios", "usuarios", UsuariosView, "usuarios"),
        ("Roles y permisos", "roles", RolesView, "roles"),
        ("Mi cuenta", "cuenta", MiCuentaView, None),
    ]
    APARTADOS = {"centros": "SUS CLASES", "anios": "SUS CLASES", "materias": "SUS CLASES", "turnos": "SUS CLASES",
                 "horario": "OPCIONAL",
                 "usuarios": "ACCESO", "roles": "ACCESO", "cuenta": "ACCESO", "copia": "SUS DATOS"}

    def __init__(self, parent, usuario_id):
        if database.obtener_rol_usuario(usuario_id) == "Creador":  # La copia lleva los datos de todos
            self.SECCIONES = self.SECCIONES + [("Copia de seguridad", "copia", CopiaView, None)]
        super().__init__(parent, usuario_id)
