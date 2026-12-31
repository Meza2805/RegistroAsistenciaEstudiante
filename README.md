# 🏛️ SPAE - Sistema Profesional de Asistencia Estudiantil

<p align="center">
  <img src="assets/logo.png" alt="Logo de SPAE" width="200"/>
</p>

**SPAE** es una solución robusta desarrollada para **Shekinah Services**, diseñada específicamente para docentes que gestionan múltiples grupos en diversas instituciones educativas. El sistema centraliza el control de asistencia, horarios e identidades académicas en una interfaz moderna y eficiente.

---

## 🚀 Funcionalidades Clave

* **Gestión Multicentro:** Registra diferentes universidades o sedes (UNAN, INATEC, etc.) y asocia carnés específicos para cada estudiante en cada centro.
* **Estudiantes:** Registro general con filtros (sin grupo, sin sexo, sin teléfono, inactivos) y la ficha de cada uno: teléfono, carnets y su asistencia en cada grupo. En **Carnets por sede** se escriben los números uno tras otro, con Enter.
* **Grupos e Inscripciones:** Grupos por asignatura, sede, año lectivo, turno, días de clase, código de grupo y temporada (esta última solo en sedes con Cuaderno Docente), con inscripción y baja de estudiantes. En **Inscripciones** puede registrar e inscribir a alguien nuevo en un solo paso y ver a quién le falta el sexo o el carnet. La lista se puede importar de Excel (**Inscripciones → Importar de Excel**), con su asistencia si el archivo la trae.
* **Control de Asistencia:** Un clic o una tecla por estudiante (Presente, Ausente, Tardía, Excusa, Justificada), total en vivo y aviso de faltas seguidas, con historial, resumen por sesión y **reporte en Excel** de cualquier grupo (porcentaje por estudiante, quién está bajo el mínimo y detalle por clase).
* **Calificaciones:** Unidades didácticas, evaluaciones con su puntaje y hoja de notas con promedios, notas pendientes, estudiantes en riesgo y pegado desde Excel.
* **Cuaderno Docente INATEC:** Para sedes como CI Nicaragua, la app pide los datos que exige el formulario oficial (plan calendario, informe memoria, valoración del curso), revisa qué falta y genera el Excel con el formato oficial ya lleno.
* **Horario de la escuela (opcional):** Arma el horario de todas las secciones sin que un docente quede en dos aulas a la vez. Se indican los grados (hasta 12.º) y las secciones, los bloques de 45 minutos de cada asignatura, los docentes y quién da cada clase (y, si la escuela los usa, el docente guía y las horas de inspectoría); después se mueven clases a mano, se crean otros turnos a partir del primero y sale en Excel por sección, por docente y general. Se activa en **Configuración → Horario de la escuela**.
* **Seguridad:** Usuarios con roles y permisos por módulo, contraseñas con PBKDF2 y sal por usuario, bloqueo tras intentos fallidos y cambio obligatorio de contraseñas temporales.
* **Uso sencillo:** Un mismo estilo en todas las pantallas, búsqueda en cada lista, el grupo elegido se conserva al cambiar de pantalla, los errores se muestran dentro del formulario y se avisa antes de perder cambios sin guardar. Si aún no hay grupos, el inicio guía los primeros pasos.
* **Arquitectura de Datos Normalizada:** Base de datos relacional para evitar duplicidad de información.

---

## 📸 Capturas

> Capturas tomadas con datos de demostración (los nombres son ficticios).

![Pantalla de Inicio de SPAE](assets/capturas/inicio.png)

<sub><b>Inicio:</b> la clase de hoy, cómo va cada grupo frente a los mínimos y a quién conviene contactar</sub>

<table>
  <tr>
    <td width="50%"><img src="assets/capturas/pasar-lista.png" alt="Pasar lista"><br><sub><b>Pasar lista:</b> un clic o una tecla por estudiante, con aviso de faltas seguidas</sub></td>
    <td width="50%"><img src="assets/capturas/historial.png" alt="Historial"><br><sub><b>Historial:</b> cada clase con su porcentaje, y el reporte en Excel</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/capturas/calificaciones.png" alt="Calificaciones"><br><sub><b>Calificaciones:</b> evaluaciones por unidad, promedios y notas pendientes</sub></td>
    <td width="50%"><img src="assets/capturas/cuaderno.png" alt="Cuaderno Docente"><br><sub><b>Cuaderno Docente:</b> mínimos de INATEC, qué falta revisar y Excel oficial</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/capturas/grupos.png" alt="Grupos"><br><sub><b>Grupos:</b> código, temporada, sede, turno y días de clase</sub></td>
    <td width="50%"><img src="assets/capturas/inscripciones.png" alt="Inscripciones"><br><sub><b>Inscripciones:</b> quién está en el grupo y qué datos le faltan</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/capturas/estudiantes.png" alt="Estudiantes"><br><sub><b>Estudiantes:</b> la ficha de cada uno, con carnets y asistencia por grupo</sub></td>
    <td width="50%"><img src="assets/capturas/configuracion.png" alt="Configuración"><br><sub><b>Configuración:</b> sedes, asignaturas, turnos, usuarios, roles y copia de seguridad</sub></td>
  </tr>
</table>

![Inicio de sesión de SPAE](assets/capturas/acceso.png)

---

## 🛠️ Tecnologías

Este proyecto utiliza un stack tecnológico enfocado en la portabilidad y el rendimiento local:

* **Lenguaje:** [Python 3.10+](https://www.python.org/)
* **Interfaz Gráfica:** Tkinter con estilos personalizados (Custom Modern UI).
* **Base de Datos:** [SQLite 3](https://www.sqlite.org/) con soporte para integridad referencial (Foreign Keys).

---

## 💾 Instalación

SPAE se instala **solo para su usuario** (no requiere permisos de administrador, salvo para instalar Tkinter en Linux). Los datos se guardan fuera de la carpeta del programa, así que **reinstalar o actualizar no borra la información**.

En el **primer arranque** el sistema pide crear la cuenta de administrador.

### Requisitos

| | Linux (Mint / Ubuntu / Debian) | Windows 10 / 11 |
|---|---|---|
| Python | 3.10 o superior (ya viene instalado) | 3.10 o superior desde [python.org](https://www.python.org/downloads/) |
| Tkinter | Paquete `python3-tk` (el instalador lo agrega) | Incluido en el instalador de Python |
| Otras dependencias | Ninguna | Ninguna |

### 🐧 Linux Mint / Ubuntu / Debian

1. Descargue el proyecto, con git:
   ```bash
   git clone https://github.com/Meza2805/RegistroAsistenciaEstudiante.git
   cd RegistroAsistenciaEstudiante
   ```
   o con **Code → Download ZIP** en GitHub, descomprima y abra una terminal dentro de la carpeta.
2. Ejecute el instalador (pedirá su contraseña si falta `python3-tk`):
   ```bash
   ./instalar.sh
   ```
3. Abra **SPAE - Asistencia Estudiantil** desde el menú de aplicaciones, o escriba `spae` en la terminal.

### 🪟 Windows 10 / 11 (64 bits)

Descargue el instalador desde [rafaelteach.com/spae](https://rafaelteach.com/spae) y ábralo. No necesita instalar Python.
Si Windows muestra «Windows protegió su PC», pulse **Más información → Ejecutar de todas formas**: el instalador
todavía no tiene firma digital. Para actualizar, abra el instalador nuevo con SPAE cerrado. Para quitarlo, búsquelo en
las aplicaciones instaladas de Windows: sus datos se conservan.

Para generarlo: `python empaquetar/construir.py` (Windows, Python 3.11 e [Inno Setup 6](https://jrsoftware.org/isinfo.php)).
Queda en `dist/SPAE-Instalador.exe`. La versión se cambia en `version.py`.

#### Desde el código, con Python

1. Instale Python desde [python.org/downloads](https://www.python.org/downloads/). En el instalador marque
   **«Add python.exe to PATH»** y deje marcada la opción **«tcl/tk and IDLE»** (viene así por defecto).
   También puede usar una terminal: `winget install Python.Python.3.12`
2. Descargue el proyecto en GitHub con **Code → Download ZIP** y descomprímalo
   (o use `git clone https://github.com/Meza2805/RegistroAsistenciaEstudiante.git`).
3. Haga **doble clic en `instalar.bat`**.
   Si Windows muestra «Windows protegió su PC», pulse **Más información → Ejecutar de todas formas**.
4. Abra **SPAE** desde el menú Inicio o el acceso directo del escritorio.

### 🔄 Actualizar a una nueva versión

Descargue la versión nueva (`git pull` o un ZIP nuevo) y vuelva a ejecutar el instalador
(`./instalar.sh` en Linux, `instalar.bat` en Windows). Sus datos se conservan.

### 🗑️ Desinstalar

| | Linux | Windows |
|---|---|---|
| Quitar el programa (conserva los datos) | `./desinstalar.sh` | doble clic en `desinstalar.bat` |
| Quitar el programa **y borrar los datos** | `./desinstalar.sh --purgar` | `desinstalar.bat -Purgar` |

### 📂 Dónde se guardan los datos

| | Programa | Base de datos |
|---|---|---|
| Linux | `~/.local/share/spae/app` | `~/.local/share/spae/asistencia_escolar.db` |
| Windows (instalador) | `%LOCALAPPDATA%\Programs\SPAE` | `%APPDATA%\spae\asistencia_escolar.db` |
| Windows (desde el código) | `%LOCALAPPDATA%\SPAE\app` | `%APPDATA%\spae\asistencia_escolar.db` |

> 💡 **Respaldo:** el Creador puede guardar una copia en una memoria USB o en la nube desde
> **Configuración → Copia de seguridad**, sin cerrar el programa. Para restaurarla, cierre SPAE y ponga la copia en
> la ruta de arriba con el nombre `asistencia_escolar.db`. Contiene datos personales: guárdela en un lugar seguro.

### ▶️ Ejecutar sin instalar (desarrollo)

Desde la carpeta del proyecto: `python3 main.py` en Linux o `py main.py` en Windows.

---

## 📘 Cuaderno Docente (INATEC)

1. En **Configuración → Sedes**, marque **«Genera Cuaderno Docente (INATEC)»** en la sede (p. ej. CI Nicaragua).
2. Al crear un grupo de esa sede, la app ofrece completar sus datos. También están en **Grupos → Cuaderno Docente**:
   datos generales, plan calendario, informe memoria y valoración.
   Para repetir un curso use **Grupos → Copiar grupo**: copia plan, evaluaciones y textos, y
   calcula las fechas según los días de clase, sin los feriados nacionales.
3. Registre notas en **Grupos → Calificaciones** y el sexo de cada estudiante (para las estadísticas).
   La pantalla de **Inicio** muestra cómo va cada grupo frente a los mínimos de INATEC (asistencia 70 %, retención 80 %,
   rendimiento 80 %, carga horaria 90 %) y a quién conviene contactar. Si el grupo tiene sus días de clase, también
   avisa si hoy hay clase y si falta alguna lista de los últimos 7 días.
4. En **Informe y valoración**, **Proponer borrador** redacta las conclusiones con las cifras del grupo; complete lo
   que queda entre corchetes.
5. En **Revisar y generar** se listan los datos faltantes; luego **Generar** crea el `.xlsx` a partir de
   `plantillas/cuaderno_docente_inatec.xlsx` (formato oficial, sin datos personales).

**Opcional en cada grupo** (al final de *Datos generales*; sin tocarlo, todo queda como siempre):

* **Hoja de asistencia:** viene incluida; se puede quitar si el centro la recibe en un documento aparte. Los promedios de
  asistencia siguen saliendo en el informe y la valoración si pasó lista en SPAE.
* **Proyecto de evaluación:** viene apagado. Agrega una hoja por unidad con las capacidades a evaluar, el instrumento, la
  fecha y los puntos de cada evaluación.

**Lista de cotejo y escala estimativa** (opcional en cada evaluación): en *Calificaciones*, toque el título de la evaluación
y elija «Usar lista de cotejo o escala…». Escriba los criterios, marque a cada estudiante y la nota se calcula sola:

* Lista de cotejo: criterios con Sí / total de criterios × puntos de la evaluación.
* Escala estimativa (E = 10, MB = 9 a 7, B = 6 a 2, D = 1): suma / máximo posible × puntos de la evaluación.

Cada una sale en su propia hoja del Cuaderno, y la hoja de calificaciones toma la nota de ahí.

**Unidades con porcentaje** (opcional en cada grupo): marque «Calificar cada unidad sobre 100, con un porcentaje» en los
datos generales del *Cuaderno Docente* y escriba los porcentajes de la guía didáctica.

* Cada unidad aporta su nota por su porcentaje, y la nota final se redondea (87.5 pasa a 88).
* Quien reprueba una unidad no aprueba el curso, aunque la nota final le alcance.

**«Competencia en desarrollo»** (opcional en cada grupo): en el registro por módulo sale ese texto, en lugar de la nota
final, a quien no aprueba.

**Reforzamiento:** en *Calificaciones*, clic derecho sobre la nota (o el título de la evaluación) y «Registrar
reforzamiento…». La nota nueva reemplaza a la anterior, que se conserva. En el Excel salen las dos.

**Ausencias:** se avisa quién llega al 30 % de ausencias, justificadas o no (desde la quinta clase). Es solo un aviso: no
cambia las notas.

El **logo y el nombre del Centro Nacional de Innovación y Tecnología** en la hoja de asistencia salen solo en las sedes donde se
activan (*Configuración → Sedes*). Las demás llevan su propio nombre.

La revisión separa lo **obligatorio** (sin eso no se genera) de lo **recomendado** (se puede generar igual).

El diseño (letra, fechas, anchos, colores de aprobado y ajuste a página legal) se aplica en `cuaderno/estilo.py`, sin
cambiar los textos ni las secciones del formato oficial.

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
├── version.py               # Número de versión
├── empaquetar/              # Genera el instalador de Windows
├── instalar.sh / .bat / .ps1   # Instaladores (Linux / Windows)
├── desinstalar.sh / .bat / .ps1
├── assets/                  # Recursos visuales (logo, ícono, diagrama)
├── cuaderno/                # Motor .xlsx y generador del Cuaderno Docente INATEC
├── horario/                 # Horario de la escuela: búsqueda, revisión de choques y Excel
├── plantillas/              # Plantilla oficial del Cuaderno Docente (sin datos)
├── tests/                   # Pruebas automáticas de database.py
└── views/                   # Módulos de interfaz
    ├── tema.py              # Colores, letra y estilo de los controles
    ├── ui.py                # Piezas comunes: botones, tablas, formularios y avisos
    ├── login_view.py        # Inicio de sesión y cambio obligatorio de contraseña
    ├── portada.py           # Ventana común al acceso y al primer arranque
    ├── setup_view.py        # Creación del administrador en el primer arranque
    ├── permisos.py          # Verificación de permisos por rol
    ├── configuracion_view.py # Menú de Configuración
    ├── catalogos_view.py    # Sedes, años lectivos, asignaturas y turnos
    ├── copia_view.py        # Copia de seguridad de la base
    ├── roles_view.py        # Roles y permisos
    ├── usuarios_view.py     # Usuarios y cuenta propia
    ├── horario_view.py      # Horario de la escuela: pasos, opciones y activarlo en Configuración
    ├── horario_pasos.py     # Escuela, asignaturas, docentes y quién da cada clase
    ├── horario_generar.py   # Generar, mover y exportar el horario
    ├── home_view.py         # Inicio: qué toca hoy y cómo va cada grupo, o primeros pasos
    ├── estudiantes_view.py  # Registro de estudiantes y carnets por sede
    ├── grupos_view.py       # Grupos e inscripciones
    ├── calificaciones.py    # Hoja de notas
    ├── cuaderno_view.py     # Cuaderno Docente
    ├── carnets_view.py      # Carnets de los estudiantes de una sede
    ├── inscripciones.py     # Estudiantes de un grupo
    ├── ficha_estudiante.py  # Formulario del estudiante
    ├── indicadores.py       # Barras de los mínimos de INATEC
    ├── copiar_grupo.py      # Grupo nuevo a partir de otro, con fechas recalculadas
    ├── importar_estudiantes.py # Inscribir la lista de un Excel, con vista previa
    ├── pasar_lista.py       # Toma de asistencia
    └── asistencia_view.py   # Asistencia: pestañas e historial
```

## 🧪 Pruebas

```bash
python3 -m unittest discover -s tests -v   # base de datos y Cuaderno Docente
python3 tests/prueba_interfaz.py           # recorre la interfaz (abre ventanas unos segundos)
python3 tests/prueba_horario.py            # recorre el horario de la escuela
```
