"""Pruebas de database.py. Ejecutar con: python3 -m unittest discover -s tests -v"""
import os
import re
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

# Aislar los datos ANTES de importar database (al importarse crea la base)
_TMP = tempfile.mkdtemp(prefix="spae_tests_")
os.environ["XDG_DATA_HOME"] = os.environ["APPDATA"] = _TMP  # Linux y Windows
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database as db  # noqa: E402

PWD = "Clave#2026x"
HASH_FILTRADO = "9bf4dd1573afc0a8d975974440acf1527b234a105d20dd1431a32d10c0c94ec5"


class BaseTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=_TMP)
        db.DB_NAME = os.path.join(self.dir, "test.db")
        db.PBKDF2_ITERACIONES = 1_000  # Acelera las pruebas; el formato es el mismo
        db.inicializar_db()
        self.id_admin = db.crear_usuario_inicial("admin", PWD, None, "Ana", None)
        self.roles = {r[1]: r[0] for r in db.obtener_todos_roles()}

    def ejecutar(self, sql, params=()):
        conn = db.obtener_conexion()
        fila = conn.execute(sql, params).fetchone()
        conn.commit()
        conn.close()
        return fila

    def nuevo_docente(self, username="doc"):
        return db.insertar_usuario(username, PWD, None, "Doc", None, self.roles["Docente"], self.id_admin)


class TestPrimerArranque(BaseTest):
    def test_admin_inicial_es_creador_y_solo_una_vez(self):
        self.assertEqual(db.obtener_rol_usuario(self.id_admin), "Creador")
        self.assertFalse(db.debe_cambiar_password(self.id_admin))
        self.assertIsNone(db.crear_usuario_inicial("otro", PWD, None, "X", None))

    def test_no_existe_usuario_semilla(self):
        self.assertIsNone(db.login_usuario("RafaelTeach", "cualquiera"))

    @unittest.skipIf(os.name == "nt", "Windows no usa permisos POSIX")
    def test_permisos_de_archivo(self):
        self.assertEqual(stat.S_IMODE(os.stat(db.DB_NAME).st_mode), 0o600)


class TestPasswords(BaseTest):
    def test_hash_con_sal_por_usuario(self):
        h1, h2 = db.hashear_password(PWD), db.hashear_password(PWD)
        self.assertNotEqual(h1, h2)
        self.assertTrue(h1.startswith("pbkdf2_sha256$"))
        self.assertTrue(db.verificar_password(PWD, h1))
        self.assertFalse(db.verificar_password(PWD.lower(), h1))
        self.assertFalse(db.verificar_password(PWD, "pbkdf2_sha256$roto"))

    def test_migra_hash_sha256_antiguo(self):
        uid = self.nuevo_docente()
        legado = db._hash_sha256_legacy("Vieja#2020")
        self.ejecutar("UPDATE Usuarios SET password_hash=? WHERE id_usuario=?", (legado, uid))
        self.assertIsNone(db.login_usuario("doc", "otra"))
        self.assertEqual(self.ejecutar("SELECT password_hash FROM Usuarios WHERE id_usuario=?", (uid,))[0], legado)
        self.assertTrue(db.login_usuario("doc", "Vieja#2020"))
        nuevo = self.ejecutar("SELECT password_hash FROM Usuarios WHERE id_usuario=?", (uid,))[0]
        self.assertTrue(nuevo.startswith("pbkdf2_sha256$"))
        self.assertTrue(db.login_usuario("doc", "Vieja#2020"))

    def test_migra_texto_plano(self):
        uid = self.nuevo_docente()
        self.ejecutar("UPDATE Usuarios SET password_hash='plana 1' WHERE id_usuario=?", (uid,))
        self.assertIsNone(db.login_usuario("doc", "plana"))
        self.assertTrue(db.login_usuario("doc", "plana 1"))
        self.assertTrue(self.ejecutar("SELECT password_hash FROM Usuarios WHERE id_usuario=?",
                                      (uid,))[0].startswith("pbkdf2_sha256$"))

    def test_espacios_en_password_son_validos(self):
        db.cambiar_password(self.id_admin, "Nueva#2026 ")
        self.assertTrue(db.login_usuario("admin", "Nueva#2026 "))
        self.assertIsNone(db.login_usuario("admin", "Nueva#2026"))

    def test_password_temporal_aleatoria_y_valida(self):
        uid = self.nuevo_docente()
        p1 = db.resetear_password(uid, self.id_admin)
        p2 = db.resetear_password(uid, self.id_admin)
        self.assertNotEqual(p1, p2)
        self.assertEqual(len(p2), 12)
        for patron in (r"[A-Z]", r"[a-z]", r"\d", r"[^A-Za-z0-9]"):
            self.assertRegex(p2, patron)
        self.assertTrue(db.login_usuario("doc", p2))


class TestCambioObligatorio(BaseTest):
    def test_usuario_creado_por_otro_debe_cambiar(self):
        uid = self.nuevo_docente()
        self.assertTrue(db.debe_cambiar_password(uid))
        db.cambiar_password(uid, "Propia#2026")
        self.assertFalse(db.debe_cambiar_password(uid))
        db.resetear_password(uid, self.id_admin)
        self.assertTrue(db.debe_cambiar_password(uid))

    def test_password_filtrada_obliga_a_cambiar(self):
        uid = self.nuevo_docente()
        db.cambiar_password(uid, "Propia#2026")
        self.ejecutar("UPDATE Usuarios SET password_hash=? WHERE id_usuario=?", (HASH_FILTRADO, uid))
        db.inicializar_db()
        self.assertTrue(db.debe_cambiar_password(uid))


class TestBloqueoPorIntentos(BaseTest):
    def fallar(self, veces, username="admin"):
        for _ in range(veces):
            try:
                db.login_usuario(username, "mala")
            except db.CuentaBloqueada:
                pass

    def test_bloquea_al_quinto_intento_aunque_la_clave_sea_correcta(self):
        self.fallar(db.MAX_INTENTOS_LOGIN - 1)
        with self.assertRaises(db.CuentaBloqueada):
            db.login_usuario("admin", "mala")
        with self.assertRaises(db.CuentaBloqueada):
            db.login_usuario("admin", PWD)

    def test_bloqueo_vencido_reinicia_el_conteo(self):
        self.fallar(db.MAX_INTENTOS_LOGIN)
        pasado = (datetime.now() - timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        self.ejecutar("UPDATE Usuarios SET bloqueado_hasta=? WHERE id_usuario=?", (pasado, self.id_admin))
        self.assertIsNone(db.login_usuario("admin", "mala"))
        self.assertTrue(db.login_usuario("admin", PWD))
        self.assertEqual(self.ejecutar("SELECT intentos_fallidos, bloqueado_hasta FROM Usuarios "
                                       "WHERE id_usuario=?", (self.id_admin,)), (0, None))

    def test_admin_puede_levantar_el_bloqueo(self):
        uid = self.nuevo_docente()
        self.fallar(db.MAX_INTENTOS_LOGIN, "doc")
        db.desbloquear_usuario(uid, self.id_admin)
        self.assertTrue(db.login_usuario("doc", PWD))

    def test_usuario_inexistente(self):
        self.assertIsNone(db.login_usuario("nadie", "x"))


class TestMigracionEsquema(BaseTest):
    def test_base_antigua_recibe_columnas_de_seguridad(self):
        db.DB_NAME = os.path.join(self.dir, "antigua.db")
        conn = db.obtener_conexion()
        conn.execute("""CREATE TABLE Usuarios (id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, email TEXT UNIQUE,
            p_nombre TEXT, p_apellido TEXT, estado INTEGER DEFAULT 1, usuario_crea INTEGER,
            fecha_creacion TEXT, usuario_modifica INTEGER, fecha_modificacion TEXT)""")
        conn.execute("INSERT INTO Usuarios (username, password_hash, p_nombre) VALUES ('viejo', ?, 'V')",
                     (db._hash_sha256_legacy("Vieja#2020"),))
        conn.commit()
        conn.close()
        db.inicializar_db()
        self.assertEqual(db.login_usuario("viejo", "Vieja#2020"), (1, "V"))
        self.assertFalse(db.debe_cambiar_password(1))


class TestPermisos(BaseTest):
    def test_permisos_por_defecto(self):
        doc = db.obtener_permisos_usuario(self.nuevo_docente())
        self.assertEqual(doc["configuracion"]["ver"], 0)
        self.assertEqual(doc["roles"]["ver"], 0)
        self.assertEqual(doc["asistencia"]["editar"], 1)
        self.assertEqual(doc["asistencia"]["eliminar"], 0)
        creador = db.obtener_permisos_usuario(self.id_admin)
        self.assertTrue(all(v["ver"] and v["editar"] and v["eliminar"] for v in creador.values()))

    def test_rol_desactivado_no_otorga_permisos(self):
        id_rol = db.insertar_rol("Temporal", "", self.id_admin)
        db.guardar_permisos_rol(id_rol, {m: {"ver": 1, "editar": 1, "eliminar": 1}
                                         for m in db.MODULOS_SISTEMA})
        uid = db.insertar_usuario("temp", PWD, None, "T", None, id_rol, self.id_admin)
        self.assertEqual(db.obtener_permisos_usuario(uid)["usuarios"]["editar"], 1)
        db.desactivar_rol(id_rol, self.id_admin)
        permisos = db.obtener_permisos_usuario(uid)
        self.assertFalse(any(v["ver"] or v["editar"] or v["eliminar"] for v in permisos.values()))
        db.activar_rol(id_rol, self.id_admin)
        self.assertEqual(db.obtener_permisos_usuario(uid)["usuarios"]["editar"], 1)


class TestHorarios(BaseTest):
    def test_guardar_y_copia_de_seguridad(self):
        self.assertFalse(db.horario_activo())
        db.activar_horario(True)
        a = db.guardar_horario({"nombre": "I semestre", "docentes": ["Ñ"]}, self.id_admin)
        b = db.guardar_horario({"nombre": "II semestre"}, self.id_admin)
        self.assertEqual(db.guardar_horario({"nombre": "Primero", "docentes": ["Ñ"]}, self.id_admin, a), a)
        copia = os.path.join(self.dir, "copia.db")
        db.copiar_base(copia)
        db.eliminar_horario(a)
        db.activar_horario(False)
        self.assertEqual((db.obtener_horarios(), db.obtener_horario(a), db.horario_activo()), ([(b, "II semestre")], None, False))
        db.DB_NAME = copia
        self.assertEqual((db.obtener_horario(a), db.horario_activo()), ({"nombre": "Primero", "docentes": ["Ñ"]}, True))

    def test_permisos_en_una_base_anterior(self):
        self.ejecutar("DELETE FROM Permisos WHERE modulo='horario'")
        self.ejecutar("DROP TABLE Horarios")
        db.inicializar_db()
        self.assertEqual(db.obtener_permisos_usuario(self.id_admin)["horario"], {"ver": 1, "editar": 1, "eliminar": 1})
        self.assertEqual(db.obtener_permisos_usuario(self.nuevo_docente())["horario"], {"ver": 1, "editar": 0, "eliminar": 0})
        self.assertEqual(db.obtener_horarios(), [])


class TestGruposYAsistencia(BaseTest):
    def setUp(self):
        super().setUp()
        db.insertar_centro("Centro", "Univ", self.id_admin)
        db.insertar_anio("2026", self.id_admin)
        db.insertar_asignatura("Matemática", "M1", self.id_admin)
        db.insertar_turno("Mañana", "07:00", "09:00", self.id_admin)
        self.grupo = db.insertar_grupo(1, 1, 1, 1, self.id_admin)
        self.est = db.insertar_estudiante("001", "Ana", "Pérez", "", "", "", self.id_admin)

    def test_reinscribir_estudiante_dado_de_baja(self):
        self.assertTrue(db.inscribir_estudiante(self.grupo, self.est))
        self.assertFalse(db.inscribir_estudiante(self.grupo, self.est))  # ya activo
        id_ins = db.obtener_estudiantes_de_grupo(self.grupo)[0][0]
        db.desinscribir_estudiante(id_ins)
        self.assertEqual([r[0] for r in db.obtener_estudiantes_no_inscritos(self.grupo)], [self.est])
        self.assertTrue(db.inscribir_estudiante(self.grupo, self.est))
        self.assertEqual(db.obtener_estudiantes_de_grupo(self.grupo)[0][7], 1)
        self.assertEqual(db.obtener_estudiantes_no_inscritos(self.grupo), [])

    def test_mismo_curso_con_otra_temporada_u_otro_codigo(self):
        def dup(**kw):
            return db.verificar_duplicado_grupo(1, 1, 1, 1, **kw)
        self.assertTrue(dup())
        self.assertFalse(dup(temporada="XIV"))
        self.assertFalse(dup(codigo="CCA-1"))
        xiv = db.insertar_grupo(1, 1, 1, 1, self.id_admin, "", " XIV ")
        self.assertTrue(dup(temporada="xiv"))
        self.assertFalse(dup(temporada="XIV", excluir_id=xiv))
        self.assertIsNone(db.insertar_grupo(1, 1, 1, 1, self.id_admin, "", "xiv"))
        self.assertFalse(db.actualizar_grupo(self.grupo, 1, 1, 1, 1, self.id_admin, "", "XIV"))
        db.actualizar_grupo(xiv, 1, 1, 1, 1, self.id_admin, "CCA-1", "XIV")
        self.assertEqual(sorted(db.etiqueta_grupo(r) for r in db.obtener_todos_grupos()),
                         ["Matemática | Centro | 2026 | Mañana",
                          "XIV Temporada | Matemática | CCA-1 | Centro | 2026 | Mañana"])

    def test_codigo_de_grupo_no_se_repite(self):
        self.assertTrue(db.actualizar_grupo(self.grupo, 1, 1, 1, 1, self.id_admin, "CCA-1"))
        db.insertar_asignatura("Física", "F1", self.id_admin)
        self.assertIsNone(db.insertar_grupo(2, 1, 1, 1, self.id_admin, "cca-1"))  # aunque sea otro curso
        otro = db.insertar_grupo(2, 1, 1, 1, self.id_admin, "CCA-2")
        self.assertFalse(db.actualizar_grupo(otro, 2, 1, 1, 1, self.id_admin, "CCA-1"))
        self.assertIn("Matemática", db.grupo_con_codigo("CCA-1"))
        self.assertIsNone(db.grupo_con_codigo("CCA-1", self.grupo))
        self.assertIsNone(db.grupo_con_codigo(""))

    def test_inscripcion_por_error_se_elimina_solo_sin_registros(self):
        db.inscribir_estudiante(self.grupo, self.est)
        ins = db.obtener_estudiantes_de_grupo(self.grupo)[0][0]
        db.registrar_asistencia(self.grupo, "2026-10-16", "", self.id_admin, [(self.est, "A", "")])
        self.assertFalse(db.eliminar_inscripcion(ins))
        self.assertEqual(len(db.obtener_estudiantes_de_grupo(self.grupo)), 1)
        otro = db.insertar_estudiante("002", "Luis", "Gómez", "", "", "", self.id_admin)
        db.inscribir_estudiante(self.grupo, otro)
        ins = next(r[0] for r in db.obtener_estudiantes_de_grupo(self.grupo) if r[1] == otro)
        self.assertTrue(db.eliminar_inscripcion(ins))
        self.assertEqual(len(db.obtener_estudiantes_de_grupo(self.grupo)), 1)

    def retroceder_grupos(self, quitar):
        """Deja la tabla Grupos como en una versión anterior, sin las columnas indicadas."""
        conn = db.obtener_conexion()
        conn.isolation_level = None
        conn.execute("PRAGMA foreign_keys = OFF")
        sql = db._SQL_GRUPOS.format(tabla="Vieja")
        for c in quitar:
            sql = sql.replace(f", {c}", "")
        sql = "\n".join(l for l in sql.split("\n") if l.strip().split(" ")[0] not in quitar)
        cols = "id_grupo, id_asignatura, id_centro, id_anio, id_turno, estado, usuario_crea, fecha_creacion"
        cols += "" if "codigo" in quitar else ", codigo"
        conn.execute(sql)
        conn.execute(f"INSERT INTO Vieja ({cols}) SELECT {cols} FROM Grupos")
        conn.execute("DROP TABLE Grupos")
        conn.execute("ALTER TABLE Vieja RENAME TO Grupos")
        conn.close()

    def test_migracion_agrega_temporada_y_conserva_codigo(self):
        db.actualizar_grupo(self.grupo, 1, 1, 1, 1, self.id_admin, "CCA-9")
        self.retroceder_grupos(("temporada",))
        db.inicializar_db()
        self.assertEqual(db.obtener_todos_grupos()[0][18:20], ("CCA-9", ""))
        self.assertIsNotNone(db.insertar_grupo(1, 1, 1, 1, self.id_admin, "", "XIV"))

    def test_migracion_pasa_los_dias_del_cuaderno_al_grupo(self):
        for quitar in (("dias_clase",), ("dias_clase", "temporada"), ("dias_clase", "codigo", "temporada")):
            with self.subTest(quitar=quitar):
                db.guardar_cuaderno(self.grupo, {"dias_clase": "Martes,Jueves"}, self.id_admin)
                # La versión más antigua no admitía repetir el curso
                otro = None if "codigo" in quitar else db.insertar_grupo(1, 1, 1, 1, self.id_admin, f"C{len(quitar)}")
                self.retroceder_grupos(quitar)
                db.inicializar_db()
                db.inicializar_db()
                self.assertEqual(db.obtener_dias_clase(self.grupo), ["Martes", "Jueves"])
                if otro:
                    self.assertEqual(db.obtener_dias_clase(otro), [])
                    conn = db.obtener_conexion()
                    conn.execute("DELETE FROM Grupos WHERE id_grupo=?", (otro,))
                    conn.commit()
                    conn.close()

    def test_dias_de_clase_sin_cuaderno(self):
        g = db.insertar_grupo(1, 1, 1, 1, self.id_admin, "D-1", dias_clase="Lunes,Sábado")
        self.assertEqual(db.obtener_datos_cuaderno(g)["dias_clase"], ["Lunes", "Sábado"])
        self.assertIsNone(db.obtener_cuaderno(g))  # Indicar los días no crea un cuaderno
        db.actualizar_grupo(g, 1, 1, 1, 1, self.id_admin, "D-1")
        self.assertEqual(db.obtener_dias_clase(g), ["Lunes", "Sábado"])
        db.actualizar_grupo(g, 1, 1, 1, 1, self.id_admin, "D-1", dias_clase="")
        self.assertEqual(db.obtener_dias_clase(g), [])

    def test_migracion_de_base_anterior(self):
        """Una base sin Grupos.codigo se actualiza sin perder datos y deja una copia de respaldo."""
        db.inscribir_estudiante(self.grupo, self.est)
        db.registrar_asistencia(self.grupo, "2026-10-16", "", self.id_admin, [(self.est, "P", "")])
        db.guardar_cuaderno(self.grupo, {"codigo_grupo": "CCA-1"}, self.id_admin)
        self.retroceder_grupos(("codigo", "temporada"))
        db.inicializar_db()
        db.inicializar_db()  # La segunda vez no hace nada
        self.assertEqual(db.obtener_todos_grupos()[0][18], "CCA-1")
        self.assertEqual(len(db.obtener_estudiantes_de_grupo(self.grupo)), 1)
        self.assertEqual(len(db.obtener_historial_grupo(self.grupo)), 1)
        self.assertIsNotNone(db.insertar_grupo(1, 1, 1, 1, self.id_admin, "CCA-2"))
        conn = db.obtener_conexion()
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        conn.close()
        base = os.path.splitext(os.path.basename(db.DB_NAME))[0]
        copias = [f for f in os.listdir(os.path.dirname(db.DB_NAME)) if f.startswith(base + "_respaldo_")]
        self.assertEqual(len(copias), 1)

    def test_registrar_asistencia_y_corregir(self):
        id_s = db.registrar_asistencia(self.grupo, "2026-10-16", "", self.id_admin, [(self.est, "P", "")])
        self.assertIsNotNone(id_s)
        self.assertIsNone(db.registrar_asistencia(self.grupo, "2026-10-16", "", self.id_admin, []))
        db.guardar_detalle_asistencia(id_s, [(self.est, "T", "")])
        self.assertEqual(db.obtener_detalle_sesion(id_s)[0][5], "T")

    def test_fallo_al_guardar_no_deja_sesion_vacia(self):
        registros = [(self.est, "P", ""), (9999, "P", "")]  # 9999 no existe → falla la FK
        with self.assertRaises(db.sqlite3.IntegrityError):
            db.registrar_asistencia(self.grupo, "2026-10-17", "", self.id_admin, registros)
        self.assertIsNone(db.obtener_sesion(self.grupo, "2026-10-17"))

    def test_eliminar_sesion_borra_su_detalle(self):
        id_s = db.registrar_asistencia(self.grupo, "2026-10-16", "", self.id_admin, [(self.est, "P", "")])
        db.eliminar_sesion(id_s)
        self.assertIsNone(db.obtener_sesion(self.grupo, "2026-10-16"))
        self.assertEqual(db.obtener_detalle_sesion(id_s), [])


if __name__ == "__main__":
    unittest.main()
