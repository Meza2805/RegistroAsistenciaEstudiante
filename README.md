# 🏛️ SPAE - Sistema Profesional de Asistencia Estudiantil

<p align="center">
  <img src="assets/logo.png" alt="Shekinah Services Logo" width="200"/>
</p>

**SPAE** es una solución robusta desarrollada para **Shekinah Services**, diseñada específicamente para docentes que gestionan múltiples grupos en diversas instituciones educativas. El sistema centraliza el control de asistencia, horarios e identidades académicas en una interfaz moderna y eficiente.

---

## 🚀 Funcionalidades Clave

* **Gestión Multicentro:** Registra diferentes universidades o sedes (UNAN, INATEC, etc.) y asocia carnés específicos para cada estudiante en cada centro.
* **Grupos e Inscripciones:** Grupos por asignatura, sede, año lectivo y turno, con inscripción y baja de estudiantes.
* **Control de Asistencia:** Registro rápido de estados (Presente, Ausente, Tardía, Excusa, Justificada) con historial y resumen por sesión.
* **Calificaciones:** Unidades didácticas, evaluaciones con su puntaje y notas por estudiante.
* **Cuaderno Docente INATEC:** Para sedes como CI Nicaragua, la app pide los datos que exige el formulario oficial (plan calendario, informe memoria, valoración del curso), revisa qué falta y genera el Excel con el formato oficial ya lleno.
* **Seguridad:** Usuarios con roles y permisos por módulo, contraseñas con PBKDF2 y sal por usuario, bloqueo tras intentos fallidos y cambio obligatorio de contraseñas temporales.
* **Interfaz "Bootstrap-Style":** Navegación fluida y moderna basada en la paleta de colores institucional.
* **Arquitectura de Datos Normalizada:** Base de datos relacional para evitar duplicidad de información.

---

## 🛠️ Tecnologías

Este proyecto utiliza un stack tecnológico enfocado en la portabilidad y el rendimiento local:

* **Lenguaje:** [Python 3.10+](https://www.python.org/)
* **Interfaz Gráfica:** Tkinter con estilos personalizados (Custom Modern UI).
* **Base de Datos:** [SQLite 3](https://www.sqlite.org/) con soporte para integridad referencial (Foreign Keys).

---

## 🐧 Instalación en Linux Mint / Ubuntu

```bash
git clone <url-del-repositorio> && cd RegistroAsistenciaEstudiante
./instalar.sh
```

En el primer arranque el sistema pide crear la cuenta de administrador.

El instalador agrega `python3-tk` si falta (pide contraseña de `sudo`), copia la app a `~/.local/share/spae/app`, crea el comando `spae` y un acceso directo en el menú. La base de datos se guarda en `~/.local/share/spae/asistencia_escolar.db` y se conserva al reinstalar o actualizar.

Para desinstalar: `./desinstalar.sh` (añada `--purgar` para borrar también la base de datos).

---

## 📘 Cuaderno Docente (INATEC)

1. En **Configuración → Sedes / Centros**, marque **«Genera Cuaderno Docente (INATEC)»** en la sede (p. ej. CI Nicaragua).
2. Al crear un grupo de esa sede, la app ofrece completar sus datos. También están en **Grupos → 📘 Cuaderno Docente**:
   datos generales, plan calendario, informe memoria y valoración.
3. Registre notas en **Grupos → 📝 Calificaciones** y el sexo de cada estudiante (para las estadísticas).
4. En **Revisar y generar** se listan los datos faltantes; luego **Generar** crea el `.xlsx` a partir de
   `plantillas/cuaderno_docente_inatec.xlsx` (formato oficial, sin datos personales).

Equivalencias de asistencia: Presente y Tardía cuentan como ✅; Ausente, Excusa y Justificada como ❌.

---

## 📊 Diseño de la Base de Datos

El sistema se basa en un modelo relacional optimizado para la escalabilidad. A continuación, se presenta el diagrama de entidad-relación:

<p align="center">
  <img src="assets/database_schema.png" alt="Esquema de Base de Datos SPAE"/>
</p>

---

## 📁 Estructura del Proyecto

```text
RegistroAsistenciaEstudiante/
├── main.py                  # Punto de entrada de la aplicación
├── database.py              # Motor de datos, seguridad y lógica SQL
├── instalar.sh              # Instalador para Linux Mint / Ubuntu
├── desinstalar.sh
├── assets/                  # Recursos visuales (logo, ícono, diagrama)
├── cuaderno/                # Motor .xlsx y generador del Cuaderno Docente INATEC
├── plantillas/              # Plantilla oficial del Cuaderno Docente (sin datos)
├── tests/                   # Pruebas automáticas de database.py
└── views/                   # Módulos de interfaz
    ├── login_view.py        # Inicio de sesión y cambio obligatorio de contraseña
    ├── setup_view.py        # Creación del administrador en el primer arranque
    ├── permisos.py          # Verificación de permisos por rol
    ├── configuracion_view.py # Sedes, años lectivos, asignaturas, turnos, roles y usuarios
    ├── estudiantes_view.py  # Registro de estudiantes y carnets por sede
    ├── grupos_view.py       # Grupos e inscripciones
    ├── cuaderno_view.py     # Calificaciones y Cuaderno Docente
    └── asistencia_view.py   # Toma de asistencia e historial
```

## 🧪 Pruebas

```bash
python3 -m unittest discover -s tests -v   # base de datos y Cuaderno Docente
python3 tests/prueba_interfaz.py           # recorre la interfaz (abre ventanas unos segundos)
```
