"""
Recorre el horario de la escuela con datos ficticios, dentro de SPAE. Usa una base temporal.

    python3 tests/prueba_horario.py [carpeta para capturas]
"""
import copy
import faulthandler
import os
import sys
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace as NS

faulthandler.dump_traceback_later(100, exit=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp()
import database as db  # noqa: E402
import main  # noqa: E402
from horario import datos as D, excel  # noqa: E402
from views import horario_generar, horario_pasos, horario_view, ui  # noqa: E402
from views.login_view import LoginView  # noqa: E402

FALLAS, ERRORES = [], []
FOTOS = sys.argv[1] if len(sys.argv) > 1 else None


def check(texto, bien, dato=""):
    print(("  OK    " if bien else "  FALLA ") + texto + ("" if bien else f"   {dato}"))
    if not bien:
        FALLAS.append(texto)


def foto(nombre):
    if FOTOS:
        sys.path.append(os.path.expandvars(r"%USERPROFILE%/AppData/Roaming/Python/Python311/site-packages"))
        from PIL import ImageGrab
        raiz.attributes("-topmost", True)
        raiz.update()
        time.sleep(.2)
        x, y = raiz.winfo_rootx(), raiz.winfo_rooty()
        ImageGrab.grab((x, y, x + raiz.winfo_width(), y + raiz.winfo_height())).save(os.path.join(FOTOS, nombre + ".png"))


for m in (horario_view, horario_pasos, horario_generar, ui):
    for f in ("askyesno", "showwarning", "showerror", "showinfo"):
        setattr(m.messagebox, f, lambda *a, f=f, **k: ERRORES.append((f, a)) or True)
if os.name == "nt":
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
raiz = tk.Tk()
raiz.report_callback_exception = lambda *a: (ERRORES.append(("excepción", a[1])), sys.excepthook(*a))
db.PBKDF2_ITERACIONES = 1000
admin = db.crear_usuario_inicial("admin", "Clave#2026x", None, "Admin", None)
docente = db.insertar_usuario("doc", "Clave#2026x", None, "Doc", None, next(r[0] for r in db.obtener_todos_roles() if r[1] == "Docente"), admin)
spae = main.AppAsistencia(raiz)
for w in raiz.winfo_children():
    if isinstance(w, LoginView):
        w.destroy()


def entrar(id_usuario, nombre):
    spae.login_exitoso(id_usuario, nombre)
    raiz.update()


def visible():
    return "horario" in spae.buttons and bool(spae.buttons["horario"].master.winfo_manager())


entrar(admin, "Admin")
check("viene apagado: no está en el menú", not visible())
spae.ir_a("config", "horario")
raiz.update()
opcion = spae.content_area.winfo_children()[0].area.winfo_children()[0]
opcion.var.set(True)
opcion.cambiar()
raiz.update()
check("al activarlo aparece antes de Configuración", visible() and spae.buttons["horario"].winfo_rootx() < spae.buttons["config"].winfo_rootx())
check("todo el menú cabe en la ventana", spae.buttons["config"].winfo_rootx() + spae.buttons["config"].winfo_width() < raiz.winfo_rootx() + raiz.winfo_width() - 150)
foto("ho-opcion")
spae.switch_tab("horario")
raiz.update()
app = spae.content_area.winfo_children()[0]
check("empieza con la bienvenida", app.d is None)
foto("ho-inicio")
respuestas = []
ui.pedir = lambda parent, titulo, campos, validar=None, texto="": (lambda v: (check(f"{titulo}: datos válidos", not (validar and validar(v))), v)[1])(respuestas.pop(0))

print("1. Escuela")
respuestas.append({"nombre": "Prueba"})
app.nuevo()
raiz.update()
p = app.pagina
check("abre el paso 1", app.paso == "escuela" and app.d["nombre"] == "Prueba")
for s in ("1A", "1B", "2A"):
    p.vars[s].set(True)
check("guarda las secciones", db.obtener_horario(app.id)["secciones"] == ["1A", "1B", "2A"])
check("miércoles usa la otra jornada", app.d["dias"] == [0, 0, 1, 0, 0] and D.capacidad(app.d) == 30)
p.editores[0].vars[0][0].set("siete")
check("una hora mala no se guarda y lo dice", app.d["jornadas"][0]["filas"][0][0] == "7:15" and "siete" in p.editores[0].lbl["text"])
app.ir("docentes")
check("y no deja cambiar de paso", app.paso == "escuela" and ERRORES.pop()[0] == "showwarning")
p.editores[0].vars[0][0].set("7:00")
p.editores[0].agregar()
check("agregar una hora suma un bloque por día normal", D.capacidad(app.d) == 34, D.capacidad(app.d))
p.editores[0].quitar(7)
p.editores[0].vars[0][0].set("7:15")
check("quitarla vuelve a 30", D.capacidad(app.d) == 30 and app.d["jornadas"][0]["filas"][0][0] == "7:15")

print("2. Asignaturas")
app.ir("asignaturas")
p = app.pagina
for a, n in zip(app.d["asignaturas"], (8, 2, 6, 4, 4, 2, 2, 1, 1)):
    p.campos[a["id"], "1"][0].set(str(n))
p.campos[1, "1"][0].set("x")
check("ignora lo que no es un número", app.d["asignaturas"][0]["bloques"]["1"] == 8)
p.campos[1, "1"][0].set("8")
p.copiar()
check("copia 1.º a los demás", app.d["asignaturas"][2]["bloques"] == {"1": 6, "2": 6} and p.totales["2"]["text"] == "30")
respuestas.append({"nombre": "Música", "corto": ""})
p.nueva()
p.eliminar(app.d["asignaturas"][-1])
check("agrega y elimina una asignatura", len(app.d["asignaturas"]) == 9 and ERRORES.pop()[0] == "askyesno")

print("3. Docentes")
app.ir("docentes")
p = app.pagina
respuestas.append({"nombres": "Ana Uno\nLuis Dos\n\nana uno\nEva Tres"})
p.lista()
check("agrega la lista sin repetir", [x["nombre"] for x in app.d["docentes"]] == ["Ana Uno", "Luis Dos", "Eva Tres"])
raiz.update()
x = p.actual()
w, h, cab = p._medidas
p._clic(NS(x=w * 1.5, y=cab + h * 1.5))
check("marca una hora que no puede", p.actual()["no"] == [[1, 1]] and p.actual() is x, x["no"])
p._clic(NS(x=w * 1.5, y=cab + h * 1.5))
check("y la desmarca", p.actual()["no"] == [])

print("4. Quién da cada clase")
app.ir("cargas")
p = app.pagina
raiz.update()
check("faltan todas", "27" in p.lbl["text"], p.lbl["text"])
ids = {x["nombre"]: x["id"] for x in app.d["docentes"]}
for i, n in enumerate(("Ana Uno", "Luis Dos", "Eva Tres")):
    p.tabla.elegir(ids[n])
    p._clic(NS(x=5, y=p.h * (i + .5)))
check("clic en la sección asigna lo que falta", D.carga(app.d) == {1: 30, 2: 30, 3: 30} and "Todas" in p.lbl["text"], D.carga(app.d))
p._clic(NS(x=p.x0 + 5, y=p.h * 2.5))
check("clic en la clase la quita y la pone", D.carga(app.d)[3] == 22)
p._clic(NS(x=p.x0 + 5, y=p.h * 2.5))

check("sin docente guía, su columna no existe", app.d["guias"] == {} and p.g0 == p.x0)
p.con_guia.set(True)
p._con_guia()
p.tabla.elegir(ids["Ana Uno"])
p._clic(NS(x=p.g0 + 5, y=p.h * .5))
p._clic(NS(x=p.g0 + 5, y=p.h * 1.5))
check("un docente guía una sola sección", app.d["guias"] == {"1B": ids["Ana Uno"]} and D.carga(app.d) == {1: 30, 2: 30, 3: 30}, app.d["guias"])
app.ir("docentes")
app.pagina.con_ins.set(True)
app.pagina._inspectoria()
raiz.update()
check("inspectoría agrega su columna", len(app.pagina.tabla.tree["columns"]) == 4)

print("5. Horario")
app.ir("horario")
p = app.pagina
raiz.update()
check("sin nada que lo impida se puede generar", str(p.b_generar["state"]) == "normal" and str(p.b_excel["state"]) == "disabled")


def generar():
    app.pagina.generar()
    fin = time.time() + 70
    while app.pagina.hilo and time.time() < fin:
        raiz.update()
        time.sleep(.01)
    raiz.update()


generar()
check("genera sin choques", app.d["horario"] and D.choques(app.d) == [] and not ERRORES, ERRORES)
check("queda guardado", db.obtener_horario(app.id)["horario"] == app.d["horario"])
h = next(h for h in p.mias())
p._elegir(h)
destino = next((c for c, m in p.lugares.items() if not m), None)
check("explica por qué no se puede mover a otras horas", any(p.lugares.values()) and "bloque" not in str(ERRORES))
if destino:
    x, y0, y1 = next((x, a, b) for d_, b_, x, a, b in p.celdas if (d_, b_) == destino)
    p._clic(NS(x=x + 5, y=(y0 + y1) / 2))
    check("mueve la clase con un clic", (h["dia"], h["ini"]) == destino and D.choques(app.d) == [] and p.elegida is None)
p.opciones_de(h)[0][1]()
check("la fija", h["fija"] and db.obtener_horario(app.id)["horario"] == app.d["horario"])
p.modo.set("Docente")
p.llenar(0)
raiz.update()
check("muestra el horario del docente", "30 bloques" in p.lbl["text"], p.lbl["text"])
ruta = os.path.join(FOTOS or tempfile.mkdtemp(), "horario-chico.xlsx")
excel.generar(app.d, ruta)
app.ir("cargas")
app.pagina.tabla.elegir(ids["Luis Dos"])
raiz.update()
app.pagina._clic(NS(x=app.pagina.x0 + 5, y=app.pagina.h * .5))
app.ir("horario")
raiz.update()
check("al cambiar un docente pide generar otra vez", D.choques(app.d) and str(app.pagina.b_excel["state"]) == "disabled")
ERRORES.clear()

print("6. Otros horarios")
app.ejemplo()
raiz.update()
check("abre el ejemplo", len(app.d["secciones"]) == 16 and app.paso == "horario")
t = time.time()
generar()
print(f"        ejemplo de 16 secciones: {time.time() - t:.1f} s")
check("genera las 16 secciones sin choques", app.d["horario"] and D.choques(app.d) == [] and not ERRORES, ERRORES)
excel.generar(app.d, os.path.join(os.path.dirname(ruta), "horario-16.xlsx"))
foto("ho-seccion")
h = next(h for h in app.pagina.mias() if h["largo"] == 1)
app.pagina._elegir(h)
foto("ho-mover")
app.pagina.soltar()
app.pagina.modo.set("Docente")
app.pagina.llenar(3)
foto("ho-docente")
app.ir("cargas")
raiz.update()
p = app.pagina
p.sx.tk.call(p.sx["command"], "moveto", 1)
raiz.update()
antes = copy.deepcopy(app.d)
p.tabla.elegir(20)
p._clic(NS(x=p.c.winfo_width() - 12, y=p.h * .5))
check("la última asignatura se alcanza aunque la ventana sea angosta", app.d["da"]["1A|9"] == 20 and p.cab_c.xview() == p.c.xview(),
      (app.d["da"]["1A|9"], p.c.xview()))
foto("ho-cargas-derecha")
app.d.update(da=antes["da"], horario=antes["horario"])  # Al cambiar de docente, la clase sale del horario
app.cambio()
for k in ("escuela", "asignaturas", "docentes", "cargas"):
    app.ir(k)
    raiz.update()
    foto("ho-" + k)
respuestas.append({"turno": "Vespertino", "e0": "12:30", "e1": "12:15"})
app.otro_turno()
raiz.update()
check("crea el otro turno con las horas corridas", app.paso == "escuela" and app.d["turno"] == "Vespertino"
      and D.horas(app.d, 0)[0] == ("12:30", "13:15") and D.filas_del_dia(app.d, 2)[0][0] == "12:15")
check("los dos turnos se distinguen en la lista", app.combo["values"][:2] == ("Ejemplo · Vespertino", "Ejemplo · Matutino"), app.combo["values"])
foto("ho-turno")
p = app.pagina
p.turno.set("Nocturno")
check("el nombre del turno es libre", D.titulo(db.obtener_horario(app.id)) == "Ejemplo · Nocturno")
p.limites[1].set(4)
p._limites()
check("no esconde secciones marcadas", ERRORES.pop()[1][0] == "Hay secciones marcadas" and app.d["grados"] == [1, 6] and p.limites[1].get() == "6")
p.limites[1].set(11)
p.limites[2].set("H")
p._limites()
for s in ("7A", "10H", "11C"):
    p.vars[s].set(True)
raiz.update()
check("admite secundaria y más secciones", db.obtener_horario(app.id)["secciones"][-3:] == ["7A", "10H", "11C"] and len(p.vars) == 88)
foto("ho-libre")
for g in "89":
    p.vars[g + "A"].set(True)
app.ir("asignaturas")
raiz.update()
check("los once grados caben en la tabla", app.pagina.f.winfo_reqwidth() <= app.pagina.f.winfo_width(), (app.pagina.f.winfo_reqwidth(), app.pagina.f.winfo_width()))
foto("ho-once")
app.pagina._modo(app.d["asignaturas"][1], NS(selection_clear=lambda: None, get=lambda: "90 seguidos"))
check("la duración corta guarda lo mismo", db.obtener_horario(app.id)["asignaturas"][1]["modo"] == D.SEGUIDOS)
app.d["grados"], app.d["secciones"] = [1, 12], [f"{g}A" for g in range(1, 13)]
app.ir("asignaturas")
raiz.update()
check("y doce también", app.pagina.f.winfo_reqwidth() <= app.pagina.f.winfo_width(), (app.pagina.f.winfo_reqwidth(), app.pagina.f.winfo_width()))
ERRORES[:] = [e for e in ERRORES if e[0] != "askyesno"]
app.eliminar()
respuestas.append({"nombre": "II semestre"})
app.copiar()
check("copia para otro semestre", (app.d["nombre"], app.d["da"], len(app.d["docentes"]), app.paso) == ("II semestre", {}, 20, "docentes"))
app.ir("horario")
raiz.update()
foto("ho-falta")
check("sin docentes asignados no deja generar", str(app.pagina.b_generar["state"]) == "disabled")
app.eliminar()
check("elimina y abre otro", len(db.obtener_horarios()) == 2 and app.d["nombre"] != "II semestre")
print("7. Permisos")
nombres = [n for _, n in db.obtener_horarios()]
spae.cerrar_sesion()
for w in raiz.winfo_children():
    if isinstance(w, LoginView):
        w.destroy()
entrar(docente, "Doc")
check("el docente lo ve en su menú", visible())
spae.switch_tab("horario")
app = spae.content_area.winfo_children()[0]
raiz.update()
app.combo.current(nombres.index("Ejemplo · Matutino"))
app._elegido()
raiz.update()
p = app.pagina
check("solo ve el horario armado", app.paso == "horario" and not p.b_generar.winfo_manager() and not app.b_mas.winfo_manager()
      and not next(iter(app.pasos.values()))[0].winfo_viewable())
check("puede sacarlo en Excel", str(p.b_excel["state"]) == "normal")
check("no puede mover clases", not p.c.bind("<Button-1>"))
foto("ho-docente-ve")
spae.cerrar_sesion()
ERRORES[:] = [e for e in ERRORES if e[0] != "askyesno"]
check("sin errores en pantalla", not ERRORES, ERRORES)
raiz.destroy()
print("RESULTADO:", "todo OK" if not FALLAS else f"{len(FALLAS)} FALLAS")
