import json
import sqlite3
import os
import hashlib
import hmac
import secrets
import string
from datetime import datetime, timedelta

from cuaderno import instrumentos


# =============================================================================
# SEGURIDAD - HASHING DE CONTRASEÑAS
# =============================================================================

PBKDF2_PREFIJO = "pbkdf2_sha256"
PBKDF2_ITERACIONES = 600_000  # Recomendación OWASP para PBKDF2-HMAC-SHA256


def _pbkdf2(password: str, salt: bytes, iteraciones: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iteraciones).hex()


def hashear_password(password: str) -> str:
    """
    Hash PBKDF2-SHA256 con sal aleatoria por usuario.
    Formato almacenado: pbkdf2_sha256$<iteraciones>$<sal_hex>$<hash_hex>
    """
    salt = secrets.token_bytes(16)
    return f"{PBKDF2_PREFIJO}${PBKDF2_ITERACIONES}${salt.hex()}${_pbkdf2(password, salt, PBKDF2_ITERACIONES)}"


def _hash_sha256_legacy(password: str) -> str:
    """Formato antiguo (SHA-256 con sal fija). Solo para verificar y migrar."""
    salt = "SPAE_RafaelTeach_2024"
    return hashlib.sha256(f"{salt}{password}{salt}".encode("utf-8")).hexdigest()


def es_hash_legacy(valor: str) -> bool:
    """Detecta un hash SHA-256 antiguo (64 chars hexadecimales)."""
    return len(valor) == 64 and all(c in "0123456789abcdef" for c in valor.lower())


def verificar_password(password: str, almacenado: str) -> bool:
    """Compara en tiempo constante contra cualquiera de los formatos soportados."""
    if almacenado.startswith(PBKDF2_PREFIJO + "$"):
        try:
            _, iteraciones, salt_hex, hash_hex = almacenado.split("$")
            calculado = _pbkdf2(password, bytes.fromhex(salt_hex), int(iteraciones))
        except ValueError:
            return False
        return hmac.compare_digest(calculado, hash_hex)
    if es_hash_legacy(almacenado):
        return hmac.compare_digest(_hash_sha256_legacy(password), almacenado.lower())
    return hmac.compare_digest(password.encode("utf-8"), almacenado.encode("utf-8"))  # texto plano antiguo


def necesita_rehash(almacenado: str) -> bool:
    """True si el hash no usa el formato/iteraciones actuales."""
    if not almacenado.startswith(PBKDF2_PREFIJO + "$"):
        return True
    try:
        return int(almacenado.split("$")[1]) < PBKDF2_ITERACIONES
    except (IndexError, ValueError):
        return True

def _ruta_datos():
    """Carpeta de datos del usuario (fuera del código, sobrevive a reinstalaciones)."""
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    ruta = os.path.join(base, "spae")
    os.makedirs(ruta, mode=0o700, exist_ok=True)
    if os.name != "nt":
        os.chmod(ruta, 0o700)  # Datos personales: solo accesibles por el usuario dueño
    return ruta

DB_NAME = os.path.join(_ruta_datos(), "asistencia_escolar.db")

# Migración: si existe una DB antigua junto al código, se copia a la nueva ubicación
_DB_LEGACY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "asistencia_escolar.db")
if not os.path.exists(DB_NAME) and os.path.exists(_DB_LEGACY):
    import shutil
    shutil.copy2(_DB_LEGACY, DB_NAME)

def obtener_conexion():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def copiar_base(ruta):
    """Guarda en ruta una copia completa de la base, aunque esté en uso, y anota la fecha."""
    if os.path.abspath(ruta) == os.path.abspath(DB_NAME):
        raise ValueError("Ese es el archivo que usa SPAE. Elija otra carpeta u otro nombre.")
    parcial = ruta + ".parcial"  # Una copia a medias nunca reemplaza a una buena
    try:
        origen, destino = obtener_conexion(), sqlite3.connect(parcial)
        try:
            origen.backup(destino)
            if destino.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("La copia no quedó completa.")
        finally:
            destino.close()
            origen.close()
        os.replace(parcial, ruta)
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)
    with open(_ruta_ultima_copia(), "w", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\n{ruta}\n")


def _ruta_usuario_recordado():
    return os.path.join(os.path.dirname(DB_NAME), "usuario_recordado.txt")


def usuario_recordado():
    """El usuario que se propone al entrar en esta computadora, o ''. Nunca se guarda la contraseña."""
    try:
        with open(_ruta_usuario_recordado(), encoding="utf-8") as f:
            return f.read().strip()
    except (OSError, ValueError):
        return ""


def recordar_usuario(username):
    """Con '' se olvida. Es una comodidad: si no se puede escribir, no impide entrar."""
    try:
        if username:
            with open(_ruta_usuario_recordado(), "w", encoding="utf-8") as f:
                f.write(username)
        elif os.path.exists(_ruta_usuario_recordado()):
            os.remove(_ruta_usuario_recordado())
    except OSError:
        pass


def _ruta_ultima_copia():
    return os.path.join(os.path.dirname(DB_NAME), "ultima_copia.txt")


def ultima_copia():
    """(fecha y hora, ruta) de la última copia hecha con copiar_base, o None."""
    try:
        with open(_ruta_ultima_copia(), encoding="utf-8") as f:
            cuando, ruta = f.read().splitlines()[:2]
        return datetime.strptime(cuando, "%Y-%m-%d %H:%M:%S"), ruta
    except (OSError, ValueError):
        return None


_SQL_GRUPOS = '''CREATE TABLE IF NOT EXISTS {tabla} (
    id_grupo INTEGER PRIMARY KEY AUTOINCREMENT,
    id_asignatura INTEGER NOT NULL,
    id_centro INTEGER NOT NULL,
    id_anio INTEGER NOT NULL,
    id_turno INTEGER NOT NULL,
    codigo TEXT NOT NULL DEFAULT '' COLLATE NOCASE,     -- Código oficial (INATEC): no se repite entre grupos
    temporada TEXT NOT NULL DEFAULT '' COLLATE NOCASE,  -- Solo sedes con Cuaderno Docente (CI Nicaragua)
    dias_clase TEXT NOT NULL DEFAULT '',                -- 'Martes,Jueves'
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
    UNIQUE(id_asignatura, id_centro, id_anio, id_turno, codigo, temporada)
)'''


_SQL_DIAS_DEL_CUADERNO = '''UPDATE {tabla} SET dias_clase = COALESCE(
    (SELECT cg.dias_clase FROM CuadernoGrupo cg WHERE cg.id_grupo = {tabla}.id_grupo), '')'''


def _migrar_grupos():
    """
    Bases anteriores: agrega Grupos.codigo y Grupos.temporada y los incluye en la regla de duplicados,
    para admitir el mismo curso varias veces en un año. SQLite no permite cambiar un UNIQUE, así que se
    reconstruye la tabla. Antes se guarda una copia de la base en la misma carpeta de datos.
    Los días de clase pasan del cuaderno al grupo, para que los tengan todas las sedes.
    """
    conn = obtener_conexion()
    try:
        actuales = {fila[1] for fila in conn.execute("PRAGMA table_info(Grupos)")}
        if "temporada" in actuales:
            if "dias_clase" not in actuales:
                with conn:
                    conn.execute("BEGIN")
                    conn.execute("ALTER TABLE Grupos ADD COLUMN dias_clase TEXT NOT NULL DEFAULT ''")
                    conn.execute(_SQL_DIAS_DEL_CUADERNO.format(tabla="Grupos"))
            return
        ruta = f"{os.path.splitext(DB_NAME)[0]}_respaldo_{datetime.now():%Y%m%d_%H%M%S}.db"
        copia = sqlite3.connect(ruta)
        try:
            conn.backup(copia)
        finally:
            copia.close()
        if os.name != "nt":
            os.chmod(ruta, 0o600)

        conn.isolation_level = None  # Transacción manual: la migración se aplica completa o no se aplica
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")
        try:
            columnas = ("id_grupo, id_asignatura, id_centro, id_anio, id_turno, estado, usuario_crea, "
                        "fecha_creacion, usuario_modifica, fecha_modificacion"
                        + (", codigo" if "codigo" in actuales else ""))
            conn.execute(_SQL_GRUPOS.format(tabla="Grupos_nueva"))
            conn.execute(f"INSERT INTO Grupos_nueva ({columnas}) SELECT {columnas} FROM Grupos")
            conn.execute('''UPDATE Grupos_nueva SET codigo = COALESCE((SELECT TRIM(codigo_grupo) FROM CuadernoGrupo cg
                            WHERE cg.id_grupo = Grupos_nueva.id_grupo), '')
                            WHERE codigo = '' ''')
            conn.execute(_SQL_DIAS_DEL_CUADERNO.format(tabla="Grupos_nueva"))
            conn.execute("DROP TABLE Grupos")
            conn.execute("ALTER TABLE Grupos_nueva RENAME TO Grupos")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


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
    if os.name != "nt":
        os.chmod(DB_NAME, 0o600)  # Lectura/escritura solo para el usuario dueño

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
        fecha_modificacion TEXT,
        debe_cambiar_password INTEGER DEFAULT 0,
        intentos_fallidos INTEGER DEFAULT 0,
        bloqueado_hasta TEXT
    )''')

    # Migración: columnas de seguridad para bases creadas con versiones anteriores
    cursor.execute("PRAGMA table_info(Usuarios)")
    columnas = {fila[1] for fila in cursor.fetchall()}
    for columna, definicion in [("debe_cambiar_password", "INTEGER DEFAULT 0"),
                                ("intentos_fallidos", "INTEGER DEFAULT 0"),
                                ("bloqueado_hasta", "TEXT")]:
        if columna not in columnas:
            cursor.execute(f"ALTER TABLE Usuarios ADD COLUMN {columna} {definicion}")

    # La contraseña del antiguo usuario semilla quedó publicada en el historial de git:
    # si alguna cuenta aún la usa (se reconoce por su hash SHA-256 antiguo), se exige cambiarla.
    HASH_PASSWORD_FILTRADA = "9bf4dd1573afc0a8d975974440acf1527b234a105d20dd1431a32d10c0c94ec5"
    cursor.execute("UPDATE Usuarios SET debe_cambiar_password=1 WHERE password_hash=?",
                   (HASH_PASSWORD_FILTRADA,))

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

    # --- TABLA: HORARIOS DE LA ESCUELA (uno por semestre; datos es el JSON que describe horario/datos.py) ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS Horarios (
        id_horario         INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre             TEXT NOT NULL,
        datos              TEXT NOT NULL,
        usuario_modifica   INTEGER,
        fecha_modificacion TEXT
    )''')

    # --- TABLA: AJUSTES (opciones de toda la instalación) ---
    cursor.execute("CREATE TABLE IF NOT EXISTS Ajustes (clave TEXT PRIMARY KEY, valor TEXT)")

    # --- TABLA: GRUPOS ---
    cursor.execute(_SQL_GRUPOS.format(tabla="Grupos"))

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

    # --- CUADERNO DOCENTE (INATEC) Y CALIFICACIONES ---
    cursor.execute('''CREATE TABLE IF NOT EXISTS CuadernoGrupo (
        id_grupo INTEGER PRIMARY KEY,
        centro_tecnologico TEXT, nivel_formacion TEXT, carrera_curso TEXT, modulo_formativo TEXT,
        codigo_grupo TEXT, carga_horaria REAL, fecha_inicio TEXT, fecha_fin TEXT,
        lugar_realizacion TEXT, docente TEXT, sector TEXT, aula TEXT, horario TEXT, dias_clase TEXT,
        nota_minima REAL DEFAULT 60,
        fecha_informe TEXT, concl_programacion TEXT, concl_asistencia TEXT, concl_rendimiento TEXT,
        concl_incidencias TEXT, propuestas_mejora TEXT,
        val_material INTEGER, val_fungible INTEGER, val_ambientes INTEGER, val_condiciones INTEGER,
        val_asesoria INTEGER, val_estructura INTEGER, val_puntaje INTEGER, fecha_valoracion TEXT,
        usuario_modifica INTEGER, fecha_modificacion TEXT,
        FOREIGN KEY (id_grupo) REFERENCES Grupos(id_grupo)
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS UnidadesGrupo (
        id_unidad INTEGER PRIMARY KEY AUTOINCREMENT,
        id_grupo INTEGER NOT NULL,
        numero INTEGER NOT NULL,
        nombre TEXT NOT NULL,
        FOREIGN KEY (id_grupo) REFERENCES Grupos(id_grupo),
        UNIQUE(id_grupo, numero)
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS PlanActividades (
        id_actividad INTEGER PRIMARY KEY AUTOINCREMENT,
        id_unidad INTEGER NOT NULL,
        orden INTEGER DEFAULT 0,
        actividad TEXT NOT NULL,
        horas REAL,
        fecha TEXT,
        impartida INTEGER,            -- 1 = Sí, 0 = No, NULL = sin indicar
        incidencias TEXT,
        estrategia TEXT,
        FOREIGN KEY (id_unidad) REFERENCES UnidadesGrupo(id_unidad) ON DELETE CASCADE
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS Evaluaciones (
        id_evaluacion INTEGER PRIMARY KEY AUTOINCREMENT,
        id_unidad INTEGER NOT NULL,
        orden INTEGER DEFAULT 0,
        nombre TEXT NOT NULL,
        puntos REAL NOT NULL,
        FOREIGN KEY (id_unidad) REFERENCES UnidadesGrupo(id_unidad) ON DELETE CASCADE
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS Calificaciones (
        id_evaluacion INTEGER NOT NULL,
        id_estudiante INTEGER NOT NULL,
        nota REAL NOT NULL,
        PRIMARY KEY (id_evaluacion, id_estudiante),
        FOREIGN KEY (id_evaluacion) REFERENCES Evaluaciones(id_evaluacion) ON DELETE CASCADE,
        FOREIGN KEY (id_estudiante) REFERENCES Estudiantes(id_estudiante)
    )''')

    # Lista de cotejo o escala estimativa de una evaluación
    cursor.execute('''CREATE TABLE IF NOT EXISTS CriteriosEvaluacion (
        id_criterio INTEGER PRIMARY KEY AUTOINCREMENT,
        id_evaluacion INTEGER NOT NULL,
        orden INTEGER DEFAULT 0,
        texto TEXT NOT NULL,
        FOREIGN KEY (id_evaluacion) REFERENCES Evaluaciones(id_evaluacion) ON DELETE CASCADE
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS MarcasCriterio (
        id_criterio INTEGER NOT NULL,
        id_estudiante INTEGER NOT NULL,
        valor INTEGER NOT NULL,       -- Lista de cotejo: 1 = Sí, 0 = No. Escala: 1 a 10
        PRIMARY KEY (id_criterio, id_estudiante),
        FOREIGN KEY (id_criterio) REFERENCES CriteriosEvaluacion(id_criterio) ON DELETE CASCADE,
        FOREIGN KEY (id_estudiante) REFERENCES Estudiantes(id_estudiante)
    )''')

    # Notas que un reforzamiento reemplazó. La vigente está en Calificaciones
    cursor.execute('''CREATE TABLE IF NOT EXISTS Reforzamientos (
        id_reforzamiento INTEGER PRIMARY KEY AUTOINCREMENT,
        id_evaluacion INTEGER NOT NULL,
        id_estudiante INTEGER NOT NULL,
        nota_anterior REAL NOT NULL,
        fecha TEXT,
        FOREIGN KEY (id_evaluacion) REFERENCES Evaluaciones(id_evaluacion) ON DELETE CASCADE,
        FOREIGN KEY (id_estudiante) REFERENCES Estudiantes(id_estudiante) ON DELETE CASCADE
    )''')

    # Migración: campos nuevos en tablas existentes
    for tabla, columna, definicion in [("Centros", "genera_cuaderno", "INTEGER DEFAULT 0"),
                                       ("Estudiantes", "sexo", "TEXT"),
                                       # Opciones de cada grupo: qué lleva su Cuaderno Docente
                                       ("CuadernoGrupo", "con_asistencia", "INTEGER DEFAULT 1"),
                                       ("CuadernoGrupo", "con_proyecto", "INTEGER DEFAULT 0"),
                                       # Proyecto de evaluación
                                       ("UnidadesGrupo", "capacidad", "TEXT"),
                                       ("Evaluaciones", "instrumento", "TEXT"),
                                       ("Evaluaciones", "fecha", "TEXT"),
                                       ("Evaluaciones", "saberes", "TEXT"),
                                       # Unidades con porcentaje: cuánto vale cada una en la nota final
                                       ("CuadernoGrupo", "con_ponderacion", "INTEGER DEFAULT 0"),
                                       ("UnidadesGrupo", "peso", "REAL"),
                                       ("CuadernoGrupo", "con_cualitativa", "INTEGER DEFAULT 0"),
                                       ("Centros", "logo_innovacion", "INTEGER DEFAULT 0")]:
        cursor.execute(f"PRAGMA table_info({tabla})")
        if columna not in {fila[1] for fila in cursor.fetchall()}:
            cursor.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion}")
            if columna == "logo_innovacion":  # Antes salía en todas las sedes: se conserva en las del propio centro
                cursor.execute("""UPDATE Centros SET logo_innovacion=1 WHERE nombre_centro LIKE '%innovaci%'
                                  OR nombre_centro LIKE '%CI Nicaragua%' OR nombre_centro LIKE '%Chele%Moreno%'""")

    # --- SEMILLAS ---
    cursor.execute("INSERT OR IGNORE INTO Roles (nombre_rol, descripcion) VALUES ('Admin', 'Acceso total')")
    cursor.execute("INSERT OR IGNORE INTO Roles (nombre_rol, descripcion) VALUES ('Docente', 'Gestión de asistencia')")
    cursor.execute("INSERT OR IGNORE INTO Roles (nombre_rol, descripcion) VALUES ('Creador', 'Nivel máximo de acceso al sistema')")
    
    # El usuario administrador inicial se crea desde la app en el primer arranque
    # (ver crear_usuario_inicial), nunca con credenciales fijas en el código.

    # --- SEMILLAS: PERMISOS POR ROL ---
    MODULOS = ["configuracion", "estudiantes", "grupos", "asistencia", "usuarios", "roles", "horario"]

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
        ver=["estudiantes", "grupos", "asistencia", "horario"],
        editar=["asistencia"],
        eliminar=[])

    seed_permisos("Admin",
        ver=MODULOS,
        editar=["configuracion", "estudiantes", "grupos", "asistencia", "usuarios", "horario"],
        eliminar=["estudiantes", "grupos", "asistencia", "horario"])

    seed_permisos("Creador",
        ver=MODULOS,
        editar=MODULOS,
        eliminar=MODULOS)

    conn.commit()
    conn.close()
    _migrar_grupos()

# --- SEGURIDAD ---
MAX_INTENTOS_LOGIN = 5
MINUTOS_BLOQUEO = 5
_HASH_FICTICIO = None


class CuentaBloqueada(Exception):
    """La cuenta superó el máximo de intentos fallidos y está bloqueada temporalmente."""
    def __init__(self, minutos):
        super().__init__(f"Cuenta bloqueada por {minutos} minuto(s).")
        self.minutos = minutos


def login_usuario(username, password):
    """
    Autentica un usuario contra el hash almacenado.
    - Tras MAX_INTENTOS_LOGIN fallos seguidos, bloquea la cuenta MINUTOS_BLOQUEO minutos
      (lanza CuentaBloqueada mientras dure, aunque la contraseña sea correcta).
    - Si la contraseña está en un formato antiguo (texto plano o SHA-256 con sal fija),
      se migra automáticamente a PBKDF2 tras un login correcto.
    """
    global _HASH_FICTICIO
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute(
        '''SELECT id_usuario, p_nombre, password_hash, intentos_fallidos, bloqueado_hasta
           FROM Usuarios WHERE username = ? AND estado = 1''',
        (username,)
    )
    user = cursor.fetchone()

    if not user:
        conn.close()
        # Mismo costo que un usuario real, para no revelar qué usuarios existen
        if _HASH_FICTICIO is None:
            _HASH_FICTICIO = hashear_password(secrets.token_hex(8))
        verificar_password(password, _HASH_FICTICIO)
        return None

    id_usuario, p_nombre, password_hash_db, intentos, bloqueado_hasta = user
    ahora = datetime.now()

    if bloqueado_hasta:
        hasta = datetime.strptime(bloqueado_hasta, "%Y-%m-%d %H:%M:%S")
        if hasta > ahora:
            conn.close()
            raise CuentaBloqueada(int((hasta - ahora).total_seconds() // 60) + 1)
        intentos = 0  # El bloqueo anterior ya venció: el conteo empieza de nuevo

    if not verificar_password(password, password_hash_db):
        intentos = (intentos or 0) + 1
        hasta = None
        if intentos >= MAX_INTENTOS_LOGIN:
            hasta = (ahora + timedelta(minutes=MINUTOS_BLOQUEO)).strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute("UPDATE Usuarios SET intentos_fallidos=?, bloqueado_hasta=? WHERE id_usuario=?",
                       (intentos, hasta, id_usuario))
        conn.commit()
        conn.close()
        if hasta:
            raise CuentaBloqueada(MINUTOS_BLOQUEO)
        return None

    nuevo_hash = hashear_password(password) if necesita_rehash(password_hash_db) else password_hash_db
    cursor.execute('''UPDATE Usuarios SET password_hash=?, intentos_fallidos=0, bloqueado_hasta=NULL
                      WHERE id_usuario=?''', (nuevo_hash, id_usuario))
    conn.commit()
    conn.close()
    return (id_usuario, p_nombre)


def debe_cambiar_password(id_usuario):
    """True si el usuario tiene una contraseña asignada por otro (temporal) y debe cambiarla."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT debe_cambiar_password FROM Usuarios WHERE id_usuario=?", (id_usuario,))
    row = cursor.fetchone()
    conn.close()
    return bool(row and row[0])


def cambiar_password(id_usuario, password_nueva):
    """Guarda una nueva contraseña hasheada para el usuario indicado."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    nuevo_hash = hashear_password(password_nueva)
    cursor.execute(
        '''UPDATE Usuarios SET password_hash = ?, fecha_modificacion = ?, debe_cambiar_password = 0
           WHERE id_usuario = ?''',
        (nuevo_hash, ahora, id_usuario)
    )
    conn.commit()
    conn.close()


def migrar_passwords_planas():
    """
    Utilidad de mantenimiento: recorre todos los usuarios y hashea
    las contraseñas que aún estén en texto plano.
    (Los hashes SHA-256 antiguos se migran solos en el siguiente login.)
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_usuario, password_hash FROM Usuarios")
    usuarios = cursor.fetchall()
    migrados = 0
    for id_u, pwd in usuarios:
        if not pwd.startswith(PBKDF2_PREFIJO + "$") and not es_hash_legacy(pwd):
            nuevo_hash = hashear_password(pwd)
            cursor.execute(
                "UPDATE Usuarios SET password_hash = ? WHERE id_usuario = ?",
                (nuevo_hash, id_u)
            )
            migrados += 1
    conn.commit()
    conn.close()
    print(f">>> Migración completa: {migrados} contraseña(s) hasheada(s).")

def hay_usuarios():
    """True si ya existe al menos un usuario (si no, es el primer arranque)."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM Usuarios")
    total = cursor.fetchone()[0]
    conn.close()
    return total > 0


def crear_usuario_inicial(username, password, email, p_nombre, p_apellido):
    """Crea el primer usuario del sistema con rol 'Creador'. Retorna su id o None."""
    if hay_usuarios():
        return None
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_rol FROM Roles WHERE nombre_rol='Creador'")
    id_rol = cursor.fetchone()[0]
    conn.close()
    return insertar_usuario(username, password, email, p_nombre, p_apellido, id_rol, None,
                            debe_cambiar=False)

def obtener_rol_usuario(id_usuario):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT r.nombre_rol FROM Roles r JOIN UsuarioRoles ur ON r.id_rol = ur.id_rol WHERE ur.id_usuario = ?''', (id_usuario,))
    rol = cursor.fetchone()
    conn.close()
    return rol[0] if rol else "Docente"

# --- CRUD CENTROS ---
def insertar_centro(nombre, universidad, id_usuario, genera_cuaderno=0, logo_innovacion=0):
    """
    genera_cuaderno: 1 si los grupos de esta sede requieren el Cuaderno Docente de INATEC.
    logo_innovacion: 1 si la hoja de asistencia lleva el logo del Centro Nacional de Innovación y Tecnología.
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('INSERT INTO Centros (nombre_centro, universidad_inst, usuario_crea, fecha_creacion, genera_cuaderno, logo_innovacion) VALUES (?, ?, ?, ?, ?, ?)', (nombre, universidad, id_usuario, ahora, int(genera_cuaderno), int(logo_innovacion)))
    conn.commit()
    conn.close()

def actualizar_centro(id_centro, nombre, universidad, id_usuario, genera_cuaderno=0, logo_innovacion=0):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('UPDATE Centros SET nombre_centro=?, universidad_inst=?, genera_cuaderno=?, logo_innovacion=?, usuario_modifica=?, fecha_modificacion=? WHERE id_centro=?', (nombre, universidad, int(genera_cuaderno), int(logo_innovacion), id_usuario, ahora, id_centro))
    conn.commit()
    conn.close()

def obtener_todos_centros():
    """Columnas: id, nombre, universidad, estado, f_crea, u_crea, f_mod, u_mod, genera_cuaderno, logo_innovacion."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('SELECT c.id_centro, c.nombre_centro, c.universidad_inst, c.estado, c.fecha_creacion, u1.username, c.fecha_modificacion, u2.username, c.genera_cuaderno, c.logo_innovacion FROM Centros c LEFT JOIN Usuarios u1 ON c.usuario_crea = u1.id_usuario LEFT JOIN Usuarios u2 ON c.usuario_modifica = u2.id_usuario')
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
                             e.fecha_creacion, u1.username, e.fecha_modificacion, u2.username, e.direccion,
                             e.sexo
                      FROM Estudiantes e
                      LEFT JOIN Usuarios u1 ON e.usuario_crea = u1.id_usuario
                      LEFT JOIN Usuarios u2 ON e.usuario_modifica = u2.id_usuario''')
    datos = cursor.fetchall()
    conn.close()
    return datos

def insertar_estudiante(dni, nom, ape, fecha_nac, dir, tel, id_usuario, sexo=None):
    """sexo: 'F', 'M' o None."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('''INSERT INTO Estudiantes (dni, nombres, apellidos, fecha_nacimiento, direccion, telefono, usuario_crea, fecha_creacion, sexo)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''', (dni, nom, ape, fecha_nac, dir, tel, id_usuario, ahora, sexo))
    id_est = cursor.lastrowid
    conn.commit()
    conn.close()
    return id_est

def actualizar_estudiante(id_est, dni, nom, ape, dir, tel, id_usuario, sexo=None):
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute('''UPDATE Estudiantes
                      SET dni=?, nombres=?, apellidos=?, direccion=?, telefono=?, sexo=?, usuario_modifica=?, fecha_modificacion=?
                      WHERE id_estudiante=?''', (dni, nom, ape, dir, tel, sexo, id_usuario, ahora, id_est))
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

def obtener_sesion(id_grupo, fecha):
    """Busca una sesión existente para ese grupo y fecha."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('''SELECT id_sesion, observaciones FROM SesionesAsistencia
                      WHERE id_grupo=? AND fecha=?''', (id_grupo, fecha))
    row = cursor.fetchone()
    conn.close()
    return row  # (id_sesion, observaciones) o None


def _upsert_detalle(conn, id_sesion, registros):
    conn.executemany('''INSERT INTO DetalleAsistencia
        (id_sesion, id_estudiante, estado_asistencia, observacion)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(id_sesion, id_estudiante)
        DO UPDATE SET estado_asistencia=excluded.estado_asistencia,
                      observacion=excluded.observacion''',
        [(id_sesion, id_est, estado, obs) for id_est, estado, obs in registros])


def guardar_detalle_asistencia(id_sesion, registros):
    """
    registros: lista de (id_estudiante, estado_asistencia, observacion)
    Usa un upsert para soportar correcciones. Todo o nada (una transacción).
    """
    conn = obtener_conexion()
    try:
        with conn:  # commit al terminar, rollback si algo falla
            _upsert_detalle(conn, id_sesion, registros)
    finally:
        conn.close()


def registrar_asistencia(id_grupo, fecha, observaciones, id_usuario, registros):
    """
    Crea la sesión y todo su detalle en una sola transacción, para que un fallo
    a mitad del guardado no deje una sesión vacía. Retorna id_sesion o None si ya existe.
    """
    conn = obtener_conexion()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with conn:  # Cualquier error en el detalle deshace también la sesión
            try:
                cursor = conn.execute('''INSERT INTO SesionesAsistencia
                    (id_grupo, fecha, observaciones, usuario_crea, fecha_creacion)
                    VALUES (?, ?, ?, ?, ?)''',
                    (id_grupo, fecha, observaciones, id_usuario, ahora))
            except sqlite3.IntegrityError:
                return None  # Ya existe una sesión para ese grupo y fecha
            id_sesion = cursor.lastrowid
            _upsert_detalle(conn, id_sesion, registros)
        return id_sesion
    finally:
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


def obtener_estados_previos(id_grupo, fecha):
    """{id_estudiante: [estados]} de las clases anteriores a la fecha, de la más reciente a la más antigua."""
    conn = obtener_conexion()
    filas = conn.execute('''SELECT d.id_estudiante, d.estado_asistencia
                            FROM DetalleAsistencia d JOIN SesionesAsistencia s ON d.id_sesion = s.id_sesion
                            WHERE s.id_grupo=? AND s.fecha < ? ORDER BY s.fecha DESC''', (id_grupo, fecha)).fetchall()
    conn.close()
    previas = {}
    for id_est, estado in filas:
        previas.setdefault(id_est, []).append(estado)
    return previas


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
    try:
        with conn:
            conn.execute('DELETE FROM DetalleAsistencia WHERE id_sesion=?', (id_sesion,))
            conn.execute('DELETE FROM SesionesAsistencia WHERE id_sesion=?', (id_sesion,))
    finally:
        conn.close()




# --- CRUD USUARIOS ---

def generar_password_temporal():
    """Contraseña aleatoria de 12 caracteres que cumple la política (mayús., minús., número, especial)."""
    alfabeto = string.ascii_letters + string.digits
    while True:
        base = "".join(secrets.choice(alfabeto) for _ in range(11))
        if any(c.isupper() for c in base) and any(c.islower() for c in base) and any(c.isdigit() for c in base):
            return base + secrets.choice("#$%&*@!")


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


def insertar_usuario(username, password, email, p_nombre, p_apellido, id_rol, id_creador,
                     debe_cambiar=True):
    """debe_cambiar: la contraseña la definió otra persona y se exigirá cambiarla al entrar."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pwd_hash = hashear_password(password)
    try:
        cursor.execute('''INSERT INTO Usuarios
            (username, password_hash, email, p_nombre, p_apellido, estado,
             usuario_crea, fecha_creacion, debe_cambiar_password)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)''',
            (username, pwd_hash, email, p_nombre, p_apellido, id_creador, ahora, int(debe_cambiar)))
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
    cursor.execute('''UPDATE Usuarios SET estado=1, intentos_fallidos=0, bloqueado_hasta=NULL,
                             usuario_modifica=?, fecha_modificacion=?
                      WHERE id_usuario=?''', (id_modificador, ahora, id_usuario))
    conn.commit()
    conn.close()


def resetear_password(id_usuario, id_modificador):
    """Resetea la contraseña a una temporal aleatoria y la retorna."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    password_temp = generar_password_temporal()
    nuevo_hash = hashear_password(password_temp)
    cursor.execute('''UPDATE Usuarios SET password_hash=?, usuario_modifica=?, fecha_modificacion=?,
                             debe_cambiar_password=1, intentos_fallidos=0, bloqueado_hasta=NULL
                      WHERE id_usuario=?''', (nuevo_hash, id_modificador, ahora, id_usuario))
    conn.commit()
    conn.close()
    return password_temp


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

MODULOS_SISTEMA = ["configuracion", "estudiantes", "grupos", "asistencia", "usuarios", "roles", "horario"]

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
                      JOIN Roles r ON r.id_rol = p.id_rol
                      WHERE ur.id_usuario = ? AND r.estado = 1''', (id_usuario,))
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
               g.id_asignatura, g.id_centro, g.id_anio, g.id_turno, g.codigo, g.temporada,
               g.dias_clase
        FROM Grupos g
        JOIN Asignaturas a  ON g.id_asignatura = a.id_asignatura
        JOIN Centros c       ON g.id_centro     = c.id_centro
        JOIN Anios_Lectivos al ON g.id_anio     = al.id_anio
        JOIN Turnos t        ON g.id_turno      = t.id_turno
        LEFT JOIN Usuarios u1 ON g.usuario_crea    = u1.id_usuario
        LEFT JOIN Usuarios u2 ON g.usuario_modifica = u2.id_usuario
        ORDER BY g.estado DESC, al.etiqueta DESC, a.nombre_asignatura, c.nombre_centro, g.id_grupo DESC
    ''')
    datos = cursor.fetchall()
    conn.close()
    return datos


def nombre_temporada(temporada):
    """'XIV' -> 'XIV Temporada' (sin repetir la palabra si ya la trae)."""
    t = (temporada or "").strip()
    return t if not t or "temporada" in t.lower() else f"{t} Temporada"


def etiqueta_grupo(row):
    """Texto de un grupo para los selectores (row de obtener_todos_grupos)."""
    partes = [nombre_temporada(row[19]), row[1], row[18], row[3], row[5], row[6]]
    return " | ".join(str(p) for p in partes if p)


def obtener_inscripciones(id_estudiante=None):
    """
    Inscripciones de todos o de un estudiante, con los grupos activos y recientes primero: (id_estudiante, id_grupo,
    inscripción activa, grupo activo, id_centro, asignatura, código, sede, año, turno).
    """
    conn = obtener_conexion()
    datos = conn.execute(f'''
        SELECT ge.id_estudiante, g.id_grupo, ge.estado, g.estado, g.id_centro, a.nombre_asignatura, g.codigo,
               c.nombre_centro, al.etiqueta, t.nombre_turno
        FROM GrupoEstudiantes ge
        JOIN Grupos g ON ge.id_grupo = g.id_grupo
        JOIN Asignaturas a ON g.id_asignatura = a.id_asignatura
        JOIN Centros c ON g.id_centro = c.id_centro
        JOIN Anios_Lectivos al ON g.id_anio = al.id_anio
        JOIN Turnos t ON g.id_turno = t.id_turno
        {"WHERE ge.id_estudiante=?" if id_estudiante else ""}
        ORDER BY g.estado DESC, al.etiqueta DESC, g.id_grupo DESC''', (id_estudiante,) if id_estudiante else ()).fetchall()
    conn.close()
    return datos


def obtener_asistencia_estudiante(id_estudiante):
    """{id_grupo: {"clases": clases dadas en el grupo, "P": n, "A": n…}} de los grupos donde está o estuvo."""
    conn = obtener_conexion()
    datos = {g: {"clases": n} for g, n in conn.execute('''
        SELECT ge.id_grupo, COUNT(s.id_sesion) FROM GrupoEstudiantes ge
        LEFT JOIN SesionesAsistencia s ON s.id_grupo = ge.id_grupo
        WHERE ge.id_estudiante=? GROUP BY ge.id_grupo''', (id_estudiante,))}
    for g, estado, n in conn.execute('''
            SELECT s.id_grupo, d.estado_asistencia, COUNT(*) FROM DetalleAsistencia d
            JOIN SesionesAsistencia s ON d.id_sesion = s.id_sesion
            WHERE d.id_estudiante=? GROUP BY s.id_grupo, d.estado_asistencia''', (id_estudiante,)):
        if g in datos:
            datos[g][estado] = n
    conn.close()
    return datos


def grupo_con_codigo(codigo, excluir_id=None):
    """Etiqueta del grupo que ya usa ese código, o None. El código de grupo de INATEC no se repite."""
    codigo = (codigo or "").strip().lower()
    return next((etiqueta_grupo(r) for r in obtener_todos_grupos()
                 if codigo and r[18].strip().lower() == codigo and r[0] != excluir_id), None)


def insertar_grupo(id_asignatura, id_centro, id_anio, id_turno, id_usuario, codigo="", temporada="", dias_clase=""):
    """dias_clase: 'Martes,Jueves'."""
    if grupo_con_codigo(codigo):
        return None
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''INSERT INTO Grupos
            (id_asignatura, id_centro, id_anio, id_turno, codigo, temporada, dias_clase, usuario_crea, fecha_creacion)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (id_asignatura, id_centro, id_anio, id_turno, (codigo or "").strip(),
             (temporada or "").strip(), dias_clase or "", id_usuario, ahora))
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()


def actualizar_grupo(id_grupo, id_asignatura, id_centro, id_anio, id_turno, id_usuario, codigo="", temporada="",
                     dias_clase=None):
    """dias_clase None deja los que tenía."""
    if grupo_con_codigo(codigo, id_grupo):
        return False
    conn = obtener_conexion()
    cursor = conn.cursor()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute('''UPDATE Grupos
            SET id_asignatura=?, id_centro=?, id_anio=?, id_turno=?, codigo=?, temporada=?,
                dias_clase=COALESCE(?, dias_clase), usuario_modifica=?, fecha_modificacion=?
            WHERE id_grupo=?''',
            (id_asignatura, id_centro, id_anio, id_turno, (codigo or "").strip(),
             (temporada or "").strip(), dias_clase, id_usuario, ahora, id_grupo))
        # El código es el mismo dato que muestra el Cuaderno Docente
        cursor.execute("UPDATE CuadernoGrupo SET codigo_grupo=? WHERE id_grupo=?",
                       ((codigo or "").strip() or None, id_grupo))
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


def verificar_duplicado_grupo(id_asignatura, id_centro, id_anio, id_turno, excluir_id=None, codigo="", temporada=""):
    """Dos grupos pueden compartir asignatura, sede, año y turno si difieren en el código o la temporada."""
    conn = obtener_conexion()
    res = conn.execute('''SELECT COUNT(*) FROM Grupos
        WHERE id_asignatura=? AND id_centro=? AND id_anio=? AND id_turno=? AND codigo=? AND temporada=?
          AND id_grupo!=?''',
        (id_asignatura, id_centro, id_anio, id_turno, (codigo or "").strip(), (temporada or "").strip(),
         excluir_id or 0)).fetchone()[0] > 0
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
        # Si el estudiante fue dado de baja antes, se reactiva su inscripción existente
        cursor.execute('''INSERT INTO GrupoEstudiantes (id_grupo, id_estudiante, fecha_inscripcion, estado)
                          VALUES (?, ?, ?, 1)
                          ON CONFLICT(id_grupo, id_estudiante)
                          DO UPDATE SET estado=1, fecha_inscripcion=excluded.fecha_inscripcion
                          WHERE GrupoEstudiantes.estado=0''', (id_grupo, id_estudiante, ahora))
        conn.commit()
        return cursor.rowcount > 0  # 0 si ya estaba inscrito y activo
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def importar_estudiantes(id_grupo, estudiantes, fechas, id_usuario):
    """
    Registra e inscribe la lista de cuaderno.lista.leer en una sola transacción.
    - Un estudiante ya registrado (misma cédula) no se modifica: solo se completan su teléfono y sexo si faltan.
    - Quien ya está en el grupo conserva su inscripción. Los retirados del archivo quedan dados de baja.
    - fechas: clases cuya asistencia se importa; las que ya existen en el grupo no se tocan.
    Retorna {"inscritos", "nuevos", "retirados", "sesiones"}; lanza sqlite3.Error si algo falla.
    """
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    r = {"inscritos": 0, "nuevos": 0, "retirados": 0, "sesiones": 0}
    conn = obtener_conexion()
    try:
        with conn:
            id_centro = conn.execute("SELECT id_centro FROM Grupos WHERE id_grupo=?", (id_grupo,)).fetchone()[0]
            ids = []
            for e in estudiantes:
                fila = conn.execute("SELECT id_estudiante FROM Estudiantes WHERE dni=?", (e["cedula"],)).fetchone()
                if fila:
                    id_est = fila[0]
                    conn.execute('''UPDATE Estudiantes SET sexo=COALESCE(sexo, ?),
                                    telefono=COALESCE(NULLIF(telefono, ''), ?) WHERE id_estudiante=?''',
                                 (e["sexo"], e["telefono"], id_est))
                else:
                    id_est = conn.execute(
                        '''INSERT INTO Estudiantes (dni, nombres, apellidos, fecha_nacimiento, direccion, telefono,
                           usuario_crea, fecha_creacion, sexo) VALUES (?, ?, ?, '', '', ?, ?, ?, ?)''',
                        (e["cedula"], e["nombres"], e["apellidos"], e["telefono"], id_usuario, ahora,
                         e["sexo"])).lastrowid
                    r["nuevos"] += 1
                ids.append(id_est)
                if conn.execute('''INSERT OR IGNORE INTO GrupoEstudiantes
                                   (id_grupo, id_estudiante, fecha_inscripcion, estado) VALUES (?, ?, ?, ?)''',
                                (id_grupo, id_est, ahora, int(e["activo"]))).rowcount:
                    r["inscritos"] += 1
                    r["retirados"] += not e["activo"]
                if e["carnet"]:
                    conn.execute('''INSERT OR IGNORE INTO EstudianteCentros
                                    (id_estudiante, id_centro, num_carnet, fecha_registro) VALUES (?, ?, ?, ?)''',
                                 (id_est, id_centro, e["carnet"], ahora))
            for fecha in fechas:
                if conn.execute("SELECT 1 FROM SesionesAsistencia WHERE id_grupo=? AND fecha=?",
                                (id_grupo, fecha.isoformat())).fetchone():
                    continue
                id_sesion = conn.execute('''INSERT INTO SesionesAsistencia
                    (id_grupo, fecha, observaciones, usuario_crea, fecha_creacion) VALUES (?, ?, ?, ?, ?)''',
                    (id_grupo, fecha.isoformat(), "Importada de Excel", id_usuario, ahora)).lastrowid
                conn.executemany('''INSERT INTO DetalleAsistencia (id_sesion, id_estudiante, estado_asistencia,
                                    observacion) VALUES (?, ?, ?, '')''',
                                 [(id_sesion, i, e["marcas"][fecha]) for i, e in zip(ids, estudiantes)
                                  if fecha in e["marcas"]])
                r["sesiones"] += 1
        return r
    finally:
        conn.close()


def desinscribir_estudiante(id_inscripcion):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('UPDATE GrupoEstudiantes SET estado=0 WHERE id_inscripcion=?', (id_inscripcion,))
    conn.commit()
    conn.close()


def inscripcion_sin_registros(id_inscripcion):
    """True si el estudiante no tiene asistencia ni notas en el grupo (p. ej. se inscribió por error)."""
    conn = obtener_conexion()
    fila = conn.execute('''
        SELECT EXISTS(SELECT 1 FROM DetalleAsistencia da JOIN SesionesAsistencia s ON s.id_sesion = da.id_sesion
                      WHERE s.id_grupo = ge.id_grupo AND da.id_estudiante = ge.id_estudiante)
            OR EXISTS(SELECT 1 FROM Calificaciones c JOIN Evaluaciones e ON e.id_evaluacion = c.id_evaluacion
                      JOIN UnidadesGrupo u ON u.id_unidad = e.id_unidad
                      WHERE u.id_grupo = ge.id_grupo AND c.id_estudiante = ge.id_estudiante)
        FROM GrupoEstudiantes ge WHERE ge.id_inscripcion = ?''', (id_inscripcion,)).fetchone()
    conn.close()
    return bool(fila) and not fila[0]


def eliminar_inscripcion(id_inscripcion):
    """Borra una inscripción hecha por error. No hace nada si el estudiante ya tiene asistencia o notas."""
    if not inscripcion_sin_registros(id_inscripcion):
        return False
    conn = obtener_conexion()
    conn.execute("DELETE FROM GrupoEstudiantes WHERE id_inscripcion=?", (id_inscripcion,))
    conn.commit()
    conn.close()
    return True


def contar_estudiantes_grupo(id_grupo):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM GrupoEstudiantes WHERE id_grupo=? AND estado=1', (id_grupo,))
    total = cursor.fetchone()[0]
    conn.close()
    return total


# =============================================================================
# CUADERNO DOCENTE (INATEC) Y CALIFICACIONES
# =============================================================================

CAMPOS_CUADERNO = [
    "centro_tecnologico", "nivel_formacion", "carrera_curso", "modulo_formativo", "codigo_grupo",
    "carga_horaria", "fecha_inicio", "fecha_fin", "lugar_realizacion", "docente", "sector", "aula",
    "horario", "dias_clase", "nota_minima", "fecha_informe", "concl_programacion", "concl_asistencia",
    "concl_rendimiento", "concl_incidencias", "propuestas_mejora", "val_material", "val_fungible",
    "val_ambientes", "val_condiciones", "val_asesoria", "val_estructura", "val_puntaje", "fecha_valoracion",
    "con_asistencia", "con_proyecto", "con_ponderacion", "con_cualitativa",
]


def _fecha(texto):
    """'AAAA-MM-DD' -> date (o None)."""
    if not texto:
        return None
    return datetime.strptime(texto[:10], "%Y-%m-%d").date()


def grupo_genera_cuaderno(id_grupo):
    """True si el grupo pertenece a una sede marcada para generar el Cuaderno Docente."""
    conn = obtener_conexion()
    row = conn.execute('''SELECT c.genera_cuaderno FROM Grupos g JOIN Centros c ON g.id_centro = c.id_centro
                          WHERE g.id_grupo = ?''', (id_grupo,)).fetchone()
    conn.close()
    return bool(row and row[0])


def obtener_dias_clase(id_grupo):
    """['Martes', 'Jueves'], o [] si no se han indicado."""
    conn = obtener_conexion()
    row = conn.execute("SELECT dias_clase FROM Grupos WHERE id_grupo=?", (id_grupo,)).fetchone()
    conn.close()
    return [d for d in (row[0] if row else "").split(",") if d]


def obtener_cuaderno(id_grupo):
    """Datos guardados del cuaderno como dict, o None si aún no se han registrado."""
    conn = obtener_conexion()
    row = conn.execute(f"SELECT {', '.join(CAMPOS_CUADERNO)} FROM CuadernoGrupo WHERE id_grupo=?",
                       (id_grupo,)).fetchone()
    conn.close()
    if not row:
        return None
    # Los días de clase son del grupo: se pueden cambiar sin abrir el cuaderno
    return {**dict(zip(CAMPOS_CUADERNO, row)), "dias_clase": ",".join(obtener_dias_clase(id_grupo))}


def datos_sugeridos_cuaderno(id_grupo, id_usuario):
    """Valores iniciales para un cuaderno nuevo: del grupo, del docente y del último cuaderno de la misma sede."""
    conn = obtener_conexion()
    g = conn.execute('''SELECT a.nombre_asignatura, t.nombre_turno, t.hora_inicio, t.hora_fin,
                               c.id_centro, c.nombre_centro, c.universidad_inst, g.codigo
                        FROM Grupos g
                        JOIN Asignaturas a ON g.id_asignatura = a.id_asignatura
                        JOIN Turnos t ON g.id_turno = t.id_turno
                        JOIN Centros c ON g.id_centro = c.id_centro
                        WHERE g.id_grupo = ?''', (id_grupo,)).fetchone()
    u = conn.execute("SELECT p_nombre, p_apellido FROM Usuarios WHERE id_usuario=?", (id_usuario,)).fetchone()
    previo = conn.execute('''SELECT cg.centro_tecnologico, cg.lugar_realizacion, cg.sector, cg.nivel_formacion,
                                    cg.docente, cg.nota_minima
                             FROM CuadernoGrupo cg JOIN Grupos g ON cg.id_grupo = g.id_grupo
                             WHERE g.id_centro = ? AND cg.id_grupo != ?
                             ORDER BY cg.fecha_modificacion DESC LIMIT 1''',
                          (g[4] if g else None, id_grupo)).fetchone()
    conn.close()
    datos = {campo: None for campo in CAMPOS_CUADERNO}
    if g:
        asignatura, turno, h_ini, h_fin, _, nombre_centro, universidad, codigo = g
        centro = f"{universidad} - {nombre_centro}" if universidad else nombre_centro
        datos.update(carrera_curso=asignatura, modulo_formativo=asignatura, centro_tecnologico=centro,
                     lugar_realizacion=centro, horario=f"{h_ini} - {h_fin}", codigo_grupo=codigo or None,
                     dias_clase=",".join(obtener_dias_clase(id_grupo)))
    if u:
        datos["docente"] = " ".join(p for p in u if p)
    datos.update(nota_minima=60, con_asistencia=1, con_proyecto=0, con_ponderacion=0, con_cualitativa=0)
    if previo:
        for campo, valor in zip(["centro_tecnologico", "lugar_realizacion", "sector", "nivel_formacion",
                                 "docente", "nota_minima"], previo):
            if valor not in (None, ""):
                datos[campo] = valor
    return datos


def guardar_cuaderno(id_grupo, datos, id_usuario):
    """Inserta o actualiza los datos del cuaderno. Solo se guardan los campos conocidos."""
    campos = [c for c in CAMPOS_CUADERNO if c in datos]
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    columnas = ["id_grupo"] + campos + ["usuario_modifica", "fecha_modificacion"]
    valores = [id_grupo] + [datos[c] for c in campos] + [id_usuario, ahora]
    actualizar = ", ".join(f"{c}=excluded.{c}" for c in columnas[1:])
    conn = obtener_conexion()
    try:
        with conn:
            conn.execute(f'''INSERT INTO CuadernoGrupo ({", ".join(columnas)})
                             VALUES ({", ".join("?" * len(columnas))})
                             ON CONFLICT(id_grupo) DO UPDATE SET {actualizar}''', valores)
            # El código es el mismo dato en el grupo y en el cuaderno
            if (datos.get("codigo_grupo") or "").strip():
                conn.execute("UPDATE OR IGNORE Grupos SET codigo=? WHERE id_grupo=?",
                             (datos["codigo_grupo"].strip(), id_grupo))
            if "dias_clase" in datos:
                conn.execute("UPDATE Grupos SET dias_clase=? WHERE id_grupo=?", (datos["dias_clase"] or "", id_grupo))
    finally:
        conn.close()


CAMPOS_TEXTO_INFORME = ["concl_programacion", "concl_asistencia", "concl_rendimiento", "concl_incidencias",
                        "propuestas_mejora"]


def copiar_grupo(id_origen, id_anio, id_turno, codigo, temporada, fecha_inicio, fecha_fin, dias_clase, fechas,
                 copiar_textos, id_usuario):
    """
    Crea un grupo con la misma asignatura y sede que id_origen y copia sus datos generales, unidades,
    actividades y evaluaciones. No copia estudiantes, asistencia, notas, incidencias ni valoración.
    fechas: {id_actividad del origen: 'AAAA-MM-DD' o None}. Todo se guarda en una transacción.
    Retorna el id del grupo nuevo; lanza sqlite3.Error si no se pudo crear.
    """
    if grupo_con_codigo(codigo):
        raise sqlite3.IntegrityError(f"El código de grupo «{codigo}» ya está en uso.")
    datos = obtener_cuaderno(id_origen) or datos_sugeridos_cuaderno(id_origen, id_usuario)
    descartar = ["fecha_informe", "fecha_valoracion"] + [c for c in CAMPOS_CUADERNO if c.startswith("val_")]
    if not copiar_textos:
        descartar += CAMPOS_TEXTO_INFORME
    datos.update({c: None for c in descartar})
    datos.update(codigo_grupo=codigo.strip() or None, fecha_inicio=fecha_inicio, fecha_fin=fecha_fin, dias_clase=dias_clase)

    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = obtener_conexion()
    try:
        with conn:
            asignatura, centro, turno_origen = conn.execute(
                "SELECT id_asignatura, id_centro, id_turno FROM Grupos WHERE id_grupo=?", (id_origen,)).fetchone()
            if turno_origen != id_turno:
                datos["horario"] = " - ".join(conn.execute(
                    "SELECT hora_inicio, hora_fin FROM Turnos WHERE id_turno=?", (id_turno,)).fetchone())
            nuevo = conn.execute('''INSERT INTO Grupos
                (id_asignatura, id_centro, id_anio, id_turno, codigo, temporada, dias_clase, usuario_crea, fecha_creacion)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (asignatura, centro, id_anio, id_turno, codigo.strip(), temporada.strip(), dias_clase or "", id_usuario,
                 ahora)).lastrowid
            columnas = ["id_grupo"] + CAMPOS_CUADERNO + ["usuario_modifica", "fecha_modificacion"]
            conn.execute(f"INSERT INTO CuadernoGrupo ({', '.join(columnas)}) "
                         f"VALUES ({', '.join('?' * len(columnas))})",
                         [nuevo] + [datos[c] for c in CAMPOS_CUADERNO] + [id_usuario, ahora])
            for id_unidad, *campos in conn.execute(
                    "SELECT id_unidad, numero, nombre, capacidad, peso FROM UnidadesGrupo WHERE id_grupo=?",
                    (id_origen,)).fetchall():
                unidad = conn.execute("INSERT INTO UnidadesGrupo (id_grupo, numero, nombre, capacidad, peso) "
                                      "VALUES (?, ?, ?, ?, ?)", (nuevo, *campos)).lastrowid
                for id_act, orden, actividad, horas in conn.execute(
                        "SELECT id_actividad, orden, actividad, horas FROM PlanActividades "
                        "WHERE id_unidad=? ORDER BY orden, id_actividad", (id_unidad,)).fetchall():
                    conn.execute("INSERT INTO PlanActividades (id_unidad, orden, actividad, horas, fecha) "
                                 "VALUES (?, ?, ?, ?, ?)", (unidad, orden, actividad, horas, fechas.get(id_act)))
                for id_ev, *campos in conn.execute(
                        "SELECT id_evaluacion, orden, nombre, puntos, instrumento, saberes FROM Evaluaciones "
                        "WHERE id_unidad=? ORDER BY orden, id_evaluacion", (id_unidad,)).fetchall():
                    copia = conn.execute("INSERT INTO Evaluaciones (id_unidad, orden, nombre, puntos, instrumento, saberes) "
                                         "VALUES (?, ?, ?, ?, ?, ?)", (unidad, *campos)).lastrowid
                    conn.execute("INSERT INTO CriteriosEvaluacion (id_evaluacion, orden, texto) SELECT ?, orden, texto "
                                 "FROM CriteriosEvaluacion WHERE id_evaluacion=? ORDER BY orden, id_criterio", (copia, id_ev))
        return nuevo
    finally:
        conn.close()


def _textos_repetidos(id_grupo):
    """Campos del informe con el mismo texto que otro grupo: probablemente falta adaptarlos."""
    conn = obtener_conexion()
    repetidos = [c for c in CAMPOS_TEXTO_INFORME if conn.execute(
        f"""SELECT EXISTS(SELECT 1 FROM CuadernoGrupo a JOIN CuadernoGrupo b ON TRIM(a.{c}) = TRIM(b.{c})
            WHERE a.id_grupo=? AND b.id_grupo!=a.id_grupo AND TRIM(a.{c}) != '')""", (id_grupo,)).fetchone()[0]]
    conn.close()
    return repetidos


# --- Unidades didácticas ---

def obtener_unidades(id_grupo):
    """[(id_unidad, numero, nombre)] ordenadas por número."""
    conn = obtener_conexion()
    datos = conn.execute("SELECT id_unidad, numero, nombre FROM UnidadesGrupo WHERE id_grupo=? ORDER BY numero",
                         (id_grupo,)).fetchall()
    conn.close()
    return datos


def guardar_unidad(id_grupo, numero, nombre, id_unidad=None):
    """Crea o renombra una unidad. Retorna False si el número ya existe en el grupo."""
    conn = obtener_conexion()
    try:
        with conn:
            if id_unidad:
                conn.execute("UPDATE UnidadesGrupo SET numero=?, nombre=? WHERE id_unidad=?", (numero, nombre, id_unidad))
            else:
                conn.execute("INSERT INTO UnidadesGrupo (id_grupo, numero, nombre) VALUES (?, ?, ?)",
                             (id_grupo, numero, nombre))
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def obtener_pesos(id_grupo):
    """{id_unidad: porcentaje de la nota final, o None}, en el orden de las unidades."""
    conn = obtener_conexion()
    pesos = dict(conn.execute("SELECT id_unidad, peso FROM UnidadesGrupo WHERE id_grupo=? ORDER BY numero", (id_grupo,)))
    conn.close()
    return pesos


def guardar_pesos(pesos):
    """pesos: {id_unidad: porcentaje}."""
    conn = obtener_conexion()
    try:
        with conn:
            conn.executemany("UPDATE UnidadesGrupo SET peso=? WHERE id_unidad=?", [(p, u) for u, p in pesos.items()])
    finally:
        conn.close()


def eliminar_unidad(id_unidad):
    """Elimina la unidad con sus actividades, evaluaciones y notas."""
    conn = obtener_conexion()
    try:
        with conn:
            conn.execute("DELETE FROM UnidadesGrupo WHERE id_unidad=?", (id_unidad,))
    finally:
        conn.close()


# --- Plan calendario ---

def obtener_plan(id_grupo):
    """[(id_actividad, id_unidad, numero_unidad, actividad, horas, fecha, impartida, incidencias, estrategia)]"""
    conn = obtener_conexion()
    datos = conn.execute('''SELECT p.id_actividad, u.id_unidad, u.numero, p.actividad, p.horas, p.fecha,
                                   p.impartida, p.incidencias, p.estrategia
                            FROM PlanActividades p JOIN UnidadesGrupo u ON p.id_unidad = u.id_unidad
                            WHERE u.id_grupo = ?
                            ORDER BY u.numero, p.orden, p.id_actividad''', (id_grupo,)).fetchall()
    conn.close()
    return datos


def guardar_actividad(id_unidad, actividad, horas, fecha, impartida, incidencias, estrategia, id_actividad=None):
    """impartida: 1 (Sí), 0 (No) o None (sin indicar). fecha: 'AAAA-MM-DD' o None."""
    conn = obtener_conexion()
    try:
        with conn:
            if id_actividad:
                conn.execute('''UPDATE PlanActividades SET id_unidad=?, actividad=?, horas=?, fecha=?, impartida=?,
                                incidencias=?, estrategia=? WHERE id_actividad=?''',
                             (id_unidad, actividad, horas, fecha, impartida, incidencias, estrategia, id_actividad))
                return id_actividad
            orden = conn.execute("SELECT COALESCE(MAX(orden), 0) + 1 FROM PlanActividades WHERE id_unidad=?",
                                 (id_unidad,)).fetchone()[0]
            cur = conn.execute('''INSERT INTO PlanActividades (id_unidad, orden, actividad, horas, fecha, impartida,
                                  incidencias, estrategia) VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                               (id_unidad, orden, actividad, horas, fecha, impartida, incidencias, estrategia))
            return cur.lastrowid
    finally:
        conn.close()


def marcar_impartidas(ids, impartida):
    """Marca varias actividades del plan: 1 (Sí), 0 (No) o None (sin indicar)."""
    conn = obtener_conexion()
    try:
        with conn:
            conn.executemany("UPDATE PlanActividades SET impartida=? WHERE id_actividad=?", [(impartida, i) for i in ids])
    finally:
        conn.close()


def eliminar_actividad(id_actividad):
    conn = obtener_conexion()
    try:
        with conn:
            conn.execute("DELETE FROM PlanActividades WHERE id_actividad=?", (id_actividad,))
    finally:
        conn.close()


# --- Evaluaciones y calificaciones ---

def obtener_evaluaciones(id_grupo):
    """[(id_evaluacion, id_unidad, numero_unidad, nombre, puntos)] ordenadas por unidad."""
    conn = obtener_conexion()
    datos = conn.execute('''SELECT e.id_evaluacion, u.id_unidad, u.numero, e.nombre, e.puntos
                            FROM Evaluaciones e JOIN UnidadesGrupo u ON e.id_unidad = u.id_unidad
                            WHERE u.id_grupo = ?
                            ORDER BY u.numero, e.orden, e.id_evaluacion''', (id_grupo,)).fetchall()
    conn.close()
    return datos


def guardar_evaluacion(id_unidad, nombre, puntos, id_evaluacion=None):
    conn = obtener_conexion()
    try:
        with conn:
            if id_evaluacion:
                conn.execute("UPDATE Evaluaciones SET id_unidad=?, nombre=?, puntos=? WHERE id_evaluacion=?",
                             (id_unidad, nombre, puntos, id_evaluacion))
                _recalcular(conn, id_evaluacion)
                return id_evaluacion
            orden = conn.execute("SELECT COALESCE(MAX(orden), 0) + 1 FROM Evaluaciones WHERE id_unidad=?",
                                 (id_unidad,)).fetchone()[0]
            cur = conn.execute("INSERT INTO Evaluaciones (id_unidad, orden, nombre, puntos) VALUES (?, ?, ?, ?)",
                               (id_unidad, orden, nombre, puntos))
            return cur.lastrowid
    finally:
        conn.close()


def obtener_proyecto(id_grupo):
    """Lo que el proyecto de evaluación agrega: ({id_unidad: capacidad}, {id_evaluacion: (instrumento, fecha)})."""
    conn = obtener_conexion()
    capacidades = dict(conn.execute("SELECT id_unidad, capacidad FROM UnidadesGrupo WHERE id_grupo=?", (id_grupo,)))
    evaluaciones = {i: (instrumento, fecha) for i, instrumento, fecha in conn.execute(
        """SELECT e.id_evaluacion, e.instrumento, e.fecha FROM Evaluaciones e
           JOIN UnidadesGrupo u ON e.id_unidad = u.id_unidad WHERE u.id_grupo=?""", (id_grupo,))}
    conn.close()
    return capacidades, evaluaciones


def guardar_capacidad(id_unidad, capacidad):
    """Elemento de competencia o capacidades que evalúa la unidad."""
    conn = obtener_conexion()
    try:
        with conn:
            conn.execute("UPDATE UnidadesGrupo SET capacidad=? WHERE id_unidad=?", (capacidad or None, id_unidad))
    finally:
        conn.close()


def guardar_instrumento(id_evaluacion, instrumento, fecha):
    """Con qué instrumento y qué día ('AAAA-MM-DD' o None) se aplica una evaluación."""
    conn = obtener_conexion()
    try:
        with conn:
            conn.execute("UPDATE Evaluaciones SET instrumento=?, fecha=? WHERE id_evaluacion=?",
                         (instrumento or None, fecha or None, id_evaluacion))
    finally:
        conn.close()


def obtener_instrumentos(id_grupo):
    """
    Evaluaciones que se califican por criterios: {id_evaluacion: {"tipo", "fecha", "saberes",
    "criterios": [(id_criterio, texto)], "marcas": {(id_criterio, id_estudiante): valor}}}
    """
    conn = obtener_conexion()
    datos = {}
    for id_ev, tipo, fecha, saberes, id_c, texto in conn.execute(
            """SELECT e.id_evaluacion, e.instrumento, e.fecha, e.saberes, c.id_criterio, c.texto
               FROM CriteriosEvaluacion c JOIN Evaluaciones e ON e.id_evaluacion = c.id_evaluacion
               JOIN UnidadesGrupo u ON u.id_unidad = e.id_unidad
               WHERE u.id_grupo=? ORDER BY e.id_evaluacion, c.orden, c.id_criterio""", (id_grupo,)):
        datos.setdefault(id_ev, {"tipo": tipo, "fecha": fecha, "saberes": saberes, "criterios": [], "marcas": {}})[
            "criterios"].append((id_c, texto))
    for id_ev, id_c, id_est, valor in conn.execute(
            """SELECT c.id_evaluacion, m.id_criterio, m.id_estudiante, m.valor
               FROM MarcasCriterio m JOIN CriteriosEvaluacion c ON c.id_criterio = m.id_criterio
               JOIN Evaluaciones e ON e.id_evaluacion = c.id_evaluacion
               JOIN UnidadesGrupo u ON u.id_unidad = e.id_unidad WHERE u.id_grupo=?""", (id_grupo,)):
        datos[id_ev]["marcas"][id_c, id_est] = valor
    conn.close()
    return datos


def _con_marcas(conn, id_evaluacion):
    return {r[0] for r in conn.execute("""SELECT DISTINCT m.id_estudiante FROM MarcasCriterio m
        JOIN CriteriosEvaluacion c ON c.id_criterio = m.id_criterio WHERE c.id_evaluacion=?""", (id_evaluacion,))}


def _recalcular(conn, id_evaluacion, antes=()):
    """
    Pone la nota que sale de los criterios. Con un criterio sin marcar queda pendiente. Las notas de quienes nunca se
    han calificado con el instrumento no se tocan. antes: estudiantes que tenían marcas antes del cambio.
    """
    tipo, puntos = conn.execute("SELECT instrumento, puntos FROM Evaluaciones WHERE id_evaluacion=?",
                                (id_evaluacion,)).fetchone()
    criterios = [r[0] for r in conn.execute("SELECT id_criterio FROM CriteriosEvaluacion WHERE id_evaluacion=?",
                                            (id_evaluacion,))]
    for id_est in _con_marcas(conn, id_evaluacion) | set(antes):
        marcas = dict(conn.execute("""SELECT m.id_criterio, m.valor FROM MarcasCriterio m JOIN CriteriosEvaluacion c
            ON c.id_criterio = m.id_criterio WHERE c.id_evaluacion=? AND m.id_estudiante=?""", (id_evaluacion, id_est)))
        nota = instrumentos.nota(tipo, [marcas.get(c) for c in criterios], puntos)
        conn.execute("DELETE FROM Calificaciones WHERE id_evaluacion=? AND id_estudiante=?", (id_evaluacion, id_est))
        if nota is not None:
            conn.execute("INSERT INTO Calificaciones (id_evaluacion, id_estudiante, nota) VALUES (?, ?, ?)",
                         (id_evaluacion, id_est, nota))


def guardar_criterios(id_evaluacion, tipo, fecha, saberes, criterios):
    """
    criterios: [(id_criterio o None si es nuevo, texto)] en orden; los que no estén se eliminan con sus marcas.
    Al cambiar de tipo se borran las marcas, porque un Sí no equivale a un valor de la escala.
    """
    conn = obtener_conexion()
    try:
        with conn:
            antes = _con_marcas(conn, id_evaluacion)
            anterior = conn.execute("SELECT instrumento FROM Evaluaciones WHERE id_evaluacion=?",
                                    (id_evaluacion,)).fetchone()[0]
            conn.execute("UPDATE Evaluaciones SET instrumento=?, fecha=?, saberes=? WHERE id_evaluacion=?",
                         (tipo, fecha or None, saberes or None, id_evaluacion))
            quedan = [i for i, _ in criterios if i]
            conn.execute(f"DELETE FROM CriteriosEvaluacion WHERE id_evaluacion=? "
                         f"AND id_criterio NOT IN ({','.join('?' * len(quedan))})", (id_evaluacion, *quedan))
            if anterior != tipo:
                conn.execute("DELETE FROM MarcasCriterio WHERE id_criterio IN "
                             "(SELECT id_criterio FROM CriteriosEvaluacion WHERE id_evaluacion=?)", (id_evaluacion,))
            for orden, (id_c, texto) in enumerate(criterios):
                if id_c:
                    conn.execute("UPDATE CriteriosEvaluacion SET orden=?, texto=? WHERE id_criterio=?", (orden, texto, id_c))
                else:
                    conn.execute("INSERT INTO CriteriosEvaluacion (id_evaluacion, orden, texto) VALUES (?, ?, ?)",
                                 (id_evaluacion, orden, texto))
            _recalcular(conn, id_evaluacion, antes)
    finally:
        conn.close()


def guardar_marcas(id_evaluacion, marcas):
    """marcas: {(id_criterio, id_estudiante): valor o None para quitarla}. Actualiza las notas. False si algo no es válido."""
    conn = obtener_conexion()
    try:
        with conn:
            tipo = conn.execute("SELECT instrumento FROM Evaluaciones WHERE id_evaluacion=?", (id_evaluacion,)).fetchone()[0]
            suyos = {r[0] for r in conn.execute("SELECT id_criterio FROM CriteriosEvaluacion WHERE id_evaluacion=?",
                                                (id_evaluacion,))}
            if not all(c in suyos and (v is None or instrumentos.valido(tipo, v)) for (c, _), v in marcas.items()):
                return False
            antes = _con_marcas(conn, id_evaluacion)
            for clave, valor in marcas.items():
                conn.execute("DELETE FROM MarcasCriterio WHERE id_criterio=? AND id_estudiante=?", clave)
                if valor is not None:
                    conn.execute("INSERT INTO MarcasCriterio (id_criterio, id_estudiante, valor) VALUES (?, ?, ?)",
                                 (*clave, valor))
            _recalcular(conn, id_evaluacion, antes)
            return True
    finally:
        conn.close()


def quitar_criterios(id_evaluacion):
    """La evaluación vuelve a calificarse a mano. Las notas que ya tenía se conservan."""
    conn = obtener_conexion()
    try:
        with conn:
            conn.execute("DELETE FROM CriteriosEvaluacion WHERE id_evaluacion=?", (id_evaluacion,))
    finally:
        conn.close()


def eliminar_evaluacion(id_evaluacion):
    """Elimina la evaluación y sus notas."""
    conn = obtener_conexion()
    try:
        with conn:
            conn.execute("DELETE FROM Evaluaciones WHERE id_evaluacion=?", (id_evaluacion,))
    finally:
        conn.close()


def obtener_calificaciones(id_grupo):
    """{(id_evaluacion, id_estudiante): nota} de todas las evaluaciones del grupo."""
    conn = obtener_conexion()
    rows = conn.execute('''SELECT c.id_evaluacion, c.id_estudiante, c.nota
                           FROM Calificaciones c
                           JOIN Evaluaciones e ON c.id_evaluacion = e.id_evaluacion
                           JOIN UnidadesGrupo u ON e.id_unidad = u.id_unidad
                           WHERE u.id_grupo = ?''', (id_grupo,)).fetchall()
    conn.close()
    return {(ev, est): nota for ev, est, nota in rows}


def guardar_calificacion(id_evaluacion, id_estudiante, nota):
    """Guarda una nota; None la borra. Rechaza notas fuera de 0..puntos de la evaluación."""
    conn = obtener_conexion()
    try:
        with conn:
            if nota is None:
                for tabla in ("Calificaciones", "Reforzamientos"):
                    conn.execute(f"DELETE FROM {tabla} WHERE id_evaluacion=? AND id_estudiante=?",
                                 (id_evaluacion, id_estudiante))
                return True
            maximo = conn.execute("SELECT puntos FROM Evaluaciones WHERE id_evaluacion=?",
                                  (id_evaluacion,)).fetchone()[0]
            if not 0 <= nota <= maximo:
                return False
            conn.execute('''INSERT INTO Calificaciones (id_evaluacion, id_estudiante, nota) VALUES (?, ?, ?)
                            ON CONFLICT(id_evaluacion, id_estudiante) DO UPDATE SET nota=excluded.nota''',
                         (id_evaluacion, id_estudiante, nota))
            return True
    finally:
        conn.close()


def guardar_calificaciones(id_evaluacion, notas):
    """Guarda varias notas [(id_estudiante, nota)] a la vez: todas o, si alguna no es válida, ninguna."""
    conn = obtener_conexion()
    try:
        with conn:
            maximo = conn.execute("SELECT puntos FROM Evaluaciones WHERE id_evaluacion=?",
                                  (id_evaluacion,)).fetchone()[0]
            if not all(0 <= n <= maximo for _, n in notas):
                return False
            conn.executemany('''INSERT INTO Calificaciones (id_evaluacion, id_estudiante, nota) VALUES (?, ?, ?)
                                ON CONFLICT(id_evaluacion, id_estudiante) DO UPDATE SET nota=excluded.nota''',
                             [(id_evaluacion, e, n) for e, n in notas])
            return True
    finally:
        conn.close()


def obtener_reforzamientos(id_grupo):
    """{(id_evaluacion, id_estudiante): [notas anteriores, de la primera a la última]}"""
    conn = obtener_conexion()
    datos = {}
    for id_ev, id_est, nota in conn.execute('''SELECT r.id_evaluacion, r.id_estudiante, r.nota_anterior
                                               FROM Reforzamientos r
                                               JOIN Evaluaciones e ON e.id_evaluacion = r.id_evaluacion
                                               JOIN UnidadesGrupo u ON u.id_unidad = e.id_unidad
                                               WHERE u.id_grupo=? ORDER BY r.id_reforzamiento''', (id_grupo,)):
        datos.setdefault((id_ev, id_est), []).append(nota)
    conn.close()
    return datos


def guardar_reforzamiento(id_evaluacion, id_estudiante, anterior, nota=None):
    """
    Conserva la nota anterior y, si se indica, pone la del reforzamiento. Sin nota: ya se cambió, porque sale de los
    criterios. False, sin guardar nada, si la nota no es válida.
    """
    conn = obtener_conexion()
    try:
        with conn:
            maximo = conn.execute("SELECT puntos FROM Evaluaciones WHERE id_evaluacion=?", (id_evaluacion,)).fetchone()[0]
            if nota is not None and not 0 <= nota <= maximo:
                return False
            conn.execute("INSERT INTO Reforzamientos (id_evaluacion, id_estudiante, nota_anterior, fecha) VALUES (?, ?, ?, ?)",
                         (id_evaluacion, id_estudiante, anterior, datetime.now().strftime("%Y-%m-%d")))
            if nota is not None:
                conn.execute("UPDATE Calificaciones SET nota=? WHERE id_evaluacion=? AND id_estudiante=?",
                             (nota, id_evaluacion, id_estudiante))
            return True
    finally:
        conn.close()


def quitar_reforzamiento(id_evaluacion, id_estudiante, restaurar=True):
    """Quita el último reforzamiento; con restaurar, vuelve la nota que había."""
    conn = obtener_conexion()
    try:
        with conn:
            fila = conn.execute("SELECT id_reforzamiento, nota_anterior FROM Reforzamientos WHERE id_evaluacion=? "
                                "AND id_estudiante=? ORDER BY id_reforzamiento DESC LIMIT 1",
                                (id_evaluacion, id_estudiante)).fetchone()
            if not fila:
                return
            conn.execute("DELETE FROM Reforzamientos WHERE id_reforzamiento=?", (fila[0],))
            if restaurar:
                conn.execute("UPDATE Calificaciones SET nota=? WHERE id_evaluacion=? AND id_estudiante=?",
                             (fila[1], id_evaluacion, id_estudiante))
    finally:
        conn.close()


def obtener_ausencias(id_grupo):
    """{id_estudiante: (ausencias, clases con marca)}. Excusas y justificadas también son ausencias."""
    conn = obtener_conexion()
    datos = {e: (a, n) for e, a, n in conn.execute(
        """SELECT d.id_estudiante, SUM(d.estado_asistencia IN ('A', 'E', 'J')), COUNT(*)
           FROM DetalleAsistencia d JOIN SesionesAsistencia s ON s.id_sesion = d.id_sesion
           WHERE s.id_grupo=? AND d.estado_asistencia IN ('P', 'T', 'A', 'E', 'J') GROUP BY d.id_estudiante""", (id_grupo,))}
    conn.close()
    return datos


def obtener_datos_cuaderno(id_grupo):
    """Arma el diccionario que espera cuaderno.generador (ver su docstring)."""
    cuaderno = obtener_cuaderno(id_grupo) or datos_sugeridos_cuaderno(id_grupo, None)
    datos = dict(cuaderno)
    for campo in ("fecha_inicio", "fecha_fin", "fecha_informe", "fecha_valoracion"):
        datos[campo] = _fecha(datos.get(campo))
    datos["dias_clase"] = [d for d in (datos.get("dias_clase") or "").split(",") if d]

    conn = obtener_conexion()
    g = conn.execute('''SELECT t.nombre_turno, g.id_centro, g.temporada, c.logo_innovacion
                        FROM Grupos g JOIN Turnos t ON g.id_turno = t.id_turno JOIN Centros c ON c.id_centro = g.id_centro
                        WHERE g.id_grupo=?''', (id_grupo,)).fetchone()
    datos["turno"] = g[0] if g else None
    datos["temporada"] = nombre_temporada(g[2]) if g else ""
    id_centro = g[1] if g else None
    datos["logo_innovacion"] = g[3] if g else 0

    estudiantes = conn.execute('''
        SELECT e.id_estudiante, e.nombres, e.apellidos, e.dni, e.sexo, ec.num_carnet, ge.estado
        FROM GrupoEstudiantes ge
        JOIN Estudiantes e ON ge.id_estudiante = e.id_estudiante
        LEFT JOIN EstudianteCentros ec ON ec.id_estudiante = e.id_estudiante AND ec.id_centro = ?
        WHERE ge.id_grupo = ?
        ORDER BY e.apellidos, e.nombres''', (id_centro, id_grupo)).fetchall()
    datos["estudiantes"] = [{"id": r[0], "nombre": f"{r[1]} {r[2]}", "cedula": r[3], "sexo": r[4],
                             "carnet": r[5], "activo": bool(r[6])} for r in estudiantes]

    sesiones = {}
    for id_s, fecha in conn.execute("SELECT id_sesion, fecha FROM SesionesAsistencia WHERE id_grupo=? ORDER BY fecha",
                                    (id_grupo,)).fetchall():
        sesiones[id_s] = {"fecha": _fecha(fecha), "estados": {}}
    if sesiones:
        marcas = ",".join("?" * len(sesiones))
        for id_s, id_est, estado in conn.execute(
                f"SELECT id_sesion, id_estudiante, estado_asistencia FROM DetalleAsistencia WHERE id_sesion IN ({marcas})",
                list(sesiones)).fetchall():
            sesiones[id_s]["estados"][id_est] = estado
    datos["sesiones"] = sorted(sesiones.values(), key=lambda s: s["fecha"])
    conn.close()

    capacidades, instrumentos = obtener_proyecto(id_grupo)
    pesos = obtener_pesos(id_grupo)
    unidades = {id_u: {"numero": num, "nombre": nombre, "capacidad": capacidades.get(id_u), "peso": pesos.get(id_u),
                       "actividades": [], "evaluaciones": []}
                for id_u, num, nombre in obtener_unidades(id_grupo)}
    for _, id_u, _, actividad, horas, fecha, impartida, incid, estrat in obtener_plan(id_grupo):
        unidades[id_u]["actividades"].append({"actividad": actividad, "horas": horas, "fecha": _fecha(fecha),
                                              "impartida": impartida, "incidencias": incid, "estrategia": estrat})
    por_criterios = obtener_instrumentos(id_grupo)
    for id_ev, id_u, _, nombre, puntos in obtener_evaluaciones(id_grupo):
        ins = por_criterios.get(id_ev, {"saberes": None, "criterios": [], "marcas": {}})
        unidades[id_u]["evaluaciones"].append({"id": id_ev, "nombre": nombre, "puntos": puntos,
                                               "saberes": ins["saberes"], "marcas": ins["marcas"],
                                               "criterios": [{"id": i, "texto": t} for i, t in ins["criterios"]],
                                               "instrumento": instrumentos[id_ev][0],
                                               "fecha": _fecha(instrumentos[id_ev][1])})
    datos["unidades"] = sorted(unidades.values(), key=lambda u: u["numero"])
    datos["notas"] = obtener_calificaciones(id_grupo)
    datos["reforzados"] = {k: v[0] for k, v in obtener_reforzamientos(id_grupo).items() if k in datos["notas"]}
    datos["textos_repetidos"] = _textos_repetidos(id_grupo)
    return datos


# --- HORARIO DE LA ESCUELA ---

def horario_activo():
    """Es opcional: solo se ve en el menú si se activa en Configuración."""
    conn = obtener_conexion()
    fila = conn.execute("SELECT valor FROM Ajustes WHERE clave='horario'").fetchone()
    conn.close()
    return bool(fila and fila[0] == "1")


def activar_horario(si):
    conn = obtener_conexion()
    conn.execute("INSERT OR REPLACE INTO Ajustes (clave, valor) VALUES ('horario', ?)", ("1" if si else "0",))
    conn.commit()
    conn.close()


def obtener_horarios():
    """[(id, nombre)], el último modificado primero."""
    conn = obtener_conexion()
    filas = conn.execute("SELECT id_horario, nombre FROM Horarios ORDER BY fecha_modificacion DESC, id_horario DESC").fetchall()
    conn.close()
    return filas


def obtener_horario(id_horario):
    conn = obtener_conexion()
    fila = conn.execute("SELECT datos FROM Horarios WHERE id_horario=?", (id_horario,)).fetchone()
    conn.close()
    return json.loads(fila[0]) if fila else None


def guardar_horario(datos, id_usuario, id_horario=None):
    """Crea el horario, o actualiza el indicado. Devuelve su id."""
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    texto = json.dumps(datos, ensure_ascii=False)
    nombre = datos["nombre"] + (f" · {datos['turno']}" if datos.get("turno") else "")
    conn = obtener_conexion()
    try:
        if id_horario is None:
            id_horario = conn.execute("INSERT INTO Horarios (nombre, datos, usuario_modifica, fecha_modificacion) VALUES (?, ?, ?, ?)",
                                      (nombre, texto, id_usuario, ahora)).lastrowid
        else:
            conn.execute("UPDATE Horarios SET nombre=?, datos=?, usuario_modifica=?, fecha_modificacion=? WHERE id_horario=?",
                         (nombre, texto, id_usuario, ahora, id_horario))
        conn.commit()
    finally:
        conn.close()
    return id_horario


def eliminar_horario(id_horario):
    conn = obtener_conexion()
    conn.execute("DELETE FROM Horarios WHERE id_horario=?", (id_horario,))
    conn.commit()
    conn.close()


# =============================================================================
# CONTROL DE EJECUCIÓN
# =============================================================================

if __name__ == "__main__":
    # Si ejecutas "py database.py", se borra y recrea TODO (previa confirmación).
    print(f">>> Se borrará la base de datos: {DB_NAME}")
    if input(">>> Escriba BORRAR para confirmar: ").strip() == "BORRAR":
        inicializar_db(recrear=True)
    else:
        print(">>> Cancelado.")
else:
    # Si lo importa main.py, solo asegura que las tablas existan (sin borrar nada).
    inicializar_db(recrear=False)