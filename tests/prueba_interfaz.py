"""
Prueba automática de la interfaz de SPAE (abre ventanas unos segundos; no la toque).
Usa una base de datos temporal: no modifica sus datos reales.

    python3 tests/prueba_interfaz.py

Requiere python3-tk y un escritorio (DISPLAY). `unittest discover` no la ejecuta.
"""
import os
import sys
import tempfile
import traceback
from datetime import date, timedelta

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["XDG_DATA_HOME"] = os.environ["APPDATA"] = tempfile.mkdtemp(prefix="spae_ui_")  # Linux y Windows
sys.path.insert(0, REPO)
os.chdir(REPO)

import tkinter as tk  # noqa: E402
from tkinter import filedialog, messagebox  # noqa: E402

# --- Los diálogos se registran en vez de bloquear ---
LOG = []


def _falso(tipo, resp):
    def f(title=None, message=None, **kw):
        LOG.append((tipo, title, message))
        return resp
    return f


messagebox.showinfo = _falso("info", "ok")
messagebox.showwarning = _falso("warning", "ok")
messagebox.showerror = _falso("error", "ok")
messagebox.askyesno = _falso("askyesno", True)
messagebox.askquestion = _falso("askquestion", "yes")
messagebox.askyesnocancel = _falso("askyesnocancel", True)

ERRORES = []


def check(nombre, cond, extra=""):
    print(("  OK    " if cond else "  FALLA ") + nombre + (f"  [{extra}]" if extra and not cond else ""))
    if not cond:
        ERRORES.append(nombre)


def ultimo(tipo=None):
    return next((m for m in reversed(LOG) if tipo is None or m[0] == tipo), ("", "", ""))


import database as db  # noqa: E402
from cuaderno import fechas  # noqa: E402
import main  # noqa: E402
import views.cuaderno_view as cv  # noqa: E402
from views.grupos_view import FormGrupo  # noqa: E402
from views.importar_estudiantes import ImportarEstudiantes  # noqa: E402
from views.copiar_grupo import CopiarGrupo, siguiente_temporada  # noqa: E402
from views import ficha_estudiante as ficha  # noqa: E402
from views import tema, ui  # noqa: E402
from views.login_view import LoginView, CambioPasswordObligatorio  # noqa: E402
from views.setup_view import SetupView  # noqa: E402

root = tk.Tk()
root.report_callback_exception = lambda *a: ERRORES.append("callback: " + "".join(traceback.format_exception(*a)))


def toplevels(cls):
    return [w for w in root.winfo_children() if isinstance(w, cls)]


def pump():
    for _ in range(5):
        root.update()


print("1. Arranque")
app = main.AppAsistencia(root)
pump()
check("arranca sin error (ventana maximizada en Linux)", True)
check(f"fuente elegida: {tema.FUENTE} / {tema.FUENTE_MONO}", tema.FUENTE != "Segoe UI" or os.name == "nt")
setup = toplevels(SetupView)
check("primer arranque muestra Configuración Inicial", len(setup) == 1)

print("2. Crear administrador")
s = setup[0]
for k, v in {"nombre": "Rafael", "apellido": "Meza", "email": "", "username": "profe",
             "password": "débil", "confirma": "débil"}.items():
    s.entradas[k].insert(0, v)
s.crear_admin()
pump()
check("rechaza contraseña débil", s.lbl_error["text"] and toplevels(SetupView))
for k in ("password", "confirma"):
    s.entradas[k].delete(0, tk.END)
    s.entradas[k].insert(0, "Profe#2026x")
s.crear_admin()
pump()
check("crea admin y pasa al login", not toplevels(SetupView) and len(toplevels(LoginView)) == 1)

print("3. Login")
lg = toplevels(LoginView)[0]
lg.ent_pass.focus_force()
pump()
lg.ent_pass.event_generate("<KeyRelease>", keysym="A", state=2)
check("avisa si Bloq Mayús está activado", "Bloq Mayús" in lg.lbl_error["text"], lg.lbl_error["text"])
lg.ent_pass.event_generate("<KeyRelease>", keysym="a", state=0)
check("y quita el aviso al apagarlo", lg.lbl_error["text"] == "")
check("tras crear la cuenta propone ese usuario", lg.ent_user.get() == "profe")
for _ in range(db.MAX_INTENTOS_LOGIN):
    lg.ent_pass.delete(0, tk.END)
    lg.ent_pass.insert(0, "mala")
    lg.intentar_login()
    pump()
check("bloqueo tras 5 intentos", "Demasiados intentos" in lg.lbl_error["text"], lg.lbl_error["text"])
lg._mensaje()
check("el error no se borra al salir del campo", "Demasiados intentos" in lg.lbl_error["text"])
conn = db.obtener_conexion()
conn.execute("UPDATE Usuarios SET intentos_fallidos=0, bloqueado_hasta=NULL")
conn.commit()
conn.close()
lg.ent_pass.delete(0, tk.END)
lg.ent_pass.insert(0, "Profe#2026x")
lg.intentar_login()
pump()
check("login correcto abre la ventana principal", root.state() != "withdrawn" and not toplevels(LoginView))
check("menú del Creador completo", set(app.buttons) == {"home", "config", "estudiantes", "groups", "asistencia", "horario"},
      app.buttons.keys())

print("4. Recorrer todas las vistas (Creador)")
for key in ["config", "estudiantes", "groups", "asistencia", "home"]:
    try:
        app.switch_tab(key)
        pump()
        if key == "config":
            cfg = app.content_area.winfo_children()[0]
            for _, sub, _, _ in cfg.menu_options:
                cfg.mostrar(sub)
                pump()
            check("Configuración: 9 secciones", len(cfg.menu_options) == 9)
        if key == "estudiantes":
            ev = app.content_area.winfo_children()[0]
            ev.mostrar("carnets")
            pump()
            ev.mostrar("registro")
            pump()
        if key == "groups":
            gv = app.content_area.winfo_children()[0]
            for i in range(4):
                gv.notebook.select(i)
                pump()
        check(f"vista {key}", True)
    except Exception:
        check(f"vista {key}", False, traceback.format_exc())

print("5. Datos de prueba y asistencia por la interfaz")
uid = app.usuario_id
db.insertar_centro("Sede Central", "UNAN", uid)
db.insertar_anio("2026", uid)
db.insertar_asignatura("Matemática", "MAT1", uid)
db.insertar_turno("Mañana", "07:00", "09:00", uid)
g = db.insertar_grupo(1, 1, 1, 1, uid)
e1 = db.insertar_estudiante("0010101900001A", "ANA", "PÉREZ", "", "", "", uid, sexo="F")
e2 = db.insertar_estudiante("0010101900002B", "LUIS", "GÓMEZ", "", "", "", uid, sexo="M")


def vista_grupos(tab):
    app.switch_tab("groups")
    pump()
    vista = app.content_area.winfo_children()[0]
    vista.notebook.select(tab)
    pump()
    return vista


gv = vista_grupos(1)
gv.tab_inscripciones.disponibles.tree.selection_set(str(e1), str(e2))
gv.tab_inscripciones.inscribir()
pump()
check("inscribe 2 estudiantes", len([r for r in db.obtener_estudiantes_de_grupo(g) if r[7]]) == 2)


def vista_asistencia(fecha):
    app.switch_tab("asistencia")
    pump()
    vista = app.content_area.winfo_children()[0]
    vista.tab_lista.var_fecha.set(fecha)
    vista.tab_lista._cambio()
    pump()
    return vista.tab_lista


def tecla(widget, letra):
    widget.canvas.focus_force()
    widget.canvas.event_generate(f"<Key-{letra}>")
    pump()


g2 = db.insertar_grupo(1, 1, 1, 1, uid, "TEMP-2")
gv = vista_grupos(1)
check("dos temporadas del mismo curso se distinguen", set(gv.tab_inscripciones.grupo.mapa.values()) == {g, g2}, gv.tab_inscripciones.grupo.mapa)
db.desactivar_grupo(g2, uid)
gv = vista_grupos(1)
gv.tab_inscripciones.grupo.poner(g)
gv.tab_inscripciones._grupo_elegido()

av = vista_asistencia("2026-10-01")
check("carga lista de 2 estudiantes", len(av.estudiantes) == 2)
check("la clase nueva empieza sin marcas y no deja guardar", set(av.estados.values()) == {None} and
      str(av.btn_guardar["state"]) == "disabled")
tecla(av, "a")
check("una tecla marca y pasa al siguiente", list(av.estados.values())[0] == "A" or av._foco == 1)
av._clic(0, "A")
check("otro clic quita la marca", av.estados[av.estudiantes[0][0]] is None)
responder = messagebox.askyesnocancel
messagebox.askyesnocancel = lambda *a, **k: None
app.switch_tab("home")
pump()
av.var_fecha.set("2026-10-09")
av._pedir_guardar()
check("no guarda la lista en una fecha escrita sin abrir", av.var_fecha.get() == "2026-10-01" and
      db.obtener_sesion(g, "2026-10-01") is None and db.obtener_sesion(g, "2026-10-09") is None)
messagebox.askyesnocancel = responder
check("no se sale con cambios si el docente cancela", app.current_tab == "asistencia" and av.winfo_exists())
av.marcar_resto()
check("los demás quedan presentes", set(av.estados.values()) == {"P"} and av.lbl_total["text"] == "2 de 2")
av.guardar()
pump()
check("al guardar no quedan cambios pendientes", not av.pendiente and "Guardado" in av.lbl_aviso["text"])
ses = db.obtener_sesion(g, "2026-10-01")
check("guarda sesión con 2 presentes", ses and [d[5] for d in db.obtener_detalle_sesion(ses[0])] == ["P", "P"])

gv = vista_grupos(1)
ins_luis = next(r[0] for r in db.obtener_estudiantes_de_grupo(g) if r[1] == e2)
gv.tab_inscripciones.inscritos.elegir(ins_luis)
gv.tab_inscripciones.quitar()
pump()
av = vista_asistencia("2026-10-01")
check("sesión antigua sigue mostrando al estudiante dado de baja", len(av.estudiantes) == 2)
av = vista_asistencia("2026-10-02")
check("sesión nueva muestra solo inscritos activos", len(av.estudiantes) == 1)
for dia in ("2026-10-05", "2026-10-06"):
    db.registrar_asistencia(g, dia, "", uid, [(e1, "A", "Enfermedad")])
av = vista_asistencia("2026-10-07")
check("avisa de las faltas seguidas", av._filas[e1][3] == 2, av._filas[e1][3])
av = vista_asistencia("2026-10-06")
av.marcar(e1, "J")
av.guardar()
d6 = db.obtener_detalle_sesion(av.id_sesion)
check("corregir conserva la observación", [(d[5], d[6]) for d in d6 if d[1] == e1] == [("J", "Enfermedad")], d6)
av.marcar(e1, "A")
db.eliminar_sesion(av.id_sesion)
check("si la clase se eliminó, se guarda como nueva", av.guardar() and db.obtener_sesion(g, "2026-10-06"))
av = vista_asistencia("2026-10-7")
check("normaliza la fecha", av.var_fecha.get() == "2026-10-07" and av._cargado[1] == "2026-10-07")
for dia in ("2026-10-05", "2026-10-06"):
    db.eliminar_sesion(db.obtener_sesion(g, dia)[0])
gv = vista_grupos(1)
gv.tab_inscripciones.disponibles.elegir(e2)
gv.tab_inscripciones.inscribir()
pump()
check("reinscribe al estudiante dado de baja", ultimo()[0] != "error" and
      len([r for r in db.obtener_estudiantes_de_grupo(g) if r[7]]) == 2, ultimo())

print("6. Calificaciones y Cuaderno Docente")
salida_xlsx = os.path.join(os.environ["XDG_DATA_HOME"], "cuaderno_prueba.xlsx")
filedialog.asksaveasfilename = lambda **kw: salida_xlsx
ui.abrir_archivo = lambda ruta: LOG.append(("abrir", ruta, None))
db.actualizar_centro(1, "Sede Central", "UNAN", uid, genera_cuaderno=1)
db.guardar_unidad(g, 1, "Fundamentos")
id_u = db.obtener_unidades(g)[0][0]
ev = db.guardar_evaluacion(id_u, "Reto 1", 100)
db.guardar_actividad(id_u, "A1. Entorno", 30, "2026-10-01", 1, None, None)
gv = vista_grupos(2)
ct = gv.tab_calificaciones
check("Calificaciones muestra la evaluación", [c[1] for c in ct._x] == [ev], ct._x)
check("Calificaciones lista los estudiantes del grupo", len(ct.estudiantes) == 2)
db.guardar_calificacion(ev, e1, 90)
ct.cargar()
pump()
check("la nota aparece en la grilla", any(ct.c["cue", "ev"].itemcget(x, "text") == "90" for x in ct.c["cue", "ev"].find_all()
                                       if ct.c["cue", "ev"].type(x) == "text"))
gv.notebook.select(3)
pump()
cu = gv.tab_cuaderno
check("Cuaderno lista el grupo de la sede marcada", cu.id_grupo() == g)
check("Cuaderno sugiere datos del grupo", cu._vars_datos["carrera_curso"][0].get() == "Matemática")
for clave, valor in {"codigo_grupo": "CCA-PRUEBA", "nivel_formacion": "Especialización", "carga_horaria": "30",
                     "fecha_inicio": "2026-09-01", "fecha_fin": "2026-10-31"}.items():
    cu._vars_datos[clave][0].set(valor)
cu._vars_dias["Martes"].set(True)
cu._guardar_datos()
pump()
check("guarda los datos generales", (db.obtener_cuaderno(g) or {}).get("codigo_grupo") == "CCA-PRUEBA")
cu._txt_concl["concl_programacion"].insert("1.0", "Se cumplió.")
cu._vars_val["val_material"].set("1")
cu.var_puntaje.set("9")
cu._guardar_informe()
pump()
check("guarda informe y valoración", db.obtener_cuaderno(g)["val_puntaje"] == 9)
cu.ir("revisar")
check("se puede generar sin obligatorios pendientes", str(cu.btn_generar["state"]) == "normal", cu._pendientes)
cu._generar()
pump()
check("genera el Excel del cuaderno", os.path.exists(salida_xlsx), ultimo())

gv = vista_grupos(0)
gv.tab_grupos.tabla.elegir(g)
gv.tab_grupos.copiar()
pump()
nt = next(w for w in gv.tab_grupos.winfo_children() if isinstance(w, CopiarGrupo))
nt.var_inicio.set("2026-11-03")
nt.var_clases.set("4")
nt.var_codigo.set("cca-prueba")
nt._crear()
check("Copiar grupo rechaza un código en uso", "ya lo usa otro grupo" in nt.lbl_error["text"])
nt.var_codigo.set("TEMP-3")
nt.var_temporada.set("XV")
check("sugiere la temporada siguiente", [siguiente_temporada(t) for t in ("XIII", "XIV", "XIX", "14", "")]
      == ["XIV", "XV", "XX", "15", ""])
pump()
check("Copiar grupo calcula la fecha final", str(nt._fin) == "2026-11-24", nt._fin)
nt._crear()
pump()
g3 = next((r[0] for r in db.obtener_todos_grupos() if r[18] == "TEMP-3"), None)
check("crea la temporada con su plan", g3 and [p[5] for p in db.obtener_plan(g3)] == ["2026-11-03"], ultimo())
fg = FormGrupo(gv, uid, g3)
pump()
check("la sede con cuaderno muestra la temporada", fg.marco_temporada.winfo_ismapped() and
      fg.var_temporada.get() == "XV")
db.actualizar_centro(1, "Sede Central", "UNAN", uid, genera_cuaderno=0)
fg2 = FormGrupo(gv, uid, g3)
pump()
check("otras sedes no muestran la temporada", not fg2.marco_temporada.winfo_ismapped())
db.actualizar_centro(1, "Sede Central", "UNAN", uid, genera_cuaderno=1)
fg.destroy()
fg2.destroy()
pump()
check("queda en Inscripciones con el grupo nuevo", gv.notebook.index("current") == 1 and gv.tab_inscripciones.grupo.id() == g3)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_lista import REPORTE, crear_xlsx  # noqa: E402
ruta_lista = crear_xlsx(os.path.join(os.path.dirname(db.DB_NAME), "lista.xlsx"), REPORTE)
filedialog.askopenfilename = lambda **kw: ruta_lista
gv.tab_inscripciones.importar_excel()
pump()
im = next(w for w in gv.tab_inscripciones.winfo_children() if isinstance(w, ImportarEstudiantes))
check("la vista previa marca la cédula inválida", len(im.validos) == 2 and im.nuevos == 2, im.nuevos)
im.var_asistencia.set(True)
im._importar()
pump()
check("importa 2 estudiantes y 2 clases", len(db.obtener_estudiantes_de_grupo(g3)) == 2 and
      len(db.obtener_historial_grupo(g3)) == 2 and ultimo()[1] == "Importación terminada", ultimo())
check("la lista de inscritos se actualiza", len(gv.tab_inscripciones.inscritos.tree.get_children()) == 2)

cu = vista_grupos(3).tab_cuaderno
cu.refrescar(seleccionar=g)
cu._txt_concl["concl_asistencia"].delete("1.0", tk.END)
cu._proponer_borrador()
pump()
check("propone el borrador del informe", "matriculados" in cu._txt_concl["concl_asistencia"].get("1.0", tk.END),
      ultimo())
cu.guardar()
check("guardar guarda también el informe", "matriculados" in db.obtener_cuaderno(g)["concl_asistencia"])


def textos(w):
    return ([w["text"]] if isinstance(w, (tk.Label, tk.Button)) else []) + [t for h in w.winfo_children() for t in textos(h)]


cu.ir("revisar")
check("la revisión muestra los mínimos y lo que falta", {"Mínimos de INATEC", "Asistencia"} <= set(textos(cu.revision)) and
      any("Corregir" in t for t in textos(cu.revision)), textos(cu.revision))
for p in cu._pendientes:
    check(f"se puede ir a corregir: {p['paso']}", cu._destino(p["paso"]) is not None)
cu._vars_datos["fecha_fin"][0].set("31/10/2026")
check("una fecha mal escrita no se guarda y se señala", not cu.guardar() and cu.paso == "datos" and
      "31/10/2026" in cu.lbl_pie["text"], cu.lbl_pie["text"])
cu.cargar()
act = db.guardar_actividad(id_u, "A2. Con lista", 2, db.obtener_historial_grupo(g)[0][1], None, None, None)
cu.cargar_unidades()
check("reconoce las clases dadas por su lista", cu._con_asistencia() == [act], cu._con_asistencia())
cu.marcar_con_asistencia()
check("marca las clases dadas", next(p[6] for p in db.obtener_plan(g) if p[0] == act) == 1)
db.eliminar_actividad(act)
cu.cargar_unidades()
print("6b. Lista de cotejo y escala estimativa")
from views import instrumento_view as iv  # noqa: E402
from types import SimpleNamespace as NS  # noqa: E402
check("empareja los criterios corregidos, nuevos y quitados",
      iv.emparejar([(1, "A"), (2, "B")], ["A", "B mejor"]) == [(1, "A"), (2, "B mejor")] and
      iv.emparejar([(1, "A"), (2, "B")], ["B", "A"]) == [(2, "B"), (1, "A")] and
      iv.emparejar([(1, "A"), (2, "B")], ["B"]) == [(2, "B")] and
      iv.emparejar([(1, "A")], ["A", "C"]) == [(1, "A"), (None, "C")])
gv = vista_grupos(2)
ct = gv.tab_calificaciones
ct.refrescar(seleccionar=g)
_pedir, _calificar = ui.pedir, ct.calificar_por_criterios
ui.pedir = lambda *a, **k: {"tipo": "Lista de cotejo", "fecha": None, "saberes": "", "criterios": "Uno\n\n  Dos  \nTres\nCuatro"}
ct.calificar_por_criterios = lambda *a: LOG.append(("calificar", a, None))
ct.editar_criterios(ev)
check("guarda los criterios y abre la hoja para marcar", [t for _, t in db.obtener_instrumentos(g)[ev]["criterios"]] ==
      ["Uno", "Dos", "Tres", "Cuatro"] and ultimo() == ("calificar", (ev,), None), ultimo())
ct.editar(e1, ev)
check("la celda abre los criterios en vez de escribir la nota", ct._editor is None and ultimo()[1] == (ev, e1), ultimo())
ui.pedir, ct.calificar_por_criterios = _pedir, _calificar
v = iv.Calificar(ct, ct._evaluacion(ev), ct.instrumentos[ev], ct.estudiantes, ct.notas)
pump()
_i = v.celda[0]
_quien = v.estudiantes[_i][0]
for tecla in "ssns":
    v._tecla(NS(keysym=tecla, char=tecla))
check("el teclado marca y la nota se calcula al momento", v.nota(_quien)[0] == "75" and v.celda == (_i + 1, 0), v.nota(_quien))
v._tecla(NS(keysym="Up", char=""))
v._tecla(NS(keysym="Delete", char=""))
check("borrar una marca deja la nota pendiente", v.nota(_quien)[0] == "Falta 1", v.nota(_quien))
v._tecla(NS(keysym="n", char="n"))
v.llenar_si()
v.guardar()
pump()
check("guarda las notas calculadas", v.guardado and db.obtener_calificaciones(g)[ev, _quien] == 50 and
      not v.winfo_exists(), db.obtener_calificaciones(g))
db.guardar_criterios(ev, "Escala estimativa", None, None, [(None, "Uno"), (None, "Dos")])
ct.cargar()
v = iv.Calificar(ct, ct._evaluacion(ev), ct.instrumentos[ev], ct.estudiantes, ct.notas, id_estudiante=_quien)
for tecla in "07":
    v._tecla(NS(keysym=tecla, char=tecla))
check("en la escala, 0 vale 10", v.nota(_quien)[0] == "85", v.nota(_quien))
v.destroy()
v = iv.Calificar(ct, ct._evaluacion(ev), ct.instrumentos[ev], ct.estudiantes, ct.notas, edita=False)
v._tecla(NS(keysym="5", char="5"))
check("quien solo consulta no puede marcar", not v.marcas)
v.cerrar()
ct.quitar_criterios(ev)
check("vuelve a la nota a mano", not ct.instrumentos)
db.guardar_calificacion(ev, e1, 90)

print("6b2. Reforzamiento y ausencias")
import views.calificaciones as vc  # noqa: E402
ct.cargar()
_pedir2 = vc.pedir
_v2 = {}


def _pedir_ref(parent, titulo, campos, validar=None, **k):
    _v2.update(campos=campos, mal=validar({"est": campos[0][3], "nota": 999}))
    return {"est": campos[0][3], "nota": 95}


vc.pedir = _pedir_ref
ct.reforzar(ev, e1)
vc.pedir = _pedir2
check("el reforzamiento reemplaza la nota y guarda la anterior", ct.notas[ev, e1] == 95 and
      ct.reforzamientos[ev, e1] == [90] and _v2["mal"], (ct.notas, ct.reforzamientos))
_m = ct._menu()
ct._opciones_reforzamiento(_m, ev, e1)
check("el menú ofrece registrar y quitar", _m.index("end") == 1)
_ask, vc.messagebox.askyesno = vc.messagebox.askyesno, lambda *a, **k: True
ct.quitar_reforzamiento(ev, e1)
vc.messagebox.askyesno = _ask
check("al quitarlo vuelve la nota anterior", ct.notas[ev, e1] == 90 and not ct.reforzamientos)
_aus, db.obtener_ausencias = db.obtener_ausencias, lambda g: {e1: (3, 10)}
ct.cargar()
check("avisa por ausencias en la hoja", "ausencias" in ct.lbl_rojo["text"] and
      any("30 % aus." in ct.c["cue", "nom"].itemcget(i, "text") for i in ct.c["cue", "nom"].find_all()
          if ct.c["cue", "nom"].type(i) == "text"))
db.obtener_ausencias = _aus

_tipo = ct.calificar_por_criterios.__func__.__globals__
_cal, _tipo["Calificar"] = _tipo["Calificar"], lambda *a, **k: NS(guardado=True)
_ins, _esp = db.obtener_instrumentos, ct.wait_window
db.obtener_instrumentos = lambda g: {ev: {}}
ct.wait_window = lambda v: db.guardar_calificacion(ev, e1, 70)  # Como si se volvieran a marcar los criterios
ct.cargar()
ct.reforzar(ev, e1)
check("con criterios también guarda la nota anterior", ct.notas[ev, e1] == 70 and ct.reforzamientos[ev, e1] == [90],
      ct.reforzamientos)
_tipo["Calificar"], db.obtener_instrumentos, ct.wait_window = _cal, _ins, _esp
db.quitar_reforzamiento(ev, e1)
db.guardar_calificacion(ev, e1, 90)
ct.cargar()

print("6c. Unidades con porcentaje")
_ids = [u[0] for u in db.obtener_unidades(g)]
check("sin activarlo no hay porcentajes", ct.pesos is None)
db.guardar_cuaderno(g, {"con_ponderacion": 1}, uid)
ct.cargar()
check("al activarlo avisa que faltan", ct.pesos is not None and not any(ct.pesos.values()))
_visto = {}


def _pedir_pesos(parent, titulo, campos, validar=None, texto=""):
    _visto.update(campos=campos, mal=validar({str(i): 10 for i in _ids}), vacio=validar({str(i): None for i in _ids}))
    d = {str(i): 0 for i in _ids}
    d = {k: 100 / len(d) for k in d}
    _visto["bien"] = validar(d)
    return d


_pedir, cv.pedir = cv.pedir, _pedir_pesos
ct.cambiar_pesos()
cv.pedir = _pedir
check("pide un porcentaje por unidad y que sumen 100", len(_visto["campos"]) == len(_ids) and _visto["mal"] and
      _visto["vacio"] and _visto["bien"] is None, _visto)
check("guarda los porcentajes", abs(sum(db.obtener_pesos(g).values()) - 100) < .01 and "bajas" in ct.r["filas"][e1])
db.guardar_cuaderno(g, {"con_ponderacion": 0}, uid)
db.guardar_pesos({i: None for i in _ids})
ct.cargar()
cu = vista_grupos(3).tab_cuaderno
cu.refrescar(seleccionar=g)
check("sin activarlo no aparece el proyecto de evaluación", "proyecto" not in cu.pasos() and
      not cu._menu["proyecto"][0].winfo_manager(), cu.pasos())
cu._vars_datos["carga_horaria"][0].set("120")
pump()
check("en un curso largo lo sugiere sin activarlo", "más de 50 horas" in cu._notas_opciones["con_proyecto"]["text"] and
      not cu._vars_opciones["con_proyecto"].get())
cu._vars_datos["carga_horaria"][0].set("30")
cu._vars_opciones["con_proyecto"].set(True)
cu._vars_opciones["con_asistencia"].set(False)
check("guarda las opciones del grupo", cu.guardar() and [db.obtener_cuaderno(g)[k] for k in ("con_asistencia", "con_proyecto")]
      == [0, 1])
pump()
check("al activarlo aparece su paso", cu.pasos()[2] == "proyecto" and cu._menu["proyecto"][0].winfo_manager() == "pack")
cu.ir("proyecto")
_pedir, cv.pedir = cv.pedir, lambda *a, **k: {"capacidad": "Programa en Java", "instrumento": "Rúbrica", "fecha": "2026-10-15"}
for _fila in (f"u{id_u}", f"e{ev}"):
    cu.tree_proyecto.selection_set(_fila)
    cu._editar_proyecto()
cv.pedir = _pedir
pump()
check("completa el proyecto de evaluación", db.obtener_proyecto(g) == ({id_u: "Programa en Java"}, {ev: ("Rúbrica", "2026-10-15")})
      and cu._menu["proyecto"][4]["text"] == "Completo", cu._menu["proyecto"][4]["text"])
os.remove(salida_xlsx)
cu.ir("revisar")
cu._generar()
check("genera el Excel con las opciones", os.path.exists(salida_xlsx), ultimo())
cu._vars_opciones["con_proyecto"].set(False)
cu._vars_opciones["con_asistencia"].set(True)
cu.guardar()
check("al desactivarlo desaparece y conserva lo escrito", "proyecto" not in cu.pasos() and
      db.obtener_proyecto(g)[0][id_u] == "Programa en Java")
cu.corregir("carnet")
check("Corregir lleva a la sección de carnets", app.current_tab == "estudiantes", app.current_tab)
app.switch_tab("home")
pump()
hv = app.content_area.winfo_children()[0]
check("Inicio muestra los grupos con cuaderno", {g, g3} <= set(hv.tarjetas) and g2 not in hv.tarjetas, hv.tarjetas)
hoy = date.today()
_curso = {"dias_clase": ",".join(fechas.DIAS), "fecha_inicio": (hoy - timedelta(days=3)).isoformat(),
          "fecha_fin": (hoy + timedelta(days=30)).isoformat()}
_antes = {k: db.obtener_cuaderno(g)[k] for k in _curso}
db.guardar_cuaderno(g, _curso, app.usuario_id)
app.switch_tab("home")
pump()
hv = app.content_area.winfo_children()[0]
toca = [p for p in hv.pendientes_hoy if p[0] == g]
check("Inicio avisa de las listas que faltan", toca and all(f is None or hoy - timedelta(days=7) <= f < hoy for _, f in toca)
      or hoy in fechas.feriados(hoy.year), toca)
faltante = next((f for _, f in toca if f), None)
if faltante:
    hv.pasar_lista(g, faltante)
    pump()
    check("Inicio abre la lista olvidada en su fecha", app.content_area.winfo_children()[0].tab_lista._cargado ==
          (g, faltante.isoformat()), app.content_area.winfo_children()[0].tab_lista._cargado)
db.guardar_cuaderno(g, _antes, app.usuario_id)
app.switch_tab("groups")
pump()
fg = FormGrupo(app.content_area.winfo_children()[0], app.usuario_id, g2)
for v in fg.vars_dias.values():
    v.set(True)
fg._guardar()
check("el formulario del grupo guarda los días de clase", db.obtener_dias_clase(g2) == fechas.DIAS, db.obtener_dias_clase(g2))
db.activar_grupo(g2, app.usuario_id)
app.switch_tab("home")
pump()
check("Inicio avisa la clase de hoy aunque el grupo no tenga cuaderno guardado",
      any(p[0] == g2 for p in app.content_area.winfo_children()[0].pendientes_hoy) or hoy in fechas.feriados(hoy.year))
db.desactivar_grupo(g2, app.usuario_id)
app.switch_tab("home")
pump()
hv = app.content_area.winfo_children()[0]
hv.abrir_cuaderno(g3)
pump()
check("Inicio abre el cuaderno del grupo",
      app.content_area.winfo_children()[0].tab_cuaderno.id_grupo() == g3)

print("7. Formularios y mejoras de uso")


def escribir(formulario, valores):
    """Llena el próximo formulario que se abra y pulsa Guardar; si hay error, lo guarda y cancela."""
    def llenar():
        dlg = next(w for w in descendientes(formulario) if isinstance(w, ui.FormDialogo))
        for k, v in valores.items():
            dlg._vars[k][0].set(v)
        dlg._aceptar()
        if dlg.winfo_exists():
            LOG.append(("formulario", "error", dlg.lbl_error["text"]))
            dlg.destroy()
    formulario.after(50, llenar)


def descendientes(w):
    for h in w.winfo_children():
        yield h
        yield from descendientes(h)


app.switch_tab("config")
cfg = app.content_area.winfo_children()[0]
sec = cfg.mostrar("turnos")
escribir(sec, {"nombre": "noche", "inicio": "6 pm", "fin": "20:30"})
sec.crear()
check("Turnos entiende las horas escritas de varias formas",
      [t[1:4] for t in db.obtener_todos_turnos()][-1] == ("NOCHE", "06:00 PM", "08:30 PM"), db.obtener_todos_turnos())
escribir(sec, {"nombre": "x", "inicio": "8 pm", "fin": "6 pm"})
sec.crear()
check("Turnos rechaza terminar antes de empezar", "posterior" in ultimo()[2], ultimo())
turno = db.obtener_todos_turnos()[-1][0]
for esperado in (0, 1):
    sec.tabla.elegir(turno)
    pump()
    sec.cambiar_estado()
    check(f"Turnos {'activa' if esperado else 'desactiva'}", db.obtener_todos_turnos()[-1][4] == esperado)
sec = cfg.mostrar("materias")
materia = db.obtener_todas_asignaturas()[0][0]
for nombre in ("Física", "Matemática"):
    sec.tabla.elegir(materia)
    escribir(sec, {"nombre": nombre})
    sec.editar()
check("editar dos veces una asignatura no mezcla los datos", db.obtener_todas_asignaturas()[0][1] == "MATEMÁTICA",
      db.obtener_todas_asignaturas())
app.switch_tab("estudiantes")
est = app.content_area.winfo_children()[0]
sec = est.mostrar("registro")
escribir(sec, {"doc": "001-010190-0001", "nombres": "Eva", "apellidos": "Ríos"})
sec.crear()
check("Estudiantes rechaza una cédula incompleta", "13 números" in ultimo()[2], ultimo())
escribir(sec, {"doc": "001-010190-0009z", "nombres": "Eva", "apellidos": "Ríos", "tel": "8888-1234"})
sec.crear()
eva = next((r for r in db.obtener_todos_estudiantes() if r[1] == "0010101900009Z"), None)
check("Estudiantes registra y limpia los guiones", eva and eva[2:5] == ("EVA", "RÍOS", "88881234"), eva)
sec = est.mostrar("carnets")
escribir(sec, {"est": f"RÍOS, EVA  ({ui.cedula(eva[1])})", "carnet": "c-01"})
sec.crear()
check("Carnets asigna", [r[5] for r in db.obtener_todos_carnets()] == ["C-01"], ultimo())
tabla = est.mostrar("registro").tabla
tabla.filtrar("rios eva")
check("la búsqueda no exige tildes ni orden", len(tabla.tree.get_children()) == 1)


def textos(w):
    return [h["text"] for h in descendientes(w) if isinstance(h, (tk.Label, tk.Button))]


reg = est.mostrar("registro")
reg.tabla.elegir(e1)
pump()
check("la ficha muestra los grupos con su asistencia", any(t.startswith("Asistió a ") for t in textos(reg.panel)) and
      "Abrir" in textos(reg.panel), textos(reg.panel))
reg.filtrar("libres")
check("filtra los que no tienen grupo", str(eva[0]) in reg.tabla.tree.get_children() and
      str(e1) not in reg.tabla.tree.get_children())
reg.tabla.elegir(eva[0])
pump()
check("la ficha muestra carnet y teléfono", {"C-01", "88881234", "Copiar"} <= set(textos(reg.panel)), textos(reg.panel))
reg.cambiar_estado()
pump()
check("un inactivo pasa de «Sin grupo» a «Inactivos»", reg.filtros_de(reg._filas[eva[0]]) == ["inactivos"])
db.activar_estudiante(eva[0], uid)
reg._abrir(g)
pump()
ig = app.content_area.winfo_children()[0]
check("la ficha abre el grupo en Inscripciones", ig.notebook.index("current") == 1 and ig.tab_inscripciones.grupo.id() == g)

app.switch_tab("estudiantes")
est = app.content_area.winfo_children()[0]
car = est.mostrar("carnets")
pump()
check("Carnets propone la sede del grupo", car._sede == next(r[15] for r in db.obtener_todos_grupos() if r[0] == g))
check("y muestra a los del grupo", {str(e1), str(e2)} <= set(car.tabla.tree.get_children()))
orden = [int(i) for i in car.tabla.tree.get_children() if int(i) in (e1, e2)]
car.filtrar("faltan")
car.tabla.elegir(orden[0])
pump()
car.var_carnet.set("c-01")
car.guardar_y_seguir()
check("no acepta un carnet repetido", "ya es de otro" in car.lbl_error["text"] and car._actual == orden[0], car.lbl_error["text"])
car.tabla.elegir(orden[1])
pump()
check("no pierde lo escrito al cambiar de fila", car._actual == orden[0] and car.var_carnet.get() == "c-01" and
      car.tabla.id() == orden[0])
check("no deja salir con un carnet repetido", est.mostrar("registro") is None)
car.var_carnet.set("p-1")
car.guardar_y_seguir()
pump()
check("guarda y pasa al siguiente", car._actual == orden[1] and car.tabla.id() == orden[1] and
      ficha.carnet_de(orden[0], car._sede)[1] == "P-1", (car._actual, car.var_carnet.get()))
car.var_carnet.set("p-2")
check("salir guarda lo escrito", est.mostrar("registro") and ficha.carnet_de(orden[1], car._sede)[1] == "P-2")
con = db.obtener_conexion()
con.execute("DELETE FROM EstudianteCentros WHERE num_carnet IN ('P-1', 'P-2')")
con.commit()
con.close()

ct = vista_grupos(2).tab_calificaciones
ct.grupo.poner(g)
ct._grupo_elegido()
def nota_de(est, evaluacion=None):
    return db.obtener_calificaciones(g).get((evaluacion or ev, est))


def escribir_nota(texto):
    ct._editor.delete(0, tk.END)
    ct._editor.insert(0, texto)


primero, segundo = [e[0] for e in ct.estudiantes][:2]
ct.editar(primero, ev)
escribir_nota("75,5")
ct.mover(0, 1)
check("Enter guarda la nota y pasa al siguiente", nota_de(primero) == 75.5 and ct._celda == (segundo, ev) and
      ct.r["filas"][primero]["obtenido"] == 75.5, db.obtener_calificaciones(g))
escribir_nota("101")
check("rechaza una nota mayor que el puntaje", not ct.guardar_celda() and "vale 100" in ct.lbl_ayuda["text"],
      ct.lbl_ayuda["text"])
escribir_nota("61")
app.switch_tab("home")
check("cambiar de pantalla guarda la nota que se estaba escribiendo", nota_de(segundo) == 61, nota_de(segundo))
ct = vista_grupos(2).tab_calificaciones
ct.grupo.poner(g)
ct._grupo_elegido()
ct.pegar("80\r\n90,5\r\n", primero, ev)
check("pega una columna de Excel", (nota_de(primero), nota_de(segundo)) == (80, 90.5), db.obtener_calificaciones(g))
ct.pegar("80\n900", primero, ev)
check("no pega nada si una nota no sirve", nota_de(primero) == 80 and "línea 2" in ultimo()[2], ultimo())
ct.pegar("1\n2\n" * 20, primero, ev)
check("no pega más filas que estudiantes", nota_de(primero) == 80 and "solo hay" in ultimo()[2], ultimo())
ct.editar(primero, ev)
ct.clipboard_clear()
ct.clipboard_append("70\n71\n")
ct._editor.event_generate("<<Paste>>")
check("Ctrl+V en una celda pega la columna", (nota_de(primero), nota_de(segundo)) == (70, 71), db.obtener_calificaciones(g))
pump()
hoja = ct.c["cue", "ev"]
hoja.event_generate("<Button-1>", x=ct._x[0][2] + 20, y=ct.alto + 5)
check("un clic abre la celda", ct._celda == (segundo, ev), ct._celda)
escribir_nota("")
ct.guardar_celda()
check("dejarla vacía borra la nota", nota_de(segundo) is None)
ct.cargar()
ct.ir_a_pendiente()
check("lleva a la nota pendiente", ct._celda == (segundo, ev), ct._celda)
ct._cancelar()
db.guardar_calificacion(ev, segundo, 61)

it = vista_grupos(1).tab_inscripciones
it.grupo.poner(g)
it._grupo_elegido()
antes = len(it._datos)
real_pedir, PEDIDO = ficha.pedir, {}


def pedir_ficha(parent, titulo, campos, validar):
    """Como si el docente completara el formulario: valores iniciales más lo que indique PEDIDO."""
    planos = [c for x in campos for c in (x if isinstance(x, list) else [x])]
    d = {c[0]: PEDIDO.get(c[0], c[3] or "") for c in planos}
    error = validar(d)
    LOG.append(("ficha", titulo, error or d))
    return None if error else d


ficha.pedir = pedir_ficha
it.var_buscar.set("ana lucía pérez gómez")
check("quien no existe se puede registrar", it.btn_registrar.winfo_manager() == "pack" and not it.btn_inscribir.winfo_manager())
PEDIDO.update(doc="001-010195-0001B", carnet="c-01")
it._entrar()
check("rechaza un carnet de otro estudiante de la sede", "ya es de otro" in str(ultimo()[2]) and len(it._datos) == antes, ultimo())
PEDIDO.update(carnet="c-77")
it._entrar()
ana = next((d for d in it._datos if d["nombre"] == "PÉREZ GÓMEZ, ANA LUCÍA"), None)
check("registra e inscribe en un paso, con su carnet", ana and ana["carnet"] == "C-77" and len(it._datos) == antes + 1 and
      it.var_buscar.get() == "" and it.inscritos.id() == ana["ins"], (ultimo(), it._datos))
check("avisa que falta el sexo", ana and ana["faltan"])
PEDIDO.clear()
PEDIDO.update(sexo="Femenino")
it.filtrar("faltan")
it.inscritos.elegir(ana["ins"])
it.editar()
ana = next(d for d in it._datos if d["ins"] == ana["ins"])
check("completa los datos sin salir del grupo", ana["sexo"] == "F" and ana["carnet"] == "C-77" and not ana["faltan"], ana)
ficha.pedir = real_pedir
it.filtrar("todos")
db.desinscribir_estudiante(ana["ins"])
it.cargar()
it.inscritos.elegir(ana["ins"])
pump()
check("un retirado se puede volver a inscribir", it.btn_volver.winfo_manager() == "pack" and not it.btn_quitar.winfo_manager())
it.reinscribir()
check("vuelve a quedar activo", next(d["activo"] for d in it._datos if d["ins"] == ana["ins"]))
it.var_buscar.set("rios eva")
it._entrar()
check("Enter inscribe al único que coincide", any(d["est"] == eva[0] for d in it._datos), ultimo())
db.eliminar_inscripcion(next(d["ins"] for d in it._datos if d["est"] == eva[0]))
db.eliminar_inscripcion(ana["ins"])
it.cargar()
check("queda como estaba", len(it._datos) == antes)

cu = vista_grupos(3).tab_cuaderno
cu.refrescar(seleccionar=g)
cu._vars_datos["aula"][0].set("Lab 2")
messagebox.askyesnocancel = lambda *a, **k: None
app.switch_tab("home")
check("no se pierde lo escrito en el cuaderno al cambiar de pantalla", app.current_tab == "groups" and
      cu._vars_datos["aula"][0].get() == "Lab 2")
cu._cargar_plan()
cu.cargar_unidades()
check("tocar el plan no borra lo escrito en otros pasos", cu._vars_datos["aula"][0].get() == "Lab 2")
messagebox.askyesnocancel = responder
app.switch_tab("home")
check("al responder que sí, lo guarda y sale", app.current_tab == "home" and db.obtener_cuaderno(g)["aula"] == "Lab 2")

app.switch_tab("asistencia")
av = app.content_area.winfo_children()[0]
hist = av.tab_historial
av.notebook.select(1)
pump()
hist.grupo.poner(g)
hist._grupo_elegido()
pump()
check("el historial se abre con la última clase", hist.sesiones.id() is not None and
      len(hist.detalle.tree.get_children()) == 2)
reporte_xlsx = os.path.join(os.path.dirname(salida_xlsx), "reporte.xlsx")
_guardar, filedialog.asksaveasfilename = filedialog.asksaveasfilename, lambda **kw: reporte_xlsx
hist.btn_reporte.invoke()
filedialog.asksaveasfilename = _guardar
check("el historial genera el reporte en Excel", os.path.exists(reporte_xlsx) and
      str(hist.btn_reporte.cget("state")) == "normal", ultimo())
fecha = hist._clases[hist.sesiones.id()][0]
hist.corregir()
pump()
check("desde el historial se abre la clase para corregirla", av.notebook.index("current") == 0 and
      av.tab_lista._cargado == (g, fecha), av.tab_lista._cargado)

app.switch_tab("config")
rv = app.content_area.winfo_children()[0].mostrar("roles")
pump()
roles = {r[1]: r[0] for r in db.obtener_todos_roles()}
rv.lista.tabla.elegir(roles["Docente"])
pump()
antes = db.obtener_permisos_rol(roles["Docente"])
rv.vars["usuarios", "ver"].set(True)
rv._cambio()
messagebox.askyesnocancel = lambda *a, **k: False
app.switch_tab("home")
check("descartar los permisos cambiados no los guarda", db.obtener_permisos_rol(roles["Docente"]) == antes)
messagebox.askyesnocancel = responder
app.switch_tab("config")
cfg = app.content_area.winfo_children()[0]
rv = cfg.mostrar("roles")
pump()
rv.lista.tabla.elegir(roles["Docente"])
pump()
rv.vars["usuarios", "editar"].set(True)
rv._marcada("usuarios", "editar")
check("dar permiso para editar da también el de ver", rv.vars["usuarios", "ver"].get())
rv.vars["usuarios", "ver"].set(False)
rv._marcada("usuarios", "ver")
check("quitar el de ver quita los demás", not rv.vars["usuarios", "editar"].get())
rv.lista.tabla.elegir(roles["Creador"])
pump()
rv.vars["roles", "editar"].set(False)
check("nadie se quita a sí mismo el acceso a Roles", not rv.guardar() and ultimo()[1] == "No se puede guardar", ultimo())
rv._mostrar_rol(roles["Creador"])
sec = cfg.mostrar("centros")
pump()
sec.tabla.elegir(next(r[15] for r in db.obtener_todos_grupos() if r[0] == g))
pump()
check("la ficha de la sede muestra sus grupos", "Abrir" in textos(sec.panel), textos(sec.panel))
check("al desactivar avisa de los grupos que la usan", "sigue" in sec.aviso_estado(sec._filas[sec.tabla.id()]))
copia = cfg.mostrar("copia")
destino = os.path.join(os.path.dirname(db.DB_NAME), "copia.db")
filedialog.asksaveasfilename = lambda **kw: destino
copia.copiar()
otra = db.sqlite3.connect(destino)
iguales = otra.execute("SELECT COUNT(*) FROM Estudiantes").fetchone()[0] == len(db.obtener_todos_estudiantes())
otra.close()
check("la copia de seguridad tiene todos los datos", iguales and db.ultima_copia()[1] == destino, ultimo())
filedialog.asksaveasfilename = lambda **kw: db.DB_NAME
copia.copiar()
check("no deja copiar sobre la base en uso", ultimo()[0] == "error" and db.obtener_todos_estudiantes(), ultimo())

print("8. Usuario Docente: cambio obligatorio y permisos")
roles = {r[1]: r[0] for r in db.obtener_todos_roles()}
db.insertar_usuario("docente", "Temp#2026x", None, "Doc", None, roles["Docente"], uid)
app.cerrar_sesion()
pump()
check("cerrar sesión vuelve al acceso", root.state() == "withdrawn" and len(toplevels(LoginView)) == 1)
lg = toplevels(LoginView)[0]
check("usuario no viene precargado si no se pidió", lg.ent_user.get() == "")
lg._olvido()
pump()
check("explica qué hacer si olvidó la contraseña", any("Restablecer" in x for x in textos(lg)))
for w in lg.winfo_children():
    if isinstance(w, ui.Dialogo):
        w.destroy()
pump()
lg.ent_user.insert(0, "docente")
lg.var_recordar.set(True)
lg.ent_pass.insert(0, "Temp#2026x")
lg.intentar_login()
pump()
cambio = [w for w in lg.winfo_children() if isinstance(w, CambioPasswordObligatorio)]
check("pide cambio obligatorio de contraseña", len(cambio) == 1)
c = cambio[0]
c.ent_nueva.insert(0, "Temp#2026x")
c.ent_confirma.insert(0, "Temp#2026x")
c._guardar()
pump()
check("rechaza repetir la temporal", "diferente" in c.lbl_error["text"])
c.ent_nueva.delete(0, tk.END)
c.ent_confirma.delete(0, tk.END)
c.ent_nueva.insert(0, "Docente#2026")
c.ent_confirma.insert(0, "Docente#2026")
c._guardar()
pump()
check("entra tras cambiar contraseña", not toplevels(LoginView) and app.usuario_nombre == "Doc")
app.switch_tab("config")
pump()
cfg = app.content_area.winfo_children()[0]
check("Docente en Configuración solo ve Mi cuenta", [o[1] for o in cfg.menu_options] == ["cuenta"],
      [o[1] for o in cfg.menu_options])
mc = cfg.area.winfo_children()[0]
for ent, texto in zip(mc.claves, ("Docente#2026", "corta", "corta")):
    ent.insert(0, texto)
mc.reglas.pintar()
check("Mi cuenta marca lo que ya cumple la contraseña", [r["text"][0] for r in mc.reglas.lineas] == list("○○✔○○✔"),
      [r["text"] for r in mc.reglas.lineas])
mc._cambiar_password()
check("Mi cuenta dice lo que le falta", "una mayúscula" in mc.lbl_error["text"], mc.lbl_error["text"])
for ent in mc.claves[1:]:
    ent.delete(0, tk.END)
    ent.insert(0, "Nueva#2027")
mc._cambiar_password()
check("Mi cuenta cambia la contraseña", mc.lbl_error["text"] == "" and db.login_usuario("docente", "Nueva#2027"))
gv = vista_grupos(0)
gv.tab_grupos.crear()
pump()
check("Docente no puede crear grupos", ultimo()[1] == "Acceso denegado", ultimo())
gv = vista_grupos(3)
gv.tab_cuaderno._guardar_datos()
check("Docente no puede editar el cuaderno", ultimo()[1] == "Acceso denegado", ultimo())
app.switch_tab("asistencia")
pump()
av = app.content_area.winfo_children()[0]
av.notebook.select(1)
pump()
av.tab_historial.eliminar()
pump()
check("Docente no puede eliminar sesiones", ultimo()[1] == "Acceso denegado", ultimo())
app.cerrar_sesion()
pump()
lg = toplevels(LoginView)[0]
check("recuerda el usuario si se pidió", lg.ent_user.get() == "docente" and lg.var_recordar.get())
lg.var_recordar.set(False)
lg.ent_pass.insert(0, "Nueva#2027")
lg.intentar_login()
pump()
check("y lo olvida al desmarcarlo", db.usuario_recordado() == "" and not toplevels(LoginView))

root.destroy()
print()
print("DIÁLOGOS MOSTRADOS:", len(LOG))
if ERRORES:
    print("FALLAS:")
    for e in ERRORES:
        print(" -", e)
    sys.exit(1)
print("RESULTADO: todo OK")
