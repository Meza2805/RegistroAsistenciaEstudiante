from tkinter import messagebox
import database

ACCIONES = {"ver": "ver", "editar": "crear o modificar", "eliminar": "desactivar o eliminar"}

MODULOS = {"asistencia": "Asistencia", "grupos": "Grupos", "estudiantes": "Estudiantes",
           "configuracion": "Configuración", "usuarios": "Usuarios", "roles": "Roles", "horario": "Horario"}


def tiene_permiso(id_usuario, modulo, accion):
    """Consulta en vivo los permisos del rol del usuario (accion: ver | editar | eliminar)."""
    return bool(database.obtener_permisos_usuario(id_usuario)[modulo][accion])


def verificar_permiso(id_usuario, modulo, accion):
    """Igual que tiene_permiso, pero avisa al usuario si no lo tiene."""
    if tiene_permiso(id_usuario, modulo, accion):
        return True
    messagebox.showwarning("Acceso denegado",
                           f"Su rol no tiene permiso para {ACCIONES[accion]} "
                           f"en el módulo '{modulo.capitalize()}'.")
    return False
