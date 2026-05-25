import sqlite3
import os
import hashlib
from datetime import datetime


# =============================================================================
# SEGURIDAD - HASHING DE CONTRASEÑAS
# =============================================================================

def hashear_password(password: str) -> str:
    """
    Convierte una contraseña en texto plano a un hash SHA-256.
    Usa un salt fijo por aplicación + el propio texto para mayor seguridad local.
    """
    SALT = "SPAE_RafaelTeach_2024"  # Salt interno de la app
    texto = f"{SALT}{password}{SALT}"
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def es_hash(valor: str) -> bool:
    """Detecta si un string ya es un hash SHA-256 (64 chars hexadecimales)."""
    return len(valor) == 64 and all(c in "0123456789abcdef" for c in valor.lower())

DB_NAME = "asistencia_escolar.db"

def obtener_conexion():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def inicializar_db(recrear=False):
    """
    Inicializa la estructura de la base de datos.
    Si recrear es True, elimina el archivo físico para empezar de cero.
    """
    if recrear and os.path.exists(DB_NAME):
        try:
            os.remove(DB_NAME)
            print(">>> Base de datos eliminada y recreada exitosamente.")
        except PermissionError:
            print(">>> Error: No se pudo eliminar la DB. Asegúrate de que la app esté cerrada.")

    conn = obtener_conexion()
    cursor = conn.cursor()

    # --- TABLA: USUARIOS ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Usuarios (
        id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        email TEXT UNIQUE,
        p_nombre TEXT,
        p_apellido TEXT,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT
    )''')

    # --- TABLA: ROLES ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Roles (
        id_rol INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre_rol TEXT UNIQUE NOT NULL,
        descripcion TEXT,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT
    )''')

    # --- TABLA: USUARIO ROLES ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS UsuarioRoles (
        id_usuario_rol INTEGER PRIMARY KEY AUTOINCREMENT,
        id_usuario INTEGER,
        id_rol INTEGER,
        fecha_asignacion TEXT,
        FOREIGN KEY (id_usuario) REFERENCES Usuarios(id_usuario),
        FOREIGN KEY (id_rol) REFERENCES Roles(id_rol)
    )''')

    # --- TABLA: CENTROS ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Centros (
        id_centro INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre_centro TEXT NOT NULL,
        universidad_inst TEXT,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT,
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario),
        UNIQUE(nombre_centro, universidad_inst)
    )''')

    # --- TABLA: AÑOS LECTIVOS ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Anios_Lectivos (
        id_anio INTEGER PRIMARY KEY AUTOINCREMENT,
        etiqueta TEXT UNIQUE NOT NULL,
        activo INTEGER DEFAULT 0,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT,
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario)
    )''')

    # --- TABLA: FACULTADES ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Facultades (
        id_facultad INTEGER PRIMARY KEY AUTOINCREMENT,
        id_centro INTEGER,
        nombre_facultad TEXT NOT NULL,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT,
        FOREIGN KEY (id_centro) REFERENCES Centros(id_centro),
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario)
    )''')

    # --- TABLA: ASIGNATURAS ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Asignaturas (
        id_asignatura INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre_asignatura TEXT UNIQUE NOT NULL,
        codigo_asignatura TEXT UNIQUE,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT,
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario)
    )''')

    # --- TABLA: TURNOS ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Turnos (
        id_turno INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre_turno TEXT NOT NULL,
        hora_inicio TEXT NOT NULL,
        hora_fin TEXT NOT NULL,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT,
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario),
        UNIQUE(nombre_turno, hora_inicio, hora_fin)
    )''')

    # --- TABLA: ESTUDIANTES (Datos Maestros) ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Estudiantes (
        id_estudiante INTEGER PRIMARY KEY AUTOINCREMENT,
        dni TEXT UNIQUE NOT NULL, 
        nombres TEXT NOT NULL,
        apellidos TEXT NOT NULL,
        fecha_nacimiento TEXT,
        direccion TEXT,
        telefono TEXT,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT,
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario)
    )''')

    # --- TABLA: SESIONES DE ASISTENCIA ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS SesionesAsistencia (
        id_sesion INTEGER PRIMARY KEY AUTOINCREMENT,
        id_grupo INTEGER NOT NULL,
        fecha TEXT NOT NULL,
        observaciones TEXT,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        FOREIGN KEY (id_grupo) REFERENCES Grupos(id_grupo),
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario),
        UNIQUE(id_grupo, fecha)
    )''')

    # --- TABLA: DETALLE DE ASISTENCIA ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS DetalleAsistencia (
        id_detalle INTEGER PRIMARY KEY AUTOINCREMENT,
        id_sesion INTEGER NOT NULL,
        id_estudiante INTEGER NOT NULL,
        estado_asistencia TEXT NOT NULL DEFAULT 'A',
        observacion TEXT,
        FOREIGN KEY (id_sesion) REFERENCES SesionesAsistencia(id_sesion),
        FOREIGN KEY (id_estudiante) REFERENCES Estudiantes(id_estudiante),
        UNIQUE(id_sesion, id_estudiante)
    )''')

    # --- TABLA: PERMISOS POR ROL ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Permisos (
        id_permiso      INTEGER PRIMARY KEY AUTOINCREMENT,
        id_rol          INTEGER NOT NULL,
        modulo          TEXT NOT NULL,
        puede_ver       INTEGER DEFAULT 0,
        puede_editar    INTEGER DEFAULT 0,
        puede_eliminar  INTEGER DEFAULT 0,
        FOREIGN KEY (id_rol) REFERENCES Roles(id_rol),
        UNIQUE(id_rol, modulo)
    )''')

    # --- TABLA: GRUPOS ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Grupos (
        id_grupo INTEGER PRIMARY KEY AUTOINCREMENT,
        id_asignatura INTEGER NOT NULL,
        id_centro INTEGER NOT NULL,
        id_anio INTEGER NOT NULL,
        id_turno INTEGER NOT NULL,
        estado INTEGER DEFAULT 1,
        usuario_crea INTEGER,
        fecha_creacion TEXT,
        usuario_modifica INTEGER,
        fecha_modificacion TEXT,
        FOREIGN KEY (id_asignatura) REFERENCES Asignaturas(id_asignatura),
        FOREIGN KEY (id_centro) REFERENCES Centros(id_centro),
        FOREIGN KEY (id_anio) REFERENCES Anios_Lectivos(id_anio),
        FOREIGN KEY (id_turno) REFERENCES Turnos(id_turno),
        FOREIGN KEY (usuario_crea) REFERENCES Usuarios(id_usuario),
        UNIQUE(id_asignatura, id_centro, id_anio, id_turno)
    )''')

    # --- TABLA: GRUPO_ESTUDIANTES (Inscripciones) ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS GrupoEstudiantes (
        id_inscripcion INTEGER PRIMARY KEY AUTOINCREMENT,
        id_grupo INTEGER NOT NULL,
        id_estudiante INTEGER NOT NULL,
        fecha_inscripcion TEXT,
        estado INTEGER DEFAULT 1,
        FOREIGN KEY (id_grupo) REFERENCES Grupos(id_grupo),
        FOREIGN KEY (id_estudiante) REFERENCES Estudiantes(id_estudiante),
        UNIQUE(id_grupo, id_estudiante)
    )''')

    # --- TABLA: ESTUDIANTE_CENTROS (Carnets por Centro) ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS EstudianteCentros (
        id_est_centro INTEGER PRIMARY KEY AUTOINCREMENT,
        id_estudiante INTEGER,
        id_centro INTEGER,
        num_carnet TEXT NOT NULL,
        fecha_registro TEXT,
        estado INTEGER DEFAULT 1,
        FOREIGN KEY (id_estudiante) REFERENCES Estudiantes(id_estudiante),
        FOREIGN KEY (id_centro) REFERENCES Centros(id_centro),
        UNIQUE(id_centro, num_carnet),
        UNIQUE(id_estudiante, id_centro) -- Un alumno no puede tener 2 carnets en la misma sede
    )''')

    # --- SEMILLAS ---
    cursor.execute("INSERT OR IGNORE INTO Roles (nombre_rol, descripcion) VALUES ('Admin', 'Acceso total')")
    cursor.execute("INSERT OR IGNORE INTO Roles (nombre_rol, descripcion) VALUES ('Docente', 'Gestión de asistencia')")
    cursor.execute("INSERT OR IGNORE INTO Roles (nombre_rol, descripcion) VALUES ('Creador', 'Nivel máximo de acceso al sistema')")
    
    fecha_hoy = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    password_hasheada = hashear_password("Mezapineda1993#$%")
    cursor.execute('''INSERT OR IGNORE INTO Usuarios (username, password_hash, email, p_nombre, estado, fecha_creacion) 
                      VALUES ('RafaelTeach', ?, 'rafael@teach.com', 'Rafael Meza', 1, ?)''', (password_hasheada, fecha_hoy,))
    
    cursor.execute('''INSERT OR IGNORE INTO UsuarioRoles (id_usuario, id_rol, fecha_asignacion)
                      SELECT u.id_usuario, r.id_rol, ? FROM Usuarios u, Roles r 
                      WHERE u.username = 'RafaelTeach' AND r.nombre_rol = 'Creador' ''', (fecha_hoy,))

    # --- SEMILLAS: PERMISOS POR ROL ---
    MODULOS = ["configuracion", "estudiantes", "grupos", "asistencia", "usuarios", "roles"]

    def seed_permisos(nombre_rol, ver, editar, eliminar):
        cursor.execute("SELECT id_rol FROM Roles WHERE nombre_rol=?", (nombre_rol,))
        row = cursor.fetchone()
        if not row:
            return
        id_rol = row[0]
        for mod in MODULOS:
            v = 1 if mod in ver else 0
            e = 1 if mod in editar else 0
            d = 1 if mod in eliminar else 0
            cursor.execute('''INSERT OR IGNORE INTO Permisos (id_rol, modulo, puede_ver, puede_editar, puede_eliminar)
                              VALUES (?, ?, ?, ?, ?)''', (id_rol, mod, v, e, d))

    seed_permisos("Docente",
        ver=["estudiantes", "grupos", "asistencia"],
        editar=["asistencia"],
        eliminar=[])

    seed_permisos("Admin",
        ver=MODULOS,
        editar=["configuracion", "estudiantes", "grupos", "asistencia", "usuarios"],
        eliminar=["estudiantes", "grupos", "asistencia"])

    seed_permisos("Creador",
        ver=MODULOS,
        editar=MODULOS,
        eliminar=MODULOS)

    conn.commit()
    conn.close()

# --- SEGURIDAD ---
def login_usuario(username, password):
    """
    Autentica un usuario. Compara el hash de la contraseña ingresada
    contra el hash almacenado en la base de datos.
    Incluye migración automática si encuentra una contraseña en texto plano.
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id_usuario, p_nombre, password_hash FROM Usuarios WHERE username = ? AND estado = 1",
        (username,)
    )
    user = cursor.fetchone()

    if not user:
        conn.close()
        return None

    id_usuario, p_nombre, password_hash_db = user

    # --- Migración automática de contraseñas legacy (texto plano) ---
    if not es_hash(password_hash_db):
        # La contraseña en DB es texto plano (instalación antigua)
        if password == password_hash_db:
            # Credenciales correctas → migrar al hash
            nuevo_hash = hashear_password(password)
            cursor.execute(
                "UPDATE Usuarios SET password_hash = ? WHERE id_usuario = ?",
                (nuevo_hash, id_usuario)
            )
            conn.commit()
            conn.close()
            return (id_usuario, p_nombre)
        else:
            conn.close()
            return None

    # --- Flujo normal: comparar hash ---
    hash_ingresado = hashear_password(password)
    conn.close()
    if hash_ingresado == password_hash_db:
        return (id_usuario, p_nombre)
    return None


def cambiar_password(id_usuario, password_nueva):
    """Guarda una nueva contraseña hasheada para el usuario indicado."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    nuevo_hash = hashear_password(password_nueva)
    cursor.execute(
        "UPDATE Usuarios SET password_hash = ?, fecha_modificacion = ? WHERE id_usuario = ?",
        (nuevo_hash, ahora, id_usuario)
    )
    conn.commit()
    conn.close()


def migrar_passwords_planas():
    """
    Utilidad de mantenimiento: recorre todos los usuarios y hashea
    las contraseñas que aún estén en texto plano.
    Llámala una sola vez si tenías una DB con contraseñas sin hashear.
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_usuario, password_hash FROM Usuarios")
    usuarios = cursor.fetchall()
    migrados = 0
    for id_u, pwd in usuarios:
        if not es_hash(pwd):
            nuevo_hash = hashear_password(pwd)
            cursor.execute(
                "UPDATE Usuarios SET password_hash = ? WHERE id_usuario = ?",
                (nuevo_hash, id_u)
            )
            migrados += 1
    conn.commit()
    conn.close()
    print(f">>> Migración completa: {migrados} contraseña(s) hasheada(s).")

def obtener_rol_usuario(id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT r.nombre_rol FROM Roles r JOIN UsuarioRoles ur ON r.id_rol = ur.id_rol WHERE ur.id_usuario = ?''', (id_usuario,))
    rol = cursor.fetchone()
    conn.close()
    return rol[0] if rol else "Docente"

# --- CRUD CENTROS ---
def insertar_centro(nombre, universidad, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('INSERT INTO Centros (nombre_centro, universidad_inst, usuario_crea, fecha_creacion) VALUES (?, ?, ?, ?)', (nombre, universidad, id_usuario, ahora))
    conn.commit()
    conn.close()

def actualizar_centro(id_centro, nombre, universidad, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Centros SET nombre_centro=?, universidad_inst=?, usuario_modifica=?, fecha_modificacion=? WHERE id_centro=?', (nombre, universidad, id_usuario, ahora, id_centro))
    conn.commit()
    conn.close()

def obtener_todos_centros():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('SELECT c.id_centro, c.nombre_centro, c.universidad_inst, c.estado, c.fecha_creacion, u1.username, c.fecha_modificacion, u2.username FROM Centros c LEFT JOIN Usuarios u1 ON c.usuario_crea = u1.id_usuario LEFT JOIN Usuarios u2 ON c.usuario_modifica = u2.id_usuario')
    datos = cursor.fetchall()
    conn.close()
    return datos

def desactivar_centro(id_c, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Centros SET estado=0, usuario_modifica=?, fecha_modificacion=? WHERE id_centro=?', (id_u, ahora, id_c))
    conn.commit()
    conn.close()

def activar_centro(id_c, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Centros SET estado=1, usuario_modifica=?, fecha_modificacion=? WHERE id_centro=?', (id_u, ahora, id_c))
    conn.commit()
    conn.close()

def verificar_duplicado_centro(nombre, uni, excluir_id=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('SELECT COUNT(*) FROM Centros WHERE nombre_centro=? AND universidad_inst=? AND id_centro!=?', (nombre, uni, excluir_id))
    else:
        cursor.execute('SELECT COUNT(*) FROM Centros WHERE nombre_centro=? AND universidad_inst=?', (nombre, uni))
    existe = cursor.fetchone()[0] > 0
    conn.close()
    return existe

# --- CRUD AÑOS LECTIVOS ---
def obtener_todos_anios():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('SELECT a.id_anio, a.etiqueta, a.activo, a.estado, a.fecha_creacion, u1.username, a.fecha_modificacion, u2.username FROM Anios_Lectivos a LEFT JOIN Usuarios u1 ON a.usuario_crea = u1.id_usuario LEFT JOIN Usuarios u2 ON a.usuario_modifica = u2.id_usuario')
    datos = cursor.fetchall()
    conn.close()
    return datos

def insertar_anio(etiq, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('INSERT INTO Anios_Lectivos (etiqueta, usuario_crea, fecha_creacion, estado) VALUES (?, ?, ?, 1)', (etiq, id_u, ahora))
    conn.commit()
    conn.close()

def actualizar_anio(id_a, etiq, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Anios_Lectivos SET etiqueta=?, usuario_modifica=?, fecha_modificacion=? WHERE id_anio=?', (etiq, id_u, ahora, id_a))
    conn.commit()
    conn.close()

def desactivar_anio(id_a, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Anios_Lectivos SET estado=0, usuario_modifica=?, fecha_modificacion=? WHERE id_anio=?', (id_u, ahora, id_a))
    conn.commit()
    conn.close()

def activar_anio(id_a, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Anios_Lectivos SET estado=1, usuario_modifica=?, fecha_modificacion=? WHERE id_anio=?', (id_u, ahora, id_a))
    conn.commit()
    conn.close()

def establecer_anio_actual(id_a, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Anios_Lectivos SET activo = 0')
    cursor.execute('UPDATE Anios_Lectivos SET activo = 1, usuario_modifica=?, fecha_modificacion=? WHERE id_anio=?', (id_u, ahora, id_a))
    conn.commit()
    conn.close()

def verificar_duplicado_anio(etiq, excluir_id=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('SELECT COUNT(*) FROM Anios_Lectivos WHERE etiqueta=? AND id_anio!=?', (etiq, excluir_id))
    else:
        cursor.execute('SELECT COUNT(*) FROM Anios_Lectivos WHERE etiqueta=?', (etiq,))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res

# --- CRUD ASIGNATURAS ---
def obtener_todas_asignaturas():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT a.id_asignatura, a.nombre_asignatura, a.codigo_asignatura, a.estado, 
                             a.fecha_creacion, u1.username, a.fecha_modificacion, u2.username 
                      FROM Asignaturas a 
                      LEFT JOIN Usuarios u1 ON a.usuario_crea = u1.id_usuario 
                      LEFT JOIN Usuarios u2 ON a.usuario_modifica = u2.id_usuario''')
    datos = cursor.fetchall()
    conn.close()
    return datos

def insertar_asignatura(nom, cod, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('INSERT INTO Asignaturas (nombre_asignatura, codigo_asignatura, usuario_crea, fecha_creacion) VALUES (?, ?, ?, ?)', (nom, cod, id_u, ahora))
    conn.commit()
    conn.close()

def actualizar_asignatura(id_as, nom, cod, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Asignaturas SET nombre_asignatura=?, codigo_asignatura=?, usuario_modifica=?, fecha_modificacion=? WHERE id_asignatura=?', (nom, cod, id_u, ahora, id_as))
    conn.commit()
    conn.close()

def desactivar_asignatura(id_as, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Asignaturas SET estado=0, usuario_modifica=?, fecha_modificacion=? WHERE id_asignatura=?', (id_u, ahora, id_as))
    conn.commit()
    conn.close()

def activar_asignatura(id_as, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Asignaturas SET estado=1, usuario_modifica=?, fecha_modificacion=? WHERE id_asignatura=?', (id_u, ahora, id_as))
    conn.commit()
    conn.close()

def verificar_duplicado_asignatura(nom, cod, excluir_id=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('SELECT COUNT(*) FROM Asignaturas WHERE (nombre_asignatura=? OR codigo_asignatura=?) AND id_asignatura!=?', (nom, cod, excluir_id))
    else:
        cursor.execute('SELECT COUNT(*) FROM Asignaturas WHERE nombre_asignatura=? OR codigo_asignatura=?', (nom, cod))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res

# --- CRUD TURNOS ---
def obtener_todos_turnos():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT t.id_turno, t.nombre_turno, t.hora_inicio, t.hora_fin, t.estado, 
                             t.fecha_creacion, u1.username, t.fecha_modificacion, u2.username 
                      FROM Turnos t 
                      LEFT JOIN Usuarios u1 ON t.usuario_crea = u1.id_usuario 
                      LEFT JOIN Usuarios u2 ON t.usuario_modifica = u2.id_usuario''')
    datos = cursor.fetchall()
    conn.close()
    return datos

def insertar_turno(nom, ini, fin, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('INSERT INTO Turnos (nombre_turno, hora_inicio, hora_fin, usuario_crea, fecha_creacion) VALUES (?, ?, ?, ?, ?)', (nom, ini, fin, id_u, ahora))
    conn.commit()
    conn.close()

def actualizar_turno(id_t, nom, ini, fin, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Turnos SET nombre_turno=?, hora_inicio=?, hora_fin=?, usuario_modifica=?, fecha_modificacion=? WHERE id_turno=?', (nom, ini, fin, id_u, ahora, id_t))
    conn.commit()
    conn.close()

def desactivar_turno(id_t, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Turnos SET estado=0, usuario_modifica=?, fecha_modificacion=? WHERE id_turno=?', (id_u, ahora, id_t))
    conn.commit()
    conn.close()

def activar_turno(id_t, id_u):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Turnos SET estado=1, usuario_modifica=?, fecha_modificacion=? WHERE id_turno=?', (id_u, ahora, id_t))
    conn.commit()
    conn.close()

def verificar_duplicado_turno(nom, ini, fin, excluir_id=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('''SELECT COUNT(*) FROM Turnos 
                          WHERE nombre_turno=? AND hora_inicio=? AND hora_fin=? AND id_turno!=?''', 
                       (nom, ini, fin, excluir_id))
    else:
        cursor.execute('''SELECT COUNT(*) FROM Turnos 
                          WHERE nombre_turno=? AND hora_inicio=? AND hora_fin=?''', 
                       (nom, ini, fin))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res

# --- CRUD ESTUDIANTES ---

def obtener_todos_estudiantes():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT e.id_estudiante, e.dni, e.nombres, e.apellidos, e.telefono, e.estado,
                             e.fecha_creacion, u1.username, e.fecha_modificacion, u2.username, e.direccion
                      FROM Estudiantes e
                      LEFT JOIN Usuarios u1 ON e.usuario_crea = u1.id_usuario
                      LEFT JOIN Usuarios u2 ON e.usuario_modifica = u2.id_usuario''')
    datos = cursor.fetchall()
    conn.close()
    return datos

def insertar_estudiante(dni, nom, ape, fecha_nac, dir, tel, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('''INSERT INTO Estudiantes (dni, nombres, apellidos, fecha_nacimiento, direccion, telefono, usuario_crea, fecha_creacion)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?)''', (dni, nom, ape, fecha_nac, dir, tel, id_usuario, ahora))
    id_est = cursor.lastrowid
    conn.commit()
    conn.close()
    return id_est

def actualizar_estudiante(id_est, dni, nom, ape, dir, tel, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('''UPDATE Estudiantes 
                      SET dni=?, nombres=?, apellidos=?, direccion=?, telefono=?, usuario_modifica=?, fecha_modificacion=?
                      WHERE id_estudiante=?''', (dni, nom, ape, dir, tel, id_usuario, ahora, id_est))
    conn.commit()
    conn.close()

def desactivar_estudiante(id_est, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Estudiantes SET estado=0, usuario_modifica=?, fecha_modificacion=? WHERE id_estudiante=?', (id_usuario, ahora, id_est))
    conn.commit()
    conn.close()

def activar_estudiante(id_est, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Estudiantes SET estado=1, usuario_modifica=?, fecha_modificacion=? WHERE id_estudiante=?', (id_usuario, ahora, id_est))
    conn.commit()
    conn.close()

def asignar_carnet_centro(id_estudiante, id_centro, num_carnet):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''INSERT INTO EstudianteCentros (id_estudiante, id_centro, num_carnet, fecha_registro)
                          VALUES (?, ?, ?, ?)''', (id_estudiante, id_centro, num_carnet, ahora))
        conn.commit()
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()
    return True
def obtener_todos_carnets():
    conn = obtener_conexion()
    cursor = conn.cursor()
    # Se agregó c.universidad_inst para poder ver el nombre completo del colegio
    cursor.execute('''SELECT ec.id_est_centro, e.dni, e.nombres, e.apellidos, c.nombre_centro, ec.num_carnet, ec.estado, e.id_estudiante, c.id_centro, c.universidad_inst
                      FROM EstudianteCentros ec
                      JOIN Estudiantes e ON ec.id_estudiante = e.id_estudiante
                      JOIN Centros c ON ec.id_centro = c.id_centro''')
    datos = cursor.fetchall()
    conn.close()
    return datos

def actualizar_carnet_centro(id_ec, id_centro, num_carnet):
    conn = obtener_conexion()
    cursor = conn.cursor()
    try:
        cursor.execute('''UPDATE EstudianteCentros 
                          SET id_centro=?, num_carnet=? 
                          WHERE id_est_centro=?''', (id_centro, num_carnet, id_ec))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False # Falla si el carnet ya existe en ese centro
    finally:
        conn.close()

def desactivar_carnet_centro(id_ec):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('UPDATE EstudianteCentros SET estado=0 WHERE id_est_centro=?', (id_ec,))
    conn.commit()
    conn.close()


def verificar_asignacion_existente(id_estudiante, id_centro, excluir_id=None):
    """Verifica si el estudiante ya tiene un carnet en ese centro"""
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('''SELECT COUNT(*) FROM EstudianteCentros 
                          WHERE id_estudiante=? AND id_centro=? AND id_est_centro!=?''', 
                       (id_estudiante, id_centro, excluir_id))
    else:
        cursor.execute('''SELECT COUNT(*) FROM EstudianteCentros 
                          WHERE id_estudiante=? AND id_centro=?''', 
                       (id_estudiante, id_centro))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res

def verificar_carnet_duplicado(id_centro, num_carnet, excluir_id=None):
    """Verifica si el número de carnet ya está usado en ese centro"""
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('''SELECT COUNT(*) FROM EstudianteCentros 
                          WHERE id_centro=? AND num_carnet=? AND id_est_centro!=?''', 
                       (id_centro, num_carnet, excluir_id))
    else:
        cursor.execute('''SELECT COUNT(*) FROM EstudianteCentros 
                          WHERE id_centro=? AND num_carnet=?''', 
                       (id_centro, num_carnet))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res    


# --- CRUD ASISTENCIA ---

def crear_sesion(id_grupo, fecha, observaciones, id_usuario):
    """Crea una nueva sesión de asistencia. Retorna id_sesion o None si ya existe."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''INSERT INTO SesionesAsistencia
            (id_grupo, fecha, observaciones, usuario_crea, fecha_creacion)
            VALUES (?, ?, ?, ?, ?)''',
            (id_grupo, fecha, observaciones, id_usuario, ahora))
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def obtener_sesion(id_grupo, fecha):
    """Busca una sesión existente para ese grupo y fecha."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT id_sesion, observaciones FROM SesionesAsistencia
                      WHERE id_grupo=? AND fecha=?''', (id_grupo, fecha))
    row = cursor.fetchone()
    conn.close()
    return row  # (id_sesion, observaciones) o None


def guardar_detalle_asistencia(id_sesion, registros):
    """
    registros: lista de (id_estudiante, estado_asistencia, observacion)
    Usa INSERT OR REPLACE para soportar correcciones.
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    for id_est, estado, obs in registros:
        cursor.execute('''INSERT INTO DetalleAsistencia
            (id_sesion, id_estudiante, estado_asistencia, observacion)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id_sesion, id_estudiante)
            DO UPDATE SET estado_asistencia=excluded.estado_asistencia,
                          observacion=excluded.observacion''',
            (id_sesion, id_est, estado, obs))
    conn.commit()
    conn.close()


def obtener_detalle_sesion(id_sesion):
    """Retorna los detalles de asistencia de una sesión."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT da.id_detalle, e.id_estudiante, e.dni,
                             e.nombres, e.apellidos, da.estado_asistencia, da.observacion
                      FROM DetalleAsistencia da
                      JOIN Estudiantes e ON da.id_estudiante = e.id_estudiante
                      WHERE da.id_sesion=?
                      ORDER BY e.apellidos, e.nombres''', (id_sesion,))
    datos = cursor.fetchall()
    conn.close()
    return datos


def obtener_historial_grupo(id_grupo):
    """Retorna todas las sesiones de un grupo con resumen de estados."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT s.id_sesion, s.fecha, s.observaciones, s.fecha_creacion, u.username,
               COUNT(d.id_detalle) as total,
               SUM(CASE WHEN d.estado_asistencia='P' THEN 1 ELSE 0 END) as presentes,
               SUM(CASE WHEN d.estado_asistencia='A' THEN 1 ELSE 0 END) as ausentes,
               SUM(CASE WHEN d.estado_asistencia='T' THEN 1 ELSE 0 END) as tardias,
               SUM(CASE WHEN d.estado_asistencia='E' THEN 1 ELSE 0 END) as excusas,
               SUM(CASE WHEN d.estado_asistencia='J' THEN 1 ELSE 0 END) as justificadas
        FROM SesionesAsistencia s
        LEFT JOIN DetalleAsistencia d ON s.id_sesion = d.id_sesion
        LEFT JOIN Usuarios u ON s.usuario_crea = u.id_usuario
        WHERE s.id_grupo=?
        GROUP BY s.id_sesion
        ORDER BY s.fecha DESC
    ''', (id_grupo,))
    datos = cursor.fetchall()
    conn.close()
    return datos


def obtener_resumen_estudiante(id_grupo, id_estudiante):
    """Resumen de asistencia de un estudiante en un grupo."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT
            COUNT(*) as total_clases,
            SUM(CASE WHEN d.estado_asistencia='P' THEN 1 ELSE 0 END) as presentes,
            SUM(CASE WHEN d.estado_asistencia='A' THEN 1 ELSE 0 END) as ausentes,
            SUM(CASE WHEN d.estado_asistencia='T' THEN 1 ELSE 0 END) as tardias,
            SUM(CASE WHEN d.estado_asistencia='E' THEN 1 ELSE 0 END) as excusas,
            SUM(CASE WHEN d.estado_asistencia='J' THEN 1 ELSE 0 END) as justificadas
        FROM DetalleAsistencia d
        JOIN SesionesAsistencia s ON d.id_sesion = s.id_sesion
        WHERE s.id_grupo=? AND d.id_estudiante=?
    ''', (id_grupo, id_estudiante))
    row = cursor.fetchone()
    conn.close()
    return row


def eliminar_sesion(id_sesion):
    """Elimina una sesión y todos sus detalles (borrado físico, solo para corrección)."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM DetalleAsistencia WHERE id_sesion=?', (id_sesion,))
    cursor.execute('DELETE FROM SesionesAsistencia WHERE id_sesion=?', (id_sesion,))
    conn.commit()
    conn.close()




# --- CRUD USUARIOS ---

PASSWORD_TEMPORAL = "Temporal2025#"


def obtener_todos_usuarios():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT u.id_usuario, u.username, u.email, u.p_nombre, u.p_apellido,
               u.estado, u.fecha_creacion, u.fecha_modificacion,
               GROUP_CONCAT(r.nombre_rol, ', ') as roles
        FROM Usuarios u
        LEFT JOIN UsuarioRoles ur ON u.id_usuario = ur.id_usuario
        LEFT JOIN Roles r ON ur.id_rol = r.id_rol
        GROUP BY u.id_usuario
        ORDER BY u.p_nombre, u.p_apellido
    ''')
    datos = cursor.fetchall()
    conn.close()
    return datos


def obtener_usuario_por_id(id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT id_usuario, username, email, p_nombre, p_apellido, estado
                      FROM Usuarios WHERE id_usuario=?''', (id_usuario,))
    row = cursor.fetchone()
    conn.close()
    return row


def obtener_rol_id_usuario(id_usuario):
    """Retorna el primer id_rol asignado al usuario."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('SELECT id_rol FROM UsuarioRoles WHERE id_usuario=? LIMIT 1', (id_usuario,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None


def insertar_usuario(username, password, email, p_nombre, p_apellido, id_rol, id_creador):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pwd_hash = hashear_password(password)
    try:
        cursor.execute('''INSERT INTO Usuarios
            (username, password_hash, email, p_nombre, p_apellido, estado,
             usuario_crea, fecha_creacion)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)''',
            (username, pwd_hash, email, p_nombre, p_apellido, id_creador, ahora))
        id_nuevo = cursor.lastrowid
        cursor.execute('''INSERT INTO UsuarioRoles (id_usuario, id_rol, fecha_asignacion)
                          VALUES (?, ?, ?)''', (id_nuevo, id_rol, ahora))
        conn.commit()
        return id_nuevo
    except sqlite3.IntegrityError as e:
        return None
    finally:
        conn.close()


def actualizar_usuario(id_usuario, username, email, p_nombre, p_apellido, id_rol, id_modificador):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''UPDATE Usuarios SET username=?, email=?, p_nombre=?,
                          p_apellido=?, usuario_modifica=?, fecha_modificacion=?
                          WHERE id_usuario=?''',
                       (username, email, p_nombre, p_apellido, id_modificador, ahora, id_usuario))
        # Actualizar rol
        cursor.execute('DELETE FROM UsuarioRoles WHERE id_usuario=?', (id_usuario,))
        cursor.execute('''INSERT INTO UsuarioRoles (id_usuario, id_rol, fecha_asignacion)
                          VALUES (?, ?, ?)''', (id_usuario, id_rol, ahora))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def bloquear_usuario(id_usuario, id_modificador):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('''UPDATE Usuarios SET estado=0, usuario_modifica=?, fecha_modificacion=?
                      WHERE id_usuario=?''', (id_modificador, ahora, id_usuario))
    conn.commit()
    conn.close()


def desbloquear_usuario(id_usuario, id_modificador):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('''UPDATE Usuarios SET estado=1, usuario_modifica=?, fecha_modificacion=?
                      WHERE id_usuario=?''', (id_modificador, ahora, id_usuario))
    conn.commit()
    conn.close()


def resetear_password(id_usuario, id_modificador):
    """Resetea la contraseña al valor temporal predefinido."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    nuevo_hash = hashear_password(PASSWORD_TEMPORAL)
    cursor.execute('''UPDATE Usuarios SET password_hash=?, usuario_modifica=?, fecha_modificacion=?
                      WHERE id_usuario=?''', (nuevo_hash, id_modificador, ahora, id_usuario))
    conn.commit()
    conn.close()


def verificar_username_duplicado(username, excluir_id=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('SELECT COUNT(*) FROM Usuarios WHERE username=? AND id_usuario!=?',
                       (username, excluir_id))
    else:
        cursor.execute('SELECT COUNT(*) FROM Usuarios WHERE username=?', (username,))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res


def verificar_email_duplicado(email, excluir_id=None):
    if not email:
        return False
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('SELECT COUNT(*) FROM Usuarios WHERE email=? AND id_usuario!=?',
                       (email, excluir_id))
    else:
        cursor.execute('SELECT COUNT(*) FROM Usuarios WHERE email=?', (email,))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res


# --- CRUD ROLES ---

MODULOS_SISTEMA = ["configuracion", "estudiantes", "grupos", "asistencia", "usuarios", "roles"]

def obtener_todos_roles():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT r.id_rol, r.nombre_rol, r.descripcion, r.estado,
                             r.fecha_creacion, u1.username, r.fecha_modificacion, u2.username
                      FROM Roles r
                      LEFT JOIN Usuarios u1 ON r.usuario_crea    = u1.id_usuario
                      LEFT JOIN Usuarios u2 ON r.usuario_modifica = u2.id_usuario
                      ORDER BY r.id_rol''')
    datos = cursor.fetchall()
    conn.close()
    return datos


def insertar_rol(nombre, descripcion, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''INSERT INTO Roles (nombre_rol, descripcion, usuario_crea, fecha_creacion)
                          VALUES (?, ?, ?, ?)''', (nombre, descripcion, id_usuario, ahora))
        id_rol = cursor.lastrowid
        # Crear permisos vacíos para todos los módulos
        for mod in MODULOS_SISTEMA:
            cursor.execute('''INSERT OR IGNORE INTO Permisos (id_rol, modulo, puede_ver, puede_editar, puede_eliminar)
                              VALUES (?, ?, 0, 0, 0)''', (id_rol, mod))
        conn.commit()
        return id_rol
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def actualizar_rol(id_rol, nombre, descripcion, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''UPDATE Roles SET nombre_rol=?, descripcion=?,
                          usuario_modifica=?, fecha_modificacion=?
                          WHERE id_rol=?''', (nombre, descripcion, id_usuario, ahora, id_rol))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def desactivar_rol(id_rol, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Roles SET estado=0, usuario_modifica=?, fecha_modificacion=? WHERE id_rol=?',
                   (id_usuario, ahora, id_rol))
    conn.commit()
    conn.close()


def activar_rol(id_rol, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Roles SET estado=1, usuario_modifica=?, fecha_modificacion=? WHERE id_rol=?',
                   (id_usuario, ahora, id_rol))
    conn.commit()
    conn.close()


def verificar_duplicado_rol(nombre, excluir_id=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('SELECT COUNT(*) FROM Roles WHERE nombre_rol=? AND id_rol!=?', (nombre, excluir_id))
    else:
        cursor.execute('SELECT COUNT(*) FROM Roles WHERE nombre_rol=?', (nombre,))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res


# --- CRUD PERMISOS ---

def obtener_permisos_rol(id_rol):
    """Retorna dict {modulo: {ver, editar, eliminar}}"""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT modulo, puede_ver, puede_editar, puede_eliminar
                      FROM Permisos WHERE id_rol=?''', (id_rol,))
    rows = cursor.fetchall()
    conn.close()
    permisos = {mod: {"ver": 0, "editar": 0, "eliminar": 0} for mod in MODULOS_SISTEMA}
    for mod, ver, editar, eliminar in rows:
        if mod in permisos:
            permisos[mod] = {"ver": ver, "editar": editar, "eliminar": eliminar}
    return permisos


def guardar_permisos_rol(id_rol, permisos_dict):
    """
    permisos_dict: {modulo: {ver, editar, eliminar}}
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    for mod, vals in permisos_dict.items():
        cursor.execute('''INSERT INTO Permisos (id_rol, modulo, puede_ver, puede_editar, puede_eliminar)
                          VALUES (?, ?, ?, ?, ?)
                          ON CONFLICT(id_rol, modulo)
                          DO UPDATE SET puede_ver=excluded.puede_ver,
                                        puede_editar=excluded.puede_editar,
                                        puede_eliminar=excluded.puede_eliminar''',
                       (id_rol, mod, vals["ver"], vals["editar"], vals["eliminar"]))
    conn.commit()
    conn.close()


def obtener_permisos_usuario(id_usuario):
    """
    Retorna los permisos del rol del usuario.
    dict {modulo: {ver, editar, eliminar}}
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT p.modulo, p.puede_ver, p.puede_editar, p.puede_eliminar
                      FROM Permisos p
                      JOIN UsuarioRoles ur ON p.id_rol = ur.id_rol
                      WHERE ur.id_usuario = ?''', (id_usuario,))
    rows = cursor.fetchall()
    conn.close()
    permisos = {mod: {"ver": 0, "editar": 0, "eliminar": 0} for mod in MODULOS_SISTEMA}
    for mod, ver, editar, eliminar in rows:
        if mod in permisos:
            # Si tiene múltiples roles, OR lógico (el más permisivo gana)
            permisos[mod]["ver"]      = max(permisos[mod]["ver"],      ver)
            permisos[mod]["editar"]   = max(permisos[mod]["editar"],   editar)
            permisos[mod]["eliminar"] = max(permisos[mod]["eliminar"], eliminar)
    return permisos


# --- CRUD GRUPOS ---

def obtener_todos_grupos():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT g.id_grupo,
               a.nombre_asignatura, a.codigo_asignatura,
               c.nombre_centro, c.universidad_inst,
               al.etiqueta,
               t.nombre_turno, t.hora_inicio, t.hora_fin,
               g.estado, g.fecha_creacion,
               u1.username, g.fecha_modificacion, u2.username,
               g.id_asignatura, g.id_centro, g.id_anio, g.id_turno
        FROM Grupos g
        JOIN Asignaturas a  ON g.id_asignatura = a.id_asignatura
        JOIN Centros c       ON g.id_centro     = c.id_centro
        JOIN Anios_Lectivos al ON g.id_anio     = al.id_anio
        JOIN Turnos t        ON g.id_turno      = t.id_turno
        LEFT JOIN Usuarios u1 ON g.usuario_crea    = u1.id_usuario
        LEFT JOIN Usuarios u2 ON g.usuario_modifica = u2.id_usuario
        ORDER BY al.etiqueta DESC, a.nombre_asignatura, c.nombre_centro
    ''')
    datos = cursor.fetchall()
    conn.close()
    return datos


def insertar_grupo(id_asignatura, id_centro, id_anio, id_turno, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''INSERT INTO Grupos
            (id_asignatura, id_centro, id_anio, id_turno, usuario_crea, fecha_creacion)
            VALUES (?, ?, ?, ?, ?, ?)''',
            (id_asignatura, id_centro, id_anio, id_turno, id_usuario, ahora))
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def actualizar_grupo(id_grupo, id_asignatura, id_centro, id_anio, id_turno, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''UPDATE Grupos
            SET id_asignatura=?, id_centro=?, id_anio=?, id_turno=?,
                usuario_modifica=?, fecha_modificacion=?
            WHERE id_grupo=?''',
            (id_asignatura, id_centro, id_anio, id_turno, id_usuario, ahora, id_grupo))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def desactivar_grupo(id_grupo, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Grupos SET estado=0, usuario_modifica=?, fecha_modificacion=? WHERE id_grupo=?',
                   (id_usuario, ahora, id_grupo))
    conn.commit()
    conn.close()


def activar_grupo(id_grupo, id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Grupos SET estado=1, usuario_modifica=?, fecha_modificacion=? WHERE id_grupo=?',
                   (id_usuario, ahora, id_grupo))
    conn.commit()
    conn.close()


def verificar_duplicado_grupo(id_asignatura, id_centro, id_anio, id_turno, excluir_id=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    if excluir_id:
        cursor.execute('''SELECT COUNT(*) FROM Grupos
            WHERE id_asignatura=? AND id_centro=? AND id_anio=? AND id_turno=? AND id_grupo!=?''',
            (id_asignatura, id_centro, id_anio, id_turno, excluir_id))
    else:
        cursor.execute('''SELECT COUNT(*) FROM Grupos
            WHERE id_asignatura=? AND id_centro=? AND id_anio=? AND id_turno=?''',
            (id_asignatura, id_centro, id_anio, id_turno))
    res = cursor.fetchone()[0] > 0
    conn.close()
    return res


# --- CRUD INSCRIPCIONES (GrupoEstudiantes) ---

def obtener_estudiantes_de_grupo(id_grupo):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT ge.id_inscripcion, e.id_estudiante, e.dni,
               e.nombres, e.apellidos, e.telefono,
               ge.fecha_inscripcion, ge.estado
        FROM GrupoEstudiantes ge
        JOIN Estudiantes e ON ge.id_estudiante = e.id_estudiante
        WHERE ge.id_grupo = ?
        ORDER BY e.apellidos, e.nombres
    ''', (id_grupo,))
    datos = cursor.fetchall()
    conn.close()
    return datos


def obtener_estudiantes_no_inscritos(id_grupo):
    """Retorna estudiantes activos que aún no están inscritos en el grupo."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT e.id_estudiante, e.dni, e.nombres, e.apellidos
        FROM Estudiantes e
        WHERE e.estado = 1
          AND e.id_estudiante NOT IN (
              SELECT ge.id_estudiante FROM GrupoEstudiantes ge
              WHERE ge.id_grupo = ? AND ge.estado = 1
          )
        ORDER BY e.apellidos, e.nombres
    ''', (id_grupo,))
    datos = cursor.fetchall()
    conn.close()
    return datos


def inscribir_estudiante(id_grupo, id_estudiante):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''INSERT INTO GrupoEstudiantes (id_grupo, id_estudiante, fecha_inscripcion, estado)
                          VALUES (?, ?, ?, 1)''', (id_grupo, id_estudiante, ahora))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def desinscribir_estudiante(id_inscripcion):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('UPDATE GrupoEstudiantes SET estado=0 WHERE id_inscripcion=?', (id_inscripcion,))
    conn.commit()
    conn.close()


def contar_estudiantes_grupo(id_grupo):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM GrupoEstudiantes WHERE id_grupo=? AND estado=1', (id_grupo,))
    total = cursor.fetchone()[0]
    conn.close()
    return total


# =============================================================================
# CONTROL DE EJECUCIÓN
# =============================================================================

if __name__ == "__main__":
    # Si ejecutas "py database.py", se borra y recrea TODO.
    inicializar_db(recrear=True)
else:
    # Si lo importa main.py, solo asegura que las tablas existan (sin borrar nada).
    inicializar_db(recrear=False)