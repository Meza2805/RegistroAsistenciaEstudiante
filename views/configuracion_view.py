from views import ui
from views.catalogos_view import AniosLectivosView, AsignaturasView, CentrosView, TurnosView
from views.roles_view import RolesView
from views.usuarios_view import UsuariosView


class ConfiguracionView(ui.SeccionesView):
    titulo = "CONFIGURACIÓN"
    SECCIONES = [
        ("Sedes", "centros", CentrosView, "configuracion"),
        ("Años lectivos", "anios", AniosLectivosView, "configuracion"),
        ("Asignaturas", "materias", AsignaturasView, "configuracion"),
        ("Turnos", "turnos", TurnosView, "configuracion"),
        ("Roles y permisos", "roles", RolesView, "roles"),
        ("Usuarios y mi cuenta", "usuarios", UsuariosView, None),  # Para todos: incluye "Mi cuenta"
    ]
