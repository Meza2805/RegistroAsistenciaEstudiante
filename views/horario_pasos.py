"""Los cuatro primeros pasos: escuela, asignaturas, docentes y quién da cada clase."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from horario import datos as D
from views import tema, ui

CABECERA, LINEA = "#eef1f4", "#e6ebef"


class Pagina(tk.Frame):
    """app: la ventana principal, con .d (los datos) y .cambio() para guardar."""
    titulo = texto = ""

    def __init__(self, parent, app):
        super().__init__(parent, bg="white")
        self.app = app
        cab = self.cab = tk.Frame(self, bg="white")
        cab.pack(fill="x", padx=20, pady=(14, 8))
        izq = tk.Frame(cab, bg="white")
        izq.pack(side="left")
        tk.Label(izq, text=self.titulo, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 15, "bold")).pack(anchor="w")
        ui.ayuda(izq, self.texto, font=(tema.FUENTE, 10)).pack(anchor="w")
        self.cuerpo = tk.Frame(self, bg="white")
        self.cuerpo.pack(expand=True, fill="both", padx=20, pady=(0, 12))
        self.construir()

    @property
    def d(self):
        return self.app.d

    def construir(self):
        raise NotImplementedError

    def salir(self):
        """Antes de cambiar de paso: guarda lo que se esté escribiendo. False si hay algo que corregir."""
        return True


# ---------------------------------------------------------------------------
class Escuela(Pagina):
    titulo, texto = "Escuela y horas", "Las secciones que hay y a qué hora es cada bloque de clase."

    def construir(self):
        f = tk.Frame(ui.desplazable(self.cuerpo), bg="white")
        f.pack(fill="both", expand=True)
        fila = tk.Frame(f, bg="white")
        fila.pack(fill="x")
        for clave, texto in (("escuela", "Nombre de la escuela"), ("nombre", "Nombre de este horario")):
            c = tk.Frame(fila, bg="white")
            c.pack(side="left", fill="x", expand=True, padx=(0, 14))
            ui.etiqueta(c, texto).pack(fill="x", pady=(0, 3))
            var = tk.StringVar(self, self.d[clave])
            ui.entrada(c, textvariable=var).pack(fill="x")
            var.trace_add("write", lambda *_, k=clave, v=var: self._texto(k, v.get().strip()))
        c = tk.Frame(fila, bg="white")
        c.pack(side="left")
        ui.etiqueta(c, "Turno (si hay varios)").pack(fill="x", pady=(0, 3))
        self.turno = tk.StringVar(self, self.d["turno"])
        turno = ttk.Combobox(c, textvariable=self.turno, values=D.TURNOS, width=13)
        turno.pack(ipady=4)
        self.turno.trace_add("write", lambda *_: self._texto("turno", self.turno.get().strip()))

        ui.etiqueta(f, "Secciones", font=(tema.FUENTE, 12, "bold")).pack(fill="x", pady=(18, 4))
        c = tk.Frame(f, bg="white")
        c.pack(anchor="w", pady=(0, 6))
        self.limites = []
        for texto, valores in (("Grados: del", range(1, D.MAX_GRADO + 1)), ("al", range(1, D.MAX_GRADO + 1)), ("Secciones: hasta la", D.LETRAS)):
            tk.Label(c, text=texto, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 10)).pack(side="left", padx=(0, 6))
            w = ttk.Combobox(c, values=list(valores), state="readonly", width=3)
            w.pack(side="left", padx=(0, 14))
            w.bind("<<ComboboxSelected>>", lambda e: self._limites())
            self.limites.append(w)
        self.rejilla = tk.Frame(f, bg="white")
        self.rejilla.pack(anchor="w")
        self._pintar_secciones()
        self.lbl_secciones = ui.ayuda(f, "")
        self.lbl_secciones.pack(fill="x", pady=(4, 0))

        ui.etiqueta(f, "Horas de clase", font=(tema.FUENTE, 12, "bold")).pack(fill="x", pady=(18, 0))
        ui.ayuda(f, "Solo se programan los bloques marcados como Clase. Escriba «Receso», «Habilidades para la Vida» u otro nombre "
                    "en los demás.").pack(fill="x", pady=(0, 6))
        dias = tk.Frame(f, bg="white")
        dias.pack(anchor="w", pady=(0, 6))
        ui.etiqueta(dias, "Días con otro horario").pack(side="left", padx=(0, 8))
        self.vars_dias = []
        for i, dia in enumerate(D.DIAS):
            v = tk.BooleanVar(self, self.d["dias"][i] == 1)
            self.vars_dias.append(v)
            ui.casilla(dias, dia, v).pack(side="left", padx=(0, 8))
            v.trace_add("write", lambda *_: self._dias())
        doble = tk.Frame(f, bg="white")
        doble.pack(fill="x")
        doble.columnconfigure((0, 1), weight=1, uniform="j")
        self.editores = []
        for j, jornada in enumerate(self.d["jornadas"]):
            caja = tk.Frame(doble, bg="white")
            caja.grid(row=0, column=j, sticky="new", padx=(0 if j == 0 else 18, 0))
            self.editores.append(Jornada(caja, self, jornada))
        self.cruza = tk.BooleanVar(self, self.d["cruza_receso"])
        ui.casilla(f, "Una clase de 90 minutos puede seguir después del receso", self.cruza).pack(anchor="w", pady=(10, 0))
        self.lbl_cabe = ui.ayuda(f, "")
        self.lbl_cabe.pack(fill="x", padx=(28, 0))
        self.cruza.trace_add("write", lambda *_: self._cruza())
        self.contar()

    def _texto(self, clave, texto):
        if clave != "nombre" or texto:
            self.d[clave] = texto
            self.app.cambio()

    def _pintar_secciones(self):
        (del_, al), n = self.d["grados"], self.d["letras"]
        for w, x in zip(self.limites, (del_, al, D.LETRAS[n - 1])):
            w.set(x)
            w.selection_clear()
        for w in self.rejilla.winfo_children():
            w.destroy()
        self.vars = {}
        lados = 2 if n <= 5 else 1  # Con más letras no caben dos grados por fila
        for i, g in enumerate(map(str, range(del_, al + 1))):
            fila, col = i // lados, i % lados * 7
            ui.etiqueta(self.rejilla, f"{g}.º grado").grid(row=fila, column=col, sticky="w", padx=(40 if col else 0, 10))
            for j, l in enumerate(D.LETRAS[:n], 1):
                v = self.vars[g + l] = tk.BooleanVar(self, g + l in self.d["secciones"])
                ui.casilla(self.rejilla, l, v).grid(row=fila, column=col + j, padx=4)
                v.trace_add("write", lambda *_: self._secciones())

    def _limites(self):
        """Las secciones ya marcadas no se quitan solas: primero hay que desmarcarlas."""
        a, b, n = int(self.limites[0].get()), int(self.limites[1].get()), D.LETRAS.index(self.limites[2].get()) + 1
        a, b = min(a, b), max(a, b)
        fuera = [s for s in self.d["secciones"] if not a <= int(D.grado(s)) <= b or s[-1] not in D.LETRAS[:n]]
        if fuera:
            messagebox.showwarning("Hay secciones marcadas", f"Primero desmarque {', '.join(fuera[:8])}{'…' if len(fuera) > 8 else ''}.")
        else:
            self.d.update(grados=[a, b], letras=n)
            self.app.cambio()
        self._pintar_secciones()

    def _secciones(self):
        self.d["secciones"] = [s for s, v in self.vars.items() if v.get()]
        self.app.cambio()
        self.contar()

    def horas_cambiaron(self):
        """Con otras horas, lo ya armado puede no caber: se descarta."""
        n = [sum(t) for t in D.tramos(self.d)]
        for x in self.d["docentes"]:
            x["no"] = [l for l in x["no"] if l[1] < n[l[0]]]
        if self.d["horario"] and D.choques(self.d):
            self.d["horario"] = []
        self.app.cambio()
        self.contar()

    def _dias(self):
        self.d["dias"] = [int(v.get()) for v in self.vars_dias]
        self.horas_cambiaron()

    def _cruza(self):
        self.d["cruza_receso"] = self.cruza.get()
        self.horas_cambiaron()

    def contar(self):
        n = len(self.d["secciones"])
        self.lbl_secciones.config(text=f"{n} {'sección' if n == 1 else 'secciones'}")
        dobles = sum(k // 2 for t in D.tramos(self.d) for k in t)
        self.lbl_cabe.config(text=f"En la semana hay {D.capacidad(self.d)} bloques por sección. Caben hasta {dobles} clases de 90 minutos; "
                                  "el resto va en bloques de 45.")

    def salir(self):
        for e in self.editores:
            texto = e.leer()
            if texto and (e.jornada is self.d["jornadas"][0] or 1 in self.d["dias"]):
                messagebox.showwarning("Revise las horas", f"{e.jornada['nombre']}: {texto}")
                return False
        return True


class Jornada:
    """Las filas de un tipo de día: inicio, fin y qué es."""

    def __init__(self, caja, pagina, jornada):
        self.pagina, self.jornada, self.caja = pagina, jornada, caja
        ui.etiqueta(caja, jornada["nombre"], font=(tema.FUENTE, 10, "bold"), fg=tema.PRIMARIO).pack(fill="x", pady=(4, 4))
        self.filas = tk.Frame(caja, bg="white")
        self.filas.pack(fill="x")
        self.filas.columnconfigure(2, weight=1)
        self.lbl = ui.ayuda(caja, "", fg=tema.PELIGRO)
        self.lbl.pack(fill="x")
        ui.Boton(caja, "＋  Agregar hora", self.agregar, padx=10, pady=4).pack(anchor="w", pady=(2, 0))
        self.pintar()

    def pintar(self):
        for w in self.filas.winfo_children():
            w.destroy()
        self.vars = []
        for i, fila in enumerate(self.jornada["filas"]):
            v = [tk.StringVar(self.caja, x) for x in fila]
            self.vars.append(v)
            for c in (0, 1):
                ui.entrada(self.filas, textvariable=v[c], width=6, font=(tema.FUENTE, 10), bd=4, justify="center").grid(
                    row=i, column=c, padx=(0, 4), pady=2)
            ttk.Combobox(self.filas, textvariable=v[2], values=[D.CLASE, "Receso", "Habilidades para la Vida"]).grid(
                row=i, column=2, sticky="ew", pady=2)
            q = tk.Button(self.filas, text="✕", bg="white", fg=tema.GRIS, relief="flat", bd=0, cursor="hand2",
                          activebackground="white", activeforeground=tema.PELIGRO, command=lambda i=i: self.quitar(i))
            q.grid(row=i, column=3, padx=(4, 0))
            for x in v:
                x.trace_add("write", lambda *_: self.leer())
        self.leer(guardar=False)

    def leer(self, guardar=True):
        """Guarda las filas si son válidas. Devuelve el error, o None."""
        filas = [[v.get().strip() for v in f] for f in self.vars]
        filas = [[a, b, t or D.CLASE] for a, b, t in filas]
        error = D.error_jornada(filas)
        self.lbl.config(text=error[0].upper() + error[1:] if error else "")
        if not error and guardar and filas != self.jornada["filas"]:
            self.jornada["filas"] = filas
            self.pagina.horas_cambiaron()
        return error

    def agregar(self):
        if self.leer():
            return
        fin = D.minutos(self.jornada["filas"][-1][1])
        otra = fin + 45
        self.jornada["filas"].append([f"{x // 60}:{x % 60:02d}" for x in (fin, otra)] + [D.CLASE])
        self.pintar()
        self.pagina.horas_cambiaron()

    def quitar(self, i):
        if len(self.vars) > 1:
            self.jornada["filas"] = [[v.get().strip() for v in f] for k, f in enumerate(self.vars) if k != i]
            self.pintar()
            if not D.error_jornada(self.jornada["filas"]):
                self.pagina.horas_cambiaron()


# ---------------------------------------------------------------------------
class Asignaturas(Pagina):
    titulo = "Asignaturas"
    texto = "Cuántos bloques de 45 minutos por semana lleva cada asignatura en cada grado."

    def construir(self):
        ui.Boton(self.cab, "＋  Asignatura", self.nueva, "primario").pack(side="right")
        self.f = tk.Frame(ui.desplazable(self.cuerpo), bg="white")
        self.f.pack(fill="both", expand=True)
        self.pintar()

    def pintar(self):
        for w in self.f.winfo_children():
            w.destroy()
        self.grados = D.grados(self.d) or [str(g) for g in range(self.d["grados"][0], self.d["grados"][1] + 1)]
        muchos = len(self.grados) > 6  # Para que quepan todos: nombres cortos y casillas más angostas
        self.modos = D.MODOS_CORTOS if muchos else D.MODOS
        self.f.columnconfigure(0, weight=1)
        for c, t in enumerate(["Asignatura", "Duración"] + [f"{g}.º" for g in self.grados]):
            tk.Label(self.f, text=t, bg=CABECERA, fg=tema.GRIS, font=(tema.FUENTE, 9, "bold"), anchor="w" if c < 2 else "center",
                     padx=8, pady=7).grid(row=0, column=c, sticky="ew")
        tk.Label(self.f, bg=CABECERA, pady=7).grid(row=0, column=99, sticky="nsew")
        self.campos = {}
        for i, a in enumerate(self.d["asignaturas"], 1):
            tk.Button(self.f, text=a["corto"] if muchos else a["nombre"] + (f"  ({a['corto']})" if a["corto"] != a["nombre"] else ""), bg="white", fg=tema.TINTA,
                      font=(tema.FUENTE, 10), relief="flat", bd=0, anchor="w", cursor="hand2", activebackground=tema.ELEGIDO,
                      padx=8, command=lambda a=a: self.editar(a)).grid(row=i, column=0, sticky="ew", pady=2)
            modo = ttk.Combobox(self.f, values=list(self.modos.values()), state="readonly", width=13 if muchos else 24)
            modo.set(self.modos[a["modo"]])
            modo.grid(row=i, column=1, padx=(0, 10), pady=3)
            modo.bind("<<ComboboxSelected>>", lambda e, a=a: self._modo(a, e.widget))
            for c, g in enumerate(self.grados, 2):
                n = a["bloques"].get(g, 0)
                v = tk.StringVar(self, str(n) if n else "")
                ent = ui.entrada(self.f, textvariable=v, width=3 if muchos else 4, justify="center", font=(tema.FUENTE, 11), bd=4)
                ent.grid(row=i, column=c, padx=2 if muchos else 3)
                self.campos[a["id"], g] = v, ent
                v.trace_add("write", lambda *_, a=a, g=g: self._bloques(a, g))
                ent.bind("<Down>", lambda e, i=i, g=g: self._ir(i, g))
                ent.bind("<Return>", lambda e, i=i, g=g: self._ir(i, g))
                ent.bind("<Up>", lambda e, i=i, g=g: self._ir(i - 2, g))
            tk.Button(self.f, text="✕", bg="white", fg=tema.GRIS, relief="flat", bd=0, cursor="hand2", activebackground="white",
                      activeforeground=tema.PELIGRO, command=lambda a=a: self.eliminar(a)).grid(row=i, column=99, padx=6)
        n = len(self.d["asignaturas"]) + 1
        ui.etiqueta(self.f, f"Total, de {D.capacidad(self.d)}" + ("" if muchos else " bloques"), font=(tema.FUENTE, 10, "bold")).grid(row=n, column=0, sticky="w", padx=8, pady=8)
        self.totales = {}
        for c, g in enumerate(self.grados, 2):
            self.totales[g] = tk.Label(self.f, bg="white", font=(tema.FUENTE, 11, "bold"))
            self.totales[g].grid(row=n, column=c)
        if len(self.grados) > 1:
            ui.Boton(self.f, f"Copiar {self.grados[0]}.º a todos" if muchos else f"Copiar {self.grados[0]}.º a los demás grados", self.copiar, padx=10, pady=5).grid(row=n, column=1, sticky="w")
        self.sumar()

    def _ir(self, i, g):
        if 0 <= i < len(self.d["asignaturas"]):
            ent = self.campos[self.d["asignaturas"][i]["id"], g][1]
            ent.focus_set()
            ent.select_range(0, tk.END)
        return "break"

    def _bloques(self, a, g):
        v, ent = self.campos[a["id"], g]
        t = v.get().strip()
        bien = not t or t.isdigit() and int(t) <= 60
        ent.config(highlightbackground=tema.BORDE if bien else tema.PELIGRO, highlightcolor=tema.PRIMARIO if bien else tema.PELIGRO)
        if bien:
            a["bloques"][g] = int(t or 0)
            self.app.cambio()
            self.sumar()

    def _modo(self, a, w):
        w.selection_clear()
        a["modo"] = next(k for k, v in self.modos.items() if v == w.get())
        self.app.cambio()

    def sumar(self):
        total = D.capacidad(self.d)
        for g, lbl in self.totales.items():
            n = sum(a["bloques"].get(g, 0) for a in self.d["asignaturas"])
            lbl.config(text=str(n), fg=tema.EXITO if n == total else tema.PELIGRO if n > total else tema.AVISO)

    def copiar(self):
        for a in self.d["asignaturas"]:
            for g in self.grados[1:]:
                a["bloques"][g] = a["bloques"].get(self.grados[0], 0)
        self.app.cambio()
        self.pintar()

    def _pedir(self, titulo, a=None):
        otros = [x for x in self.d["asignaturas"] if x is not a]

        def validar(v):
            if not v["nombre"]:
                return "El nombre es obligatorio."
            if any(ui.normalizar(x["nombre"]) == ui.normalizar(v["nombre"]) for x in otros):
                return "Ya hay una asignatura con ese nombre."
            return "El nombre corto admite hasta 8 letras." if len(v["corto"]) > 8 else None
        return ui.pedir(self, titulo, [("nombre", "Nombre *", "texto", a and a["nombre"], None),
                                       ("corto", "Nombre corto", "texto", a and a["corto"], "El que sale en el horario. Ej. Mate")], validar)

    def nueva(self):
        v = self._pedir("Nueva asignatura")
        if v:
            self.d["asignaturas"].append({"id": D.siguiente_id(self.d["asignaturas"]), "nombre": v["nombre"], "modo": D.PARTIBLE,
                                          "corto": v["corto"] or v["nombre"][:8], "bloques": {}})
            self.app.cambio()
            self.pintar()

    def editar(self, a):
        v = self._pedir("Editar asignatura", a)
        if v:
            a.update(nombre=v["nombre"], corto=v["corto"] or v["nombre"][:8])
            self.app.cambio()
            self.pintar()

    def eliminar(self, a):
        if messagebox.askyesno("Eliminar asignatura", f"Se eliminará «{a['nombre']}» de todos los grados. ¿Desea continuar?", icon="warning"):
            self.d["asignaturas"].remove(a)
            self.app.cambio()
            self.pintar()


# ---------------------------------------------------------------------------
class Docentes(Pagina):
    titulo, texto = "Docentes", "Quiénes dan clase este semestre y a qué horas no pueden."

    def construir(self):
        ui.Boton(self.cab, "＋  Docente", self.nuevo, "primario").pack(side="right")
        ui.Boton(self.cab, "Agregar una lista", self.lista).pack(side="right", padx=8)
        izq = tk.Frame(self.cuerpo, bg="white")
        izq.pack(side="left", fill="both", expand=True)
        self.con_ins = tk.BooleanVar(self, self.d["con_inspectoria"])
        caja = tk.Frame(izq, bg="white")
        caja.pack(side="bottom", fill="x", pady=(8, 0))
        ui.casilla(caja, "Completar con inspectoría las horas que falten", self.con_ins, command=self._inspectoria).pack(anchor="w")
        self.tabla = ui.Tabla(izq, [("nombre", "Docente", 210, "w"), ("carga", "Bloques", 80, "center"), ("no", "No puede", 75, "center")]
                              + [("ins", "Inspectoría", 85, "center")] * self.d["con_inspectoria"],
                              self._elegido, self.editar, "Agregue los docentes de la escuela.", alto=12)
        self.tabla.pack(fill="both", expand=True)
        pie = tk.Frame(izq, bg="white")
        pie.pack(fill="x", pady=(8, 0))
        self.botones = [ui.Boton(pie, "Editar", self.editar), ui.Boton(pie, "Eliminar", self.eliminar, "peligro")]
        for b in self.botones:
            b.pack(side="left", padx=(0, 8))
        self.der = tk.Frame(self.cuerpo, bg="white")
        self.der.pack(side="left", fill="y", padx=(24, 0))
        self.lbl = ui.etiqueta(self.der, "", font=(tema.FUENTE, 11, "bold"))
        self.lbl.pack(fill="x")
        ui.ayuda(self.der, "Clic en las horas en que no puede dar clase. Clic en el día para marcarlo entero.").pack(fill="x", pady=(0, 6))
        self.c = tk.Canvas(self.der, bg="white", highlightthickness=0, width=tema.px(470), height=tema.px(330))
        self.c.pack()
        self.c.bind("<Button-1>", self._clic)
        self.pintar()

    def pintar(self, elegir=None):
        n, ins = D.carga(self.d), D.inspectoria(self.d)
        self.tabla.poner([(x["id"], (x["nombre"], f"{n[x['id']]} de {x['maximo']}", len(x["no"]) or "–")
                           + (ins[x["id"]] or "–",) * self.d["con_inspectoria"], "")
                          for x in sorted(self.d["docentes"], key=lambda x: ui.normalizar(x["nombre"]))])
        if elegir or not self.tabla.id() and self.d["docentes"]:
            self.tabla.elegir(elegir or self.tabla.tree.get_children()[0])

    def _inspectoria(self):
        self.d["con_inspectoria"] = self.con_ins.get()
        self.app.cambio()
        self.app.ir("docentes")

    def actual(self):
        return D.por_id(self.d["docentes"]).get(self.tabla.id())

    def _elegido(self, _):
        if not hasattr(self, "c"):
            return
        x = self.actual()
        for b in self.botones:
            b.config(state="normal" if x else "disabled")
        self.lbl.config(text=f"Horas de {x['nombre']}" if x else "")
        self.c.delete("all")
        if not x:
            return
        filas = max(sum(t) for t in D.tramos(self.d))
        w, h, cab = tema.px(470) // 5, min(tema.px(48), tema.px(300) // max(1, filas)), tema.px(26)
        self._medidas = w, h, cab
        for dia, nombre in enumerate(D.DIAS):
            self.c.create_text(dia * w + w / 2, cab / 2, text=nombre, font=(tema.FUENTE, 9, "bold"), fill=tema.GRIS)
            for b, (ini, _) in enumerate(D.horas(self.d, dia)):
                no = [dia, b] in x["no"]
                self.c.create_rectangle(dia * w + 2, cab + b * h + 2, (dia + 1) * w - 2, cab + (b + 1) * h - 2, width=0,
                                        fill="#fdecea" if no else "#eaf6ee")
                self.c.create_text(dia * w + w / 2, cab + b * h + h / 2, text=f"{ini}" + ("  no" if no else ""), font=(tema.FUENTE, 9),
                                   fill=tema.PELIGRO if no else tema.EXITO)

    def _clic(self, e):
        x = self.actual()
        if not x:
            return
        w, h, cab = self._medidas
        dia, b = int(e.x // w), int((e.y - cab) // h)
        if not 0 <= dia < 5:
            return
        total = len(D.horas(self.d, dia))
        celdas = [[dia, b]] if e.y >= cab and b < total else [[dia, k] for k in range(total)] if e.y < cab else []
        if celdas:
            quitar = all(c in x["no"] for c in celdas)
            x["no"] = sorted([c for c in x["no"] if c not in celdas] + ([] if quitar else celdas))
            self.app.cambio()
            self.pintar()
            self._elegido(None)

    def _repetido(self, nombre, x=None):
        return any(o is not x and ui.normalizar(o["nombre"]) == ui.normalizar(nombre) for o in self.d["docentes"])

    def _pedir(self, titulo, x=None):
        def validar(v):
            if not v["nombre"]:
                return "El nombre es obligatorio."
            if self._repetido(v["nombre"], x):
                return "Ya hay un docente con ese nombre."
            return None if v["maximo"] and 1 <= v["maximo"] <= 60 else "Escriba cuántos bloques puede dar por semana."
        return ui.pedir(self, titulo, [("nombre", "Nombre *", "texto", x and x["nombre"], None),
                                       ("maximo", "Máximo de bloques por semana *", "numero", x["maximo"] if x else D.MAXIMO,
                                        "Solo avisa si se pasa; no lo impide.")], validar)

    def _agregar(self, nombre, maximo=D.MAXIMO):
        x = {"id": D.siguiente_id(self.d["docentes"]), "nombre": nombre, "maximo": int(maximo), "no": []}
        self.d["docentes"].append(x)
        return x["id"]

    def nuevo(self):
        v = self._pedir("Nuevo docente")
        if v:
            i = self._agregar(v["nombre"], v["maximo"])
            self.app.cambio()
            self.pintar(i)

    def lista(self):
        v = ui.pedir(self, "Agregar una lista", [("nombres", "Un docente por línea", "area", "", 12)],
                     lambda v: None if v["nombres"] else "Escriba o pegue al menos un nombre.")
        if v:
            n = 0
            for t in v["nombres"].splitlines():
                t = " ".join(t.split())
                if t and not self._repetido(t):
                    self._agregar(t)
                    n += 1
            self.app.cambio()
            self.pintar()
            ui.avisar(self, f"{n} docentes agregados" if n != 1 else "1 docente agregado")

    def editar(self):
        x = self.actual()
        v = x and self._pedir("Editar docente", x)
        if v:
            x.update(nombre=v["nombre"], maximo=int(v["maximo"]))
            self.app.cambio()
            self.pintar()

    def eliminar(self):
        x = self.actual()
        n = D.carga(self.d)[x["id"]] if x else 0
        if x and messagebox.askyesno("Eliminar docente", f"Se eliminará a {x['nombre']}" + (f" y sus {n} bloques quedarán sin docente" if n else "")
                                     + ". ¿Desea continuar?", icon="warning"):
            self.d["docentes"].remove(x)
            self.app.cambio()
            self.pintar()


# ---------------------------------------------------------------------------
class Cargas(Pagina):
    titulo = "Quién da cada clase"
    texto = "Elija un docente y haga clic en las clases que da. Clic en la sección para darle todo lo que le falta."

    def construir(self):
        izq = tk.Frame(self.cuerpo, bg="white")
        izq.pack(side="left", fill="y")
        self.tabla = ui.Tabla(izq, [("nombre", "Docente", 200, "w"), ("carga", "Bloques", 80, "center")], lambda _: self.dibujar(),
                              vacio="Primero agregue\nlos docentes.", alto=14)
        self.tabla.config(width=tema.px(290))
        self.tabla.pack(fill="y", expand=True)
        self.tabla.tree.tag_configure("pasado", foreground=tema.PELIGRO)
        self.lbl = ui.ayuda(izq, "")
        self.lbl.pack(fill="x", pady=(8, 0))
        self.con_guia = tk.BooleanVar(self, self.d["con_guia"])
        ui.casilla(izq, "Cada sección tiene docente guía", self.con_guia, command=self._con_guia).pack(anchor="w")
        der = tk.Frame(self.cuerpo, bg="white")
        der.pack(side="left", fill="both", expand=True, padx=(18, 0))
        self.cab_c = tk.Canvas(der, bg=CABECERA, highlightthickness=0, height=tema.px(32))
        self.cab_c.grid(row=0, column=0, sticky="ew")
        self.c = tk.Canvas(der, bg="white", highlightthickness=0, cursor="hand2")
        self.c.grid(row=1, column=0, sticky="nsew")
        sb = ttk.Scrollbar(der, orient="vertical", command=self.c.yview)
        self.sx = ttk.Scrollbar(der, orient="horizontal", command=lambda *a: (self.c.xview(*a), self.cab_c.xview(*a)))
        self.c.configure(yscrollcommand=sb.set, xscrollcommand=self.sx.set)
        sb.grid(row=1, column=1, sticky="ns")
        der.rowconfigure(1, weight=1)
        der.columnconfigure(0, weight=1)
        self.f = tkfont.Font(root=self, font=(tema.FUENTE, 9))
        self.fb = tkfont.Font(root=self, font=(tema.FUENTE, 10, "bold"))
        self.c.bind("<Button-1>", self._clic)
        self.c.bind("<Configure>", lambda e: self.dibujar())
        self.c.bind("<MouseWheel>", lambda e: self.c.yview() != (0.0, 1.0) and self.c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.pintar()

    def pintar(self):
        n = D.carga(self.d)
        self.tabla.poner([(x["id"], (x["nombre"], f"{n[x['id']]} de {x['maximo']}"), "pasado" if n[x["id"]] > x["maximo"] else "")
                          for x in sorted(self.d["docentes"], key=lambda x: ui.normalizar(x["nombre"]))])
        if not self.tabla.id() and self.d["docentes"]:
            self.tabla.elegir(self.tabla.tree.get_children()[0])
        faltan = sum(doc is None for _, _, doc in D.pares(self.d))
        self.lbl.config(text=f"Faltan {faltan} clases por asignar" if faltan else "Todas las clases tienen docente" if self.d["da"] else "",
                        fg=tema.AVISO if faltan else tema.EXITO)
        self.dibujar()

    def _corto(self, t, ancho):
        if self.f.measure(t) <= ancho:
            return t
        while t and self.f.measure(t + "…") > ancho:
            t = t[:-1]
        return t.rstrip() + "…"

    def dibujar(self):
        if not hasattr(self, "c"):
            return
        c, cab = self.c, self.cab_c
        c.delete("all")
        cab.delete("all")
        asigs, secs = self.d["asignaturas"], self.d["secciones"]
        if not asigs or not secs:
            return
        self.g0, self.x0 = tema.px(52), tema.px(52) + tema.px(104) * self.d["con_guia"]
        if self.d["con_guia"]:
            cab.create_text((self.g0 + self.x0) / 2, tema.px(16), text="Guía", font=self.fb, fill=tema.GRIS)
        self.h = self.f.metrics("linespace") * 2 + 12
        self.w = max(tema.px(60), (c.winfo_width() - self.x0) / len(asigs))
        nombres, elegido = {x["id"]: x["nombre"] for x in self.d["docentes"]}, self.tabla.id()
        for j, a in enumerate(asigs):
            cab.create_text(self.x0 + j * self.w + self.w / 2, tema.px(16), text=a["corto"], font=self.fb, fill=tema.GRIS)
        for i, s in enumerate(secs):
            y = i * self.h
            c.create_text(tema.px(26), y + self.h / 2, text=s, font=self.fb, fill=tema.TINTA)
            if self.d["con_guia"]:
                doc = self.d["guias"].get(s)
                mio = doc is not None and doc == elegido
                c.create_rectangle(self.g0 + 2, y + 2, self.x0 - 8, y + self.h - 2, width=0, fill=tema.EXITO if mio else "#e6f3ea" if doc else "#fdf3e1")
                c.create_text((self.g0 + self.x0 - 6) / 2, y + self.h / 2, font=self.f, fill="white" if mio else tema.TINTA if doc else "#8a5a0b",
                              text=self._corto(nombres[doc], self.x0 - self.g0 - 20) if doc else "falta")
            for j, a in enumerate(asigs):
                x, n, doc = self.x0 + j * self.w, D.bloques(a, s), self.d["da"].get(f"{s}|{a['id']}")
                mio = doc is not None and doc == elegido
                c.create_rectangle(x + 2, y + 2, x + self.w - 2, y + self.h - 2, width=0, fill="white" if not n else tema.PRIMARIO if mio
                                   else "#e9eef2" if doc else "#fdf3e1")
                if n:
                    color = "white" if mio else tema.TINTA if doc else "#8a5a0b"
                    c.create_text(x + self.w / 2, y + self.h / 2 - self.f.metrics("linespace") / 2, font=self.f, fill=color,
                                  text=self._corto(nombres[doc], self.w - 10) if doc else "falta")
                    c.create_text(x + self.w / 2, y + self.h / 2 + self.f.metrics("linespace") / 2, font=self.f,
                                  fill="white" if mio else tema.GRIS, text=f"{n} bl.")
        total = self.x0 + len(asigs) * self.w
        c.configure(scrollregion=(0, 0, total, len(secs) * self.h))
        cab.configure(scrollregion=(0, 0, total, tema.px(32)))
        if total > c.winfo_width() + 1:  # Ventana angosta: se desplaza de lado
            self.sx.grid(row=2, column=0, sticky="ew")
        else:
            self.sx.grid_remove()
            c.xview_moveto(0)
            cab.xview_moveto(0)

    def _con_guia(self):
        self.d["con_guia"] = self.con_guia.get()
        self.app.cambio()
        self.dibujar()

    def _clic(self, e):
        doc, i = self.tabla.id(), int(self.c.canvasy(e.y) // self.h)
        if not doc or not 0 <= i < len(self.d["secciones"]):
            return
        x = self.c.canvasx(e.x)
        s, j = self.d["secciones"][i], int((x - self.x0) // self.w)
        if self.d["con_guia"] and self.g0 <= x < self.x0:
            deja = D.poner_guia(self.d, s, doc)
            if deja:
                ui.avisar(self, f"Ahora guía {s}; {deja} quedó sin guía")
        elif x < self.x0:
            for a in self.d["asignaturas"]:
                if D.bloques(a, s):
                    self.d["da"].setdefault(f"{s}|{a['id']}", doc)
        elif j < len(self.d["asignaturas"]) and D.bloques(self.d["asignaturas"][j], s):
            k = f"{s}|{self.d['asignaturas'][j]['id']}"
            if self.d["da"].get(k) == doc:
                del self.d["da"][k]
            else:
                self.d["da"][k] = doc
        else:
            return
        self.app.cambio()
        self.pintar()
