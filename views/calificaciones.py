"""
Pestaña Calificaciones: la hoja de notas del grupo.

Los nombres, los títulos, los totales y los promedios quedan fijos; solo se desplazan las notas. Cada nota se
guarda al salir de su celda. Una evaluación con al menos una nota se considera aplicada, y lo que falte en ella
se marca como pendiente.
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

import database
from cuaderno import generador, notas
from views import tema, ui
from views.cuaderno_view import _BaseGrupoTab
from views.instrumento_view import Calificar, pedir_criterios
from views.permisos import tiene_permiso, verificar_permiso
from views.ui import numero, pedir

CABECERA, BANDA, LINEA = "#eef1f4", "#e1e7ec", "#e6ebef"
FALTA = "#fdf3e1"
AYUDA = "Clic: escribir la nota.  Clic derecho: reforzamiento.  Enter baja, Tab avanza, Ctrl+V pega una columna de Excel."


class CalificacionesTab(_BaseGrupoTab):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, usuario_id)
        self._edita = tiene_permiso(usuario_id, "grupos", "editar")
        self.unidades, self.evaluaciones, self.estudiantes, self.notas, self.instrumentos = [], [], [], {}, {}
        self.pesos, self.reforzamientos, self.ausencias = None, {}, {}
        self._x = []             # [(id_unidad, id_evaluacion o None, x, ancho)]
        self._editor = self._celda = None
        self._f = tkfont.Font(root=self, font=(tema.FUENTE, 10))
        self._fb = tkfont.Font(root=self, font=(tema.FUENTE, 10, "bold"))
        self._fp = tkfont.Font(root=self, font=(tema.FUENTE, 9))
        linea = self._f.metrics("linespace")
        self.alto, self.alto_banda, self.linea = linea + 12, linea + 11, linea
        self.alto_ev = linea * 2 + 22
        self.grupo.pack_configure(expand=True, fill="x")
        self.lbl_estado.pack_forget()
        if self._edita:
            barra = self.grupo.master
            ui.Boton(barra, "＋  Evaluación", self.nueva_evaluacion, "primario").pack(side="right", padx=(8, 0))
            ui.Boton(barra, "＋  Unidad", self.nueva_unidad).pack(side="right", padx=(16, 0))

        self.resumen = tk.Frame(self.contenido, bg="white")
        self.resumen.pack(fill="x", padx=16, pady=(0, 10))
        pie = tk.Frame(self.contenido, bg="white", padx=16)
        pie.pack(side="bottom", fill="x", pady=(6, 10))
        self.lbl_rojo = tk.Label(pie, bg="white", fg=tema.PELIGRO, font=(tema.FUENTE, 9))
        self.lbl_rojo.pack(side="right", padx=(12, 0))
        self.lbl_ayuda = tk.Label(pie, bg="white", anchor="w", font=(tema.FUENTE, 9))
        self.lbl_ayuda.pack(side="left", fill="x")
        self.hoja = tk.Frame(self.contenido, bg="white")
        self.hoja.pack(expand=True, fill="both", padx=16)
        self._construir_hoja()
        self.vacio = tk.Frame(self.contenido, bg="white")
        self._decir()
        self.refrescar()

    # --- construcción ---
    def _construir_hoja(self):
        """Nueve lienzos: (títulos, notas, promedios) × (nombres, evaluaciones, totales)."""
        self.ancho_total = tema.px(200)
        self.c = {}
        for f, zona in enumerate(("tit", "cue", "pie")):
            for k, col in enumerate(("nom", "ev", "tot")):
                c = tk.Canvas(self.hoja, bg="white" if zona == "cue" else CABECERA, highlightthickness=0, width=10, height=10)
                c.grid(row=f, column=k, sticky="nsew")
                self.c[zona, col] = c
                for ev, paso in (("<MouseWheel>", None), ("<Button-4>", -1), ("<Button-5>", 1)):
                    c.bind(ev, lambda e, p=paso: self._rueda(p or (-1 if e.delta > 0 else 1)))
                    c.bind(ev.replace("<", "<Shift-"), lambda e, p=paso: self._rueda(p or (-1 if e.delta > 0 else 1), "x"))
        for col in ("nom", "ev", "tot"):
            self.c["pie", col].config(height=self.alto)
        self.hoja.rowconfigure(1, weight=1)
        self.hoja.columnconfigure(1, weight=1)
        self.sy = ttk.Scrollbar(self.hoja, orient="vertical", command=self._mover_y)
        self.sy.grid(row=1, column=3, sticky="ns")
        self.sx = ttk.Scrollbar(self.hoja, orient="horizontal", command=self._mover_x)
        self.sx.grid(row=3, column=1, sticky="ew")
        self.c["cue", "ev"].configure(yscrollcommand=self.sy.set, xscrollcommand=self.sx.set)
        self.c["cue", "ev"].bind("<Configure>", lambda e: self._pintar())
        self.c["cue", "ev"].bind("<Button-1>", self._clic)
        self.c["cue", "ev"].bind("<Button-3>", self._clic_derecho)
        self.c["cue", "nom"].bind("<Button-1>", self._clic)
        self.c["tit", "ev"].bind("<Button-1>", self._clic_titulo)
        self.c["tit", "ev"].config(cursor="hand2" if self._edita else "")
        self.c["cue", "ev"].config(cursor="xterm" if self._edita else "")

    def _mover_y(self, *a):
        for col in ("nom", "ev", "tot"):
            self.c["cue", col].yview(*a)

    def _mover_x(self, *a):
        for zona in ("tit", "cue", "pie"):
            self.c[zona, "ev"].xview(*a)

    def _rueda(self, paso, eje="y"):
        vista = getattr(self.c["cue", "ev"], eje + "view")()
        if vista != (0.0, 1.0):
            (self._mover_y if eje == "y" else self._mover_x)("scroll", paso * 2, "units")

    # --- datos ---
    def cargar(self):
        self._cerrar_editor()
        id_g = self.id_grupo()
        self.unidades = database.obtener_unidades(id_g) if id_g else []
        self.evaluaciones = database.obtener_evaluaciones(id_g) if id_g else []
        self.estudiantes = [(r[1], f"{r[4]}, {r[3]}", bool(r[7])) for r in database.obtener_estudiantes_de_grupo(id_g)] \
            if id_g else []
        self.notas = database.obtener_calificaciones(id_g) if id_g else {}
        self.instrumentos = database.obtener_instrumentos(id_g) if id_g else {}
        self.reforzamientos = {k: v for k, v in database.obtener_reforzamientos(id_g).items() if k in self.notas} if id_g else {}
        self.ausencias = {e: a / n for e, (a, n) in database.obtener_ausencias(id_g).items()
                          if notas.demasiadas_ausencias(a, n)} if id_g else {}
        cuaderno = database.obtener_cuaderno(id_g) if id_g else None
        self.nota_minima = (cuaderno or {}).get("nota_minima")
        if self.nota_minima is None:
            self.nota_minima = 60
        # {id_unidad: porcentaje}, o None si las evaluaciones del curso suman 100 puntos
        self.pesos = database.obtener_pesos(id_g) if (cuaderno or {}).get("con_ponderacion") else None
        self._decir()
        avisos = [f"En rojo: menos del {self.nota_minima:g} %"] if self.notas else ["En rojo:"]
        if any(a and i in self.ausencias for i, _, a in self.estudiantes):
            avisos.append(("o " if self.notas else "") + f"{notas.LIMITE_AUSENCIAS * 100:.0f} % de ausencias")
        self.lbl_rojo.config(text=" ".join(avisos) if self.notas or len(avisos) > 1 else "")
        self._analizar()
        self._mostrar_vacio(id_g)
        self._pintar()

    def _analizar(self):
        datos = ([(e[0], e[4]) for e in self.evaluaciones], [(i, a) for i, _, a in self.estudiantes],
                 self.notas, self.nota_minima)
        self.r = notas.analizar(*datos) if self.pesos is None else notas.analizar_con_pesos(*datos, {
            u: (p, [e[0] for e in self.evaluaciones if e[1] == u]) for u, p in self.pesos.items()})
        self._pintar_resumen()

    def _mostrar_vacio(self, id_g):
        for w in self.vacio.winfo_children():
            w.destroy()
        self.vacio.place_forget()
        if not id_g:
            titulo, texto = "No hay grupos activos", "Cree uno en la pestaña Grupos."
        elif not self.unidades:
            titulo, texto = "Este grupo todavía no tiene evaluaciones", \
                "Las evaluaciones se agrupan por unidad y en total deben sumar 100 puntos." if self.pesos is None else \
                "Las evaluaciones de cada unidad deben sumar 100 puntos."
        elif not self.estudiantes:
            titulo, texto = "Este grupo no tiene estudiantes", "Inscríbalos en la pestaña Inscripciones."
        else:
            return
        tk.Label(self.vacio, text=titulo, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 14, "bold")).pack(pady=(tema.px(90) if not self.unidades else 0, 6))
        tk.Label(self.vacio, text=texto, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 10)).pack()
        if id_g and not self.unidades:
            if self._edita:
                ui.Boton(self.vacio, "Crear la primera unidad", self.nueva_unidad, "primario").pack(pady=16)
            self.vacio.place(relx=0, rely=0, relwidth=1, relheight=1)
            self.vacio.lift()
        else:
            self.vacio.place(relx=.5, rely=.55, anchor="center")
            self.vacio.lift()

    # --- resumen ---
    def _pintar_resumen(self):
        for w in self.resumen.winfo_children():
            w.destroy()
        r = self.r
        if not self.evaluaciones:
            return
        ok = abs(r["total"] - 100) < 0.01
        n, pend = len(self.evaluaciones), len(r["pendientes"])
        datos = [("Puntos del curso", f"{r['total']:g} de 100", "Completos" if ok else
                  f"Faltan {100 - r['total']:g} por asignar" if r["total"] < 100 else f"Sobran {r['total'] - 100:g}",
                  tema.EXITO if ok else tema.AVISO),
                 ("Ya evaluado", f"{r['aplicados']:g} puntos", f"{r['n_aplicadas']} de {n} "
                  + ("evaluación" if n == 1 else "evaluaciones"), tema.TINTA)]
        if self.pesos is not None:
            listos = notas.pesos_completos(self.pesos.values())
            datos = [("Porcentajes", "Completos" if listos else "Faltan",
                      "Ir a los porcentajes  →" if self._edita else "de las unidades", tema.EXITO if listos else tema.AVISO),
                     ("Ya evaluado", f"{round(r['aplicados'], 1):g} %", datos[1][2], tema.TINTA)]
        if r["evaluados"]:
            datos += [("Promedio del grupo", f"{r['promedio'] * 100:.0f} %", "de lo ya calificado", tema.TINTA),
                      ("Aprueban" if r["completo"] and not pend else "Van aprobando", f"{r['aprueban']} de {r['evaluados']}",
                       f"Se aprueba con {self.nota_minima:g}",
                       tema.EXITO if r["aprueban"] >= .8 * r["evaluados"] else tema.AVISO),
                      ("Notas pendientes", str(pend), "Ir a la siguiente  →" if pend and self._edita else
                       "Todo al día" if not pend else "", tema.AVISO if pend else tema.EXITO)]
        for i, (titulo, valor, nota, color) in enumerate(datos):
            self.resumen.columnconfigure(i, weight=1, uniform="r")
            f = tk.Frame(self.resumen, bg="#f7f9fa", padx=14, pady=8)
            f.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            ir = nota.startswith("Ir")
            partes = [f] + [tk.Label(f, text=t, bg="#f7f9fa", fg=c, font=letra, anchor="w") for t, c, letra in (
                (titulo, tema.GRIS, (tema.FUENTE, 9)), (valor, color, (tema.FUENTE, 15, "bold")),
                (nota, tema.PRIMARIO if ir else tema.GRIS, (tema.FUENTE, 9, "bold" if ir else "normal")))]
            for w in partes[1:]:
                w.pack(fill="x")
            if ir:
                for w in partes:
                    w.config(cursor="hand2")
                    w.bind("<Button-1>", lambda e, f=self.cambiar_pesos if titulo == "Porcentajes" else
                           self.ir_a_pendiente: f())
        for i in range(len(datos), 5):
            self.resumen.columnconfigure(i, weight=0, uniform="")

    # --- dibujo ---
    def _corto(self, texto, ancho, fuente):
        if fuente.measure(texto) <= ancho:
            return texto
        while texto and fuente.measure(texto + "…") > ancho:
            texto = texto[:-1]
        return texto.rstrip() + "…"

    def _dos_lineas(self, texto, ancho):
        """El nombre de la evaluación en una o dos líneas; lo que no quepa se corta."""
        palabras, primera = texto.split(), ""
        while palabras and self._fb.measure(f"{primera} {palabras[0]}") <= ancho:
            primera = f"{primera} {palabras.pop(0)}".strip()
        if not primera:
            return [self._corto(texto, ancho, self._fb)]
        return [primera] + ([self._corto(" ".join(palabras), ancho, self._fb)] if palabras else [])

    def _columnas(self):
        """Reparte el ancho disponible; si no alcanza, cada columna conserva su mínimo y se desplaza."""
        cols = []
        for u in self.unidades:
            evs = [e for e in self.evaluaciones if e[1] == u[0]]
            cols += [(u[0], e[0]) for e in evs] or [(u[0], None)]
        disponible = self.c["cue", "ev"].winfo_width()
        ancho = max(tema.px(124), disponible / len(cols)) if cols else 0
        self._x = [(u, e, round(i * ancho), round((i + 1) * ancho) - round(i * ancho)) for i, (u, e) in enumerate(cols)]
        return max(disponible, round(ancho * len(cols)))

    def _pintar(self):
        nombres = [n + ("" if a else "  (retirado)") for _, n, a in self.estudiantes]
        self.ancho_nom = min(tema.px(300), max([self._f.measure(n) for n in nombres] + [tema.px(190)]) + 58
                             + (self._fp.measure("100 % aus.") if self.ausencias else 0))
        for zona in ("tit", "cue", "pie"):
            self.c[zona, "nom"].config(width=self.ancho_nom)
            self.c[zona, "tot"].config(width=self.ancho_total)
        ancho = self._columnas()
        self._titulos = {e[0]: self._dos_lineas(e[3], w - 16) for e in self.evaluaciones
                         for _, ev, _, w in self._x if ev == e[0]}
        self.alto_ev = self.linea * (1 + max([len(t) for t in self._titulos.values()] + [1])) + 22
        for col in ("nom", "ev", "tot"):
            self.c["tit", col].config(height=self.alto_banda + self.alto_ev)
        alto = len(self.estudiantes) * self.alto
        for (zona, col), c in self.c.items():
            c.delete("d")
            c.configure(scrollregion=(0, 0, ancho if col == "ev" else 1, alto if zona == "cue" else 1))
        # Las barras solo aparecen si hacen falta
        for barra, falta in ((self.sy, alto > self.c["cue", "ev"].winfo_height()),
                             (self.sx, ancho > self.c["cue", "ev"].winfo_width() + 1)):
            (barra.grid if falta else barra.grid_remove)()
        if alto <= self.c["cue", "ev"].winfo_height():
            self._mover_y("moveto", 0)
        self._pintar_titulos()
        self._pintar_notas(ancho)
        self._pintar_pie()

    def _pintar_titulos(self):
        nom, ev, tot = (self.c["tit", k] for k in ("nom", "ev", "tot"))
        b, h = self.alto_banda, self.alto_banda + self.alto_ev
        nom.create_text(46, h - 12, text="Estudiante", anchor="sw", font=self._fb, fill=tema.GRIS, tags="d")
        tot.create_text(16, h - 12, text="Total", anchor="sw", font=self._fb, fill=tema.GRIS, tags="d")
        tot.create_text(self.ancho_total - 12, h - 12, text=f"de {round(self.r['aplicados'], 1):g}" if self.r["aplicados"] else "",
                        anchor="se", font=self._fp, fill=tema.GRIS, tags="d")
        for id_u, num, nombre in self.unidades:
            mias = [c for c in self._x if c[0] == id_u]
            x0, x1 = mias[0][2], mias[-1][2] + mias[-1][3]
            puntos = sum(e[4] for e in self.evaluaciones if e[1] == id_u)
            ev.create_rectangle(x0 + 1, 0, x1 - 1, b, fill=BANDA, width=0, tags="d")
            derecha = f"{puntos:g} pts" + (f" · vale {self.pesos[id_u]:g} %" if self.pesos and self.pesos[id_u] else "") + ("  ▾" if self._edita else "")
            if x1 - x0 < tema.px(200):
                derecha = " ".join(([f"{self.pesos[id_u]:g} %"] if self.pesos and self.pesos[id_u] else [])
                                   + (["▾"] if self._edita else []))
            ev.create_text(x1 - 10, b / 2, text=derecha, anchor="e", font=self._fp, fill=tema.GRIS, tags="d")
            ev.create_text(x0 + 11, b / 2, anchor="w", font=self._fb, fill=tema.TINTA, tags="d", text=self._corto(
                f"{generador.romano(num)}. {nombre}", x1 - x0 - 30 - self._fp.measure(derecha), self._fb))
        por_id = {e[0]: e for e in self.evaluaciones}
        for _, id_ev, x, w in self._x:
            medio = x + w / 2
            if id_ev is None:
                ev.create_text(medio, b + self.alto_ev / 2, text="＋ Evaluación" if self._edita else "Sin evaluaciones",
                               font=self._fp, fill=tema.PRIMARIO if self._edita else tema.GRIS, tags="d")
                continue
            e, col = por_id[id_ev], self.r["columnas"][id_ev]
            if self._celda and self._celda[1] == id_ev:
                ev.create_rectangle(x + 1, b, x + w - 1, h, fill=tema.ELEGIDO, width=0, tags="d")
            ev.create_text(medio, b + 8, anchor="n", font=self._fb, fill=tema.TINTA, tags="d", justify="center",
                           text="\n".join(self._titulos[id_ev]))
            estado = f"{col['puestas']}/{col['activos']}" if col["aplicada"] else "sin notas"
            ev.create_text(medio, h - 9, anchor="s", font=self._fp, fill=tema.GRIS, tags="d",
                           text=self._corto(("☑ " if id_ev in self.instrumentos else "") + f"{e[4]:g} pts · {estado}" + ("  ▾" if self._edita else ""), w - 8, self._fp))
            if col["aplicada"] and col["activos"]:  # Avance: cuántos ya tienen nota
                completa = col["puestas"] == col["activos"]
                ev.create_rectangle(x + 1, h - 3, x + w - 1, h, fill="#d5dbe1", width=0, tags="d")
                ev.create_rectangle(x + 1, h - 3, x + 1 + (w - 2) * col["puestas"] / col["activos"], h, width=0, tags="d",
                                    fill=tema.EXITO if completa else tema.AVISO)

    def _pintar_notas(self, ancho):
        nom, ev, tot = (self.c["cue", k] for k in ("nom", "ev", "tot"))
        pendientes = set(self.r["pendientes"])
        puntos = {e[0]: e[4] for e in self.evaluaciones}
        for i, (id_est, nombre, activo) in enumerate(self.estudiantes):
            y, m = i * self.alto, i * self.alto + self.alto / 2
            foco = self._celda and self._celda[0] == id_est
            fondo = tema.ELEGIDO if foco else "white" if activo else "#f4f5f6"
            tinta = tema.TINTA if activo else "#7b8790"
            for c, w in ((nom, self.ancho_nom), (ev, ancho), (tot, self.ancho_total)):
                c.create_rectangle(0, y, w, y + self.alto, fill=fondo, width=0, tags="d")
                c.create_line(0, y + self.alto - 1, w, y + self.alto - 1, fill=LINEA, tags="d")
            nom.create_text(28, m, text=str(i + 1), anchor="e", font=self._fp, fill="#7b8790", tags="d")
            falta = f"{self.ausencias[id_est] * 100:.0f} % aus." if activo and id_est in self.ausencias else ""
            if falta:
                nom.create_text(self.ancho_nom - 8, m, text=falta, anchor="e", font=self._fp, fill=tema.PELIGRO, tags="d")
            nom.create_text(46, m, anchor="w", font=self._fb if foco else self._f, fill=tinta, tags="d", text=self._corto(
                nombre + ("" if activo else "  (retirado)"), self.ancho_nom - 52 - (self._fp.measure(falta) + 10 if falta else 0),
                self._fb if foco else self._f))
            for _, id_ev, x, w in self._x:
                if id_ev is None:
                    continue
                nota = self.notas.get((id_ev, id_est))
                if nota is not None:
                    baja = activo and nota / puntos[id_ev] * 100 < self.nota_minima - 1e-9
                    ev.create_text(x + w / 2, m, text=f"{nota:g}", font=self._fb if baja else self._f,
                                   fill=tema.PELIGRO if baja else tinta, tags="d")
                    if (id_ev, id_est) in self.reforzamientos:  # La nota que tenía antes del reforzamiento
                        ev.create_text(x + w - 8, m, text=f"antes {self.reforzamientos[id_ev, id_est][-1]:g}", anchor="e",
                                       font=self._fp, fill=tema.GRIS, tags="d")
                elif (id_ev, id_est) in pendientes:
                    ev.create_rectangle(x + 5, y + 4, x + w - 5, y + self.alto - 5, fill=FALTA, width=0, tags="d")
                    ev.create_text(x + w / 2, m, text="falta", font=self._fp, fill="#8a5a0b", tags="d")
            self._pintar_total(tot, id_est, y, tinta)
        ev.tag_raise("editor")

    def _estado(self, id_est):
        """(texto, color) de la situación del estudiante."""
        f = self.r["filas"][id_est]
        if not f["activo"]:
            return "Retirado", "#7b8790"
        if f["obtenido"] is None and not f["faltan"]:
            return "", tema.GRIS
        if f["faltan"]:
            return "Falta 1 nota" if f["faltan"] == 1 else f"Faltan {f['faltan']}", tema.AVISO
        # Con porcentajes, una unidad reprobada impide aprobar: se dice cuál
        bajas = ", ".join(generador.romano(n) for i, n, _ in self.unidades if i in f.get("bajas", ()))
        por = f" ({bajas})" if bajas else ""
        if self.r["completo"]:
            return ("Aprueba", tema.EXITO) if f["aprueba"] else ("No aprueba" + por, tema.PELIGRO)
        return ("Va bien", tema.EXITO) if f["aprueba"] else ("En riesgo" + por, tema.PELIGRO)

    def _pintar_total(self, c, id_est, y, tinta):
        f, (texto, color) = self.r["filas"][id_est], self._estado(id_est)
        m = y + self.alto / 2
        if f["obtenido"] is not None:
            c.create_text(tema.px(54), m, text=f"{round(f['obtenido'], 2):g}", anchor="e", font=self._fb, fill=tinta, tags="d")
        c.create_text(self.ancho_total - 12, m, text=texto, anchor="e", font=self._fp, fill=color, tags="d")

    def _pintar_pie(self):
        nom, ev, tot = (self.c["pie", k] for k in ("nom", "ev", "tot"))
        m = self.alto / 2
        if not self.r["evaluados"]:
            return
        nom.create_text(46, m, text="Promedio", anchor="w", font=self._fb, fill=tema.GRIS, tags="d")
        for _, id_ev, x, w in self._x:
            p = self.r["columnas"][id_ev]["promedio"] if id_ev else None
            if p is not None:
                ev.create_text(x + w / 2, m, text=f"{round(p, 1):g}", font=self._fb, fill=tema.GRIS, tags="d")
        tot.create_text(tema.px(54), m, text=f"{round(self.r['promedio'] * self.r['aplicados'], 1):g}", anchor="e",
                        font=self._fb, fill=tema.GRIS, tags="d")

    def _decir(self, texto=None, color=tema.GRIS):
        self.lbl_ayuda.config(text=texto or (AYUDA if self._edita else "Su rol solo permite consultar las notas."), fg=color)

    # --- escribir notas ---
    def _clic(self, e):
        c = self.c["cue", "ev"]
        i, x = int(c.canvasy(e.y) // self.alto), c.canvasx(e.x) if e.widget is c else 0
        if 0 <= i < len(self.estudiantes):
            id_ev = next((ev for _, ev, x0, w in self._x if x0 <= x < x0 + w), None)
            if id_ev:
                self.editar(self.estudiantes[i][0], id_ev)

    def _clic_derecho(self, e):
        c = self.c["cue", "ev"]
        i, x = int(c.canvasy(e.y) // self.alto), c.canvasx(e.x)
        id_ev = next((ev for _, ev, x0, w in self._x if x0 <= x < x0 + w), None)
        if not (self._edita and id_ev and 0 <= i < len(self.estudiantes)) or not self.guardar_celda():
            return
        id_est = self.estudiantes[i][0]
        menu = self._menu()
        self._opciones_reforzamiento(menu, id_ev, id_est)
        if menu.index("end") is not None:
            menu.tk_popup(e.x_root, e.y_root)
        else:
            self._decir("El reforzamiento se registra cuando el estudiante ya tiene una nota en esa evaluación.")

    def _opciones_reforzamiento(self, menu, id_ev, id_est):
        clave = id_ev, id_est
        if clave in self.notas:
            menu.add_command(label="Registrar reforzamiento…", command=lambda: self.reforzar(id_ev, id_est))
        if clave in self.reforzamientos:
            menu.add_command(label="Quitar el último reforzamiento", command=lambda: self.quitar_reforzamiento(id_ev, id_est))

    # --- reforzamiento ---
    def reforzar(self, id_ev, id_est=None):
        """La nota del reforzamiento reemplaza a la anterior, que se conserva."""
        if not self.guardar_celda() or not self._puede_editar():
            return
        ev = self._evaluacion(id_ev)
        con_nota = [(i, n) for i, n, a in self.estudiantes if (id_ev, i) in self.notas and (a or i == id_est)]
        if not con_nota:
            messagebox.showinfo("Reforzamiento", "Primero escriba las notas de esta evaluación.")
            return
        con_nota.sort(key=lambda e: self.notas[id_ev, e[0]])  # Quienes más lo necesitan, primero
        textos = {f"{n}  ·  tiene {self.notas[id_ev, i]:g}": i for i, n in con_nota}
        elegido = next((t for t, i in textos.items() if i == id_est), next(iter(textos)))
        por_criterios = id_ev in self.instrumentos

        def validar(d):
            if d["est"] not in textos:
                return "Elija un estudiante de la lista."
            if not por_criterios and (d["nota"] is None or not 0 <= d["nota"] <= ev[4]):
                return f"Escriba una nota de 0 a {ev[4]:g}."
            return None
        campos = [("est", "Estudiante *", "combo", elegido, list(textos))]
        if not por_criterios:
            campos.append(("nota", "Nota del reforzamiento *", "numero", None, f"Sobre {ev[4]:g} puntos, como la primera vez."))
        if not (por_criterios and id_est):
            d = pedir(self, f"Reforzamiento de {ev[3]}", campos, validar=validar)
            if not d:
                return
            id_est = textos[d["est"]]
        if por_criterios:
            self.calificar_por_criterios(id_ev, id_est, reforzar=True)
            return
        database.guardar_reforzamiento(id_ev, id_est, self.notas[id_ev, id_est], d["nota"])
        self.cargar()
        ui.avisar(self, "Reforzamiento guardado")

    def quitar_reforzamiento(self, id_ev, id_est):
        if not self._puede_editar():
            return
        nota, a_mano = self.reforzamientos[id_ev, id_est][-1], id_ev not in self.instrumentos
        if messagebox.askyesno("Quitar reforzamiento", f"Vuelve la nota anterior: {nota:g}." if a_mano else
                               f"Se olvida la nota anterior ({nota:g}). La actual sigue saliendo de los criterios."):
            database.quitar_reforzamiento(id_ev, id_est, a_mano)
            self.cargar()

    def editar(self, id_est, id_ev):
        """Abre la celda para escribir. Antes guarda la que estuviera abierta."""
        if not self.guardar_celda():
            return
        if id_ev in self.instrumentos:  # Su nota se calcula: no se escribe en la celda
            self.calificar_por_criterios(id_ev, id_est)
            return
        if not self._edita:
            return
        self._celda = id_est, id_ev
        c = self.c["cue", "ev"]
        self._pintar()
        i = next(k for k, e in enumerate(self.estudiantes) if e[0] == id_est)
        x, w = next((x, w) for _, ev, x, w in self._x if ev == id_ev)
        self._mostrar_celda(i, x, w)
        nota = self.notas.get((id_ev, id_est))
        ed = self._editor = tk.Entry(c, justify="center", font=(tema.FUENTE, 11), relief="flat", bg="white", fg=tema.TINTA,
                                     highlightthickness=2, highlightcolor=tema.PRIMARIO, highlightbackground=tema.PRIMARIO)
        ed.insert(0, "" if nota is None else f"{nota:g}")
        ed.select_range(0, tk.END)
        ed.icursor(tk.END)
        c.create_window(x + 3, i * self.alto + 1, window=ed, anchor="nw", width=w - 6, height=self.alto - 3, tags="editor")
        ev = self._evaluacion(id_ev)
        self._decir(f"{self.estudiantes[i][1]}  ·  {ev[3]}, sobre {ev[4]:g} puntos.  Vacía borra la nota.  Esc cancela.")
        for tecla, dx, dy in (("<Return>", 0, 1), ("<KP_Enter>", 0, 1), ("<Down>", 0, 1), ("<Up>", 0, -1),
                              ("<Tab>", 1, 0), ("<Shift-Tab>", -1, 0), ("<ISO_Left_Tab>", -1, 0)):
            try:
                ed.bind(tecla, lambda e, a=dx, b=dy: self.mover(a, b))
            except tk.TclError:  # ISO_Left_Tab solo existe en Linux
                pass
        ed.bind("<Escape>", lambda e: self._cancelar())
        ed.bind("<KeyRelease>", lambda e: self._revisar())
        ed.bind("<<Paste>>", lambda e: self._pegar_en_celda())
        ed.bind("<FocusOut>", lambda e: self._perdio_foco(ed))
        for rueda, paso in (("<MouseWheel>", None), ("<Button-4>", -1), ("<Button-5>", 1)):
            ed.bind(rueda, lambda e, p=paso: self._rueda(p or (-1 if e.delta > 0 else 1)))
        ed.focus_set()

    def _mostrar_celda(self, i, x, w):
        """Desplaza la hoja lo justo para que la celda quede a la vista."""
        c = self.c["cue", "ev"]
        for eje, desde, tam, total, visible in (
                ("y", i * self.alto, self.alto, len(self.estudiantes) * self.alto, c.winfo_height()),
                ("x", x, w, self._x[-1][2] + self._x[-1][3], c.winfo_width())):
            if total <= visible or visible <= 1:
                continue
            ini = (c.canvasy if eje == "y" else c.canvasx)(0)
            nuevo = desde if desde < ini else desde + tam - visible if desde + tam > ini + visible else None
            if nuevo is not None:
                (self._mover_y if eje == "y" else self._mover_x)("moveto", max(0, nuevo) / total)

    def _evaluacion(self, id_ev):
        return next(e for e in self.evaluaciones if e[0] == id_ev)

    def _leer(self):
        """(nota, None) o (None, motivo por el que no sirve)."""
        texto, maximo = self._editor.get().strip(), self._evaluacion(self._celda[1])[4]
        try:
            nota = numero(texto)
        except ValueError:
            return None, f"«{texto}» no es un número."
        if nota is not None and not 0 <= nota <= maximo:
            return None, f"{texto} no es válida: esta evaluación vale {maximo:g} puntos."
        return nota, None

    def _revisar(self):
        if self._editor:
            color = tema.PELIGRO if self._leer()[1] else tema.PRIMARIO
            self._editor.config(highlightcolor=color, highlightbackground=color)

    def guardar_celda(self):
        """Guarda la celda abierta y la cierra. False si la nota no sirve: queda abierta para corregirla."""
        if not self._editor:
            return True
        (id_est, id_ev), (nota, error) = self._celda, self._leer()
        if not error and nota != self.notas.get((id_ev, id_est)) and \
                not database.guardar_calificacion(id_ev, id_est, nota):
            error = "No se pudo guardar la nota."
        if error:
            self._revisar()
            self._decir("⚠  " + error, tema.PELIGRO)
            self._editor.focus_set()
            return False
        if nota is None:
            self.notas.pop((id_ev, id_est), None)
        else:
            self.notas[id_ev, id_est] = nota
        self._cerrar_editor()
        self._decir()
        self._analizar()
        self._pintar()
        return True

    def _perdio_foco(self, ed):
        """Al salir de la celda se guarda. Con otra ventana del sistema delante, la celda sigue abierta."""
        def despues():
            if ed is self._editor and ed.winfo_exists() and self.focus_displayof() not in (None, ed):
                self.guardar_celda()
        self.after_idle(despues)

    def _cerrar_editor(self):
        editor, self._editor, self._celda = self._editor, None, None
        if editor:
            editor.destroy()
            self.c["cue", "ev"].delete("editor")

    def _cancelar(self):
        self._cerrar_editor()
        self._decir()
        self._pintar()

    def mover(self, dx, dy):
        """Guarda y pasa a la celda vecina."""
        if not self._editor:
            return "break"
        id_est, id_ev = self._celda
        if self.guardar_celda():
            ests, evs = [e[0] for e in self.estudiantes], [e for _, e, *_ in self._x if e and e not in self.instrumentos]
            i, j = ests.index(id_est) + dy, evs.index(id_ev) + dx
            if j in (-1, len(evs)):  # Tab al final de la fila sigue en la siguiente
                i, j = i + dx, 0 if dx > 0 else len(evs) - 1
            if 0 <= i < len(ests):
                self.editar(ests[i], evs[j])
        return "break"

    def ir_a_pendiente(self):
        """Abre la siguiente celda sin nota, a partir de la que esté abierta."""
        celda = self._celda
        if not self.guardar_celda() or not self.r["pendientes"]:
            return
        ests, evs = [e[0] for e in self.estudiantes], [e[0] for e in self.evaluaciones]
        orden = sorted((evs.index(ev), ests.index(est)) for ev, est in self.r["pendientes"])
        actual = (evs.index(celda[1]), ests.index(celda[0])) if celda else (-1, -1)
        j, i = next((p for p in orden if p > actual), orden[0])
        self.editar(ests[i], evs[j])

    def puede_salir(self):
        """Guarda la nota que se esté escribiendo. Si no sirve, pregunta si se descarta."""
        if self.guardar_celda():
            return True
        if not messagebox.askyesno("Nota sin guardar", f"«{self._editor.get().strip()}» no es una nota válida y no se "
                                   "guardará.\n\n¿Desea salir de todos modos?", icon="warning"):
            return False
        self._cancelar()
        return True

    # --- pegar desde Excel ---
    def _pegar_en_celda(self):
        try:
            texto = self.clipboard_get()
        except tk.TclError:
            return "break"
        if "\n" not in texto.strip() and "\t" not in texto.strip():
            return None  # Una sola nota: se pega como texto
        self.pegar(texto, *self._celda)
        return "break"

    def pegar(self, texto, id_est, id_ev):
        """Pone una columna de notas a partir del estudiante indicado, previa confirmación."""
        ev = self._evaluacion(id_ev)
        try:
            columna = notas.leer_columna(texto, ev[4])
        except ValueError as e:
            messagebox.showerror("No se pegaron las notas", str(e))
            return
        i = next(k for k, e in enumerate(self.estudiantes) if e[0] == id_est)
        destino = self.estudiantes[i:i + len(columna)]
        if len(destino) < len(columna):
            messagebox.showerror("No se pegaron las notas", f"Copió {len(columna)} filas, pero desde {destino[0][1]} "
                                 f"solo hay {len(destino)} en la lista.")
            return
        pares = [(e, n) for e, n in zip(destino, columna) if n is not None]
        reemplaza = sum(1 for e, n in pares if self.notas.get((id_ev, e[0]), n) != n)
        retirados = sum(1 for e, _ in pares if not e[2])
        texto = (f"{len(pares)} notas en «{ev[3]}»:\n\n   {pares[0][0][1]}:  {pares[0][1]:g}\n   …\n"
                 f"   {pares[-1][0][1]}:  {pares[-1][1]:g}\n\nCompruebe que el orden sea el mismo de esta lista.")
        if reemplaza:
            texto += f"\nSe reemplazarán {reemplaza} notas que ya tenía." if reemplaza > 1 else \
                "\nSe reemplazará 1 nota que ya tenía."
        if retirados:
            texto += f"\nOjo: {retirados} de esas filas " + ("es de un retirado." if retirados == 1 else "son de retirados.")
        if not messagebox.askyesno("Pegar notas", texto + "\n\n¿Desea guardarlas?"):
            return
        self._cerrar_editor()
        if database.guardar_calificaciones(id_ev, [(e[0], n) for e, n in pares]):
            ui.avisar(self, f"{len(pares)} notas guardadas")
        else:
            messagebox.showerror("No se pegaron las notas", "No se guardó ninguna. Revise los valores.")
        self.cargar()

    def _menu(self):
        return tk.Menu(self, tearoff=0, font=(tema.FUENTE, 10), bg="white", fg=tema.TINTA, activebackground=tema.ELEGIDO,
                       activeforeground=tema.TINTA, relief="flat")

    # --- unidades y evaluaciones ---
    def _clic_titulo(self, e):
        if not self._edita or not self.guardar_celda():
            return
        x = self.c["tit", "ev"].canvasx(e.x)
        col = next((c for c in self._x if c[2] <= x < c[2] + c[3]), None)
        if not col:
            return
        id_u, id_ev = col[:2]
        menu = self._menu()
        if e.y < self.alto_banda:
            menu.add_command(label="Agregar evaluación", command=lambda: self.nueva_evaluacion(id_u))
            menu.add_command(label="Editar unidad", command=lambda: self.editar_unidad(id_u))
            if self.pesos is not None:
                menu.add_command(label="Porcentajes de las unidades", command=self.cambiar_pesos)
            menu.add_separator()
            menu.add_command(label="Eliminar unidad", foreground=tema.PELIGRO, command=lambda: self.eliminar_unidad(id_u))
        elif id_ev is None:
            return self.nueva_evaluacion(id_u)
        else:
            menu.add_command(label="Editar evaluación", command=lambda: self.editar_evaluacion(id_ev))
            if id_ev in self.instrumentos:
                menu.add_command(label="Calificar por criterios", command=lambda: self.calificar_por_criterios(id_ev))
                menu.add_command(label="Editar los criterios", command=lambda: self.editar_criterios(id_ev))
                menu.add_command(label="Volver a poner la nota a mano", command=lambda: self.quitar_criterios(id_ev))
            else:
                menu.add_command(label="Usar lista de cotejo o escala…", command=lambda: self.editar_criterios(id_ev))
            if any(ev == id_ev for ev, _ in self.notas):
                menu.add_command(label="Registrar reforzamiento…", command=lambda: self.reforzar(id_ev))
            menu.add_separator()
            menu.add_command(label="Eliminar evaluación", foreground=tema.PELIGRO,
                             command=lambda: self.eliminar_evaluacion(id_ev))
        menu.tk_popup(e.x_root, e.y_root)

    def cambiar_pesos(self):
        if self.guardar_celda() and self.editar_pesos():
            self.cargar()

    def _pedir_evaluacion(self, titulo, id_u, nombre="", puntos=None, id_ev=None):
        mapa = {f"{generador.romano(num)}. {nom}": i for i, num, nom in self.unidades}
        mayor = max((n for (ev, _), n in self.notas.items() if ev == id_ev), default=0)

        def validar(d):
            if not d["nombre"]:
                return "El nombre de la evaluación es obligatorio."
            if d["puntos"] is None or d["puntos"] <= 0:
                return "Los puntos deben ser mayores que cero."
            if d["puntos"] < mayor and id_ev not in self.instrumentos:  # Por criterios, las notas se recalculan
                return f"Ya hay una nota de {mayor:g}: la evaluación no puede valer menos."
            return None
        d = pedir(self, titulo, [("unidad", "Unidad *", "combo", next(k for k, v in mapa.items() if v == id_u), list(mapa)),
                                 ("nombre", "Nombre *", "texto", nombre, "Ej. Reto 1: Sistema de Registro"),
                                 ("puntos", "Puntos *", "numero", puntos, "Todas las evaluaciones del curso suman 100." if self.pesos is None else
                                  "Las evaluaciones de la unidad suman 100.")],
                  validar=validar)
        return (mapa[d["unidad"]], d["nombre"], d["puntos"]) if d else None

    def nueva_evaluacion(self, id_unidad=None):
        if not self.id_grupo() or not self.guardar_celda() or not self._puede_editar():
            return
        if not self.unidades:
            self.nueva_unidad()
            if not self.unidades:
                return
        id_unidad = id_unidad or self.unidades[-1][0]
        libres = 100 - sum(e[4] for e in self.evaluaciones if self.pesos is None or e[1] == id_unidad)
        d = self._pedir_evaluacion("Nueva evaluación", id_unidad, puntos=libres if libres > 0 else None)
        if d:
            database.guardar_evaluacion(*d)
            self.cargar()

    def editar_evaluacion(self, id_ev):
        if not self._puede_editar():
            return
        ev = self._evaluacion(id_ev)
        d = self._pedir_evaluacion("Editar evaluación", ev[1], ev[3], ev[4], id_ev)
        if d:
            database.guardar_evaluacion(*d, id_ev)
            self.cargar()

    # --- lista de cotejo o escala estimativa ---
    def editar_criterios(self, id_ev):
        if not self._puede_editar():
            return
        nuevo = id_ev not in self.instrumentos
        if pedir_criterios(self, self._evaluacion(id_ev), self.instrumentos.get(id_ev)):
            self.cargar()
            if nuevo and self.estudiantes:
                self.calificar_por_criterios(id_ev)

    def calificar_por_criterios(self, id_ev, id_est=None, reforzar=False):
        if not self.estudiantes:
            return
        v = Calificar(self, self._evaluacion(id_ev), self.instrumentos[id_ev], self.estudiantes, self.notas, self._edita, id_est)
        self.wait_window(v)
        if v.guardado:
            antes = self.notas.get((id_ev, id_est))
            self.cargar()
            if reforzar and self.notas.get((id_ev, id_est), antes) != antes:
                database.guardar_reforzamiento(id_ev, id_est, antes)
                self.cargar()
            ui.avisar(self, "Notas guardadas")

    def quitar_criterios(self, id_ev):
        if self._puede_editar() and messagebox.askyesno(
                "Poner la nota a mano", f"Se eliminan los criterios de «{self._evaluacion(id_ev)[3]}» y lo marcado en ellos. "
                "Las notas que ya tiene se conservan.\n\n¿Desea continuar?", icon="warning"):
            database.quitar_criterios(id_ev)
            self.cargar()

    def eliminar_evaluacion(self, id_ev):
        if not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        n = sum(1 for ev, _ in self.notas if ev == id_ev)
        if messagebox.askyesno("Eliminar evaluación", f"Se eliminará «{self._evaluacion(id_ev)[3]}»"
                               + (f" con {'su única nota' if n == 1 else f'sus {n} notas'}" if n else "")
                               + ".\nNo se puede deshacer. ¿Desea continuar?", icon="warning"):
            database.eliminar_evaluacion(id_ev)
            self.cargar()
