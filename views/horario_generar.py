"""Paso 5: generar el horario, verlo por sección o por docente, moverlo a mano y sacarlo en Excel."""
import gc
import random
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from horario import datos as D
from horario import excel
from views import tema, ui
from views.horario_pasos import Pagina

SEGUNDOS = 60
COLORES = ["#d6e9f8", "#e2f3e6", "#fdeccb", "#f3e1f5", "#fbdcd7", "#dff1f0", "#ece8d8", "#e3e3f7", "#f7e3ec", "#e6eed2", "#dde5ea", "#fbe6d4"]


class Horario(Pagina):
    titulo, texto = "Horario", "Se arma solo, sin choques. Después puede mover las clases a mano."

    def construir(self):
        self.motor = self.hilo = self.elegida = None
        self.b_excel = ui.Boton(self.cab, "Sacar en Excel", self.exportar, "exito")
        self.b_excel.pack(side="right")
        self.b_generar = ui.Boton(self.cab, "Generar horario", self.generar, "primario")
        if self.app.edita:
            self.b_generar.pack(side="right", padx=8)
        else:
            self.cab.winfo_children()[0].winfo_children()[1].config(text="Lo arma quien tiene permiso para editarlo.")
        self.avisos = tk.Frame(self.cuerpo, bg="white")
        self.avisos.pack(fill="x")
        self.barra = tk.Frame(self.cuerpo, bg="white")
        self.modo, self.quien = tk.StringVar(self, "Sección"), tk.StringVar(self)
        ui.etiqueta(self.barra, "Ver por").pack(side="left", padx=(0, 8))
        c1 = ttk.Combobox(self.barra, textvariable=self.modo, values=["Sección", "Docente"], state="readonly", width=10)
        c1.pack(side="left")
        ui.Boton(self.barra, "‹", lambda: self.pasar(-1), padx=10, pady=4).pack(side="left", padx=(10, 4))
        self.combo = ttk.Combobox(self.barra, textvariable=self.quien, state="readonly", width=34)
        self.combo.pack(side="left")
        ui.Boton(self.barra, "›", lambda: self.pasar(1), padx=10, pady=4).pack(side="left", padx=4)
        c1.bind("<<ComboboxSelected>>", lambda e: (c1.selection_clear(), self.llenar(0)))
        self.combo.bind("<<ComboboxSelected>>", lambda e: (self.combo.selection_clear(), self.soltar()))
        self.lbl = ui.ayuda(self.barra, "", font=(tema.FUENTE, 10))
        self.lbl.pack(side="left", padx=14)
        self.pie = tk.Label(self.cuerpo, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 9), anchor="w", justify="left")
        self.pie.pack(side="bottom", fill="x", pady=(6, 0))
        self.c = tk.Canvas(self.cuerpo, bg="white", highlightthickness=0)
        self.f = tkfont.Font(root=self, font=(tema.FUENTE, 9))
        self.fb = tkfont.Font(root=self, font=(tema.FUENTE, 11, "bold"))
        self.c.bind("<Configure>", lambda e: self.dibujar())
        if self.app.edita:
            self.c.bind("<Button-1>", self._clic)
            self.c.bind("<Button-3>", self._menu)
            self.c.bind("<Motion>", self._sobre)
            self.c.bind("<Escape>", lambda e: self.elegida and self.soltar())
        self.pintar()

    # --- estado ---
    def pintar(self):
        for w in self.avisos.winfo_children():
            w.destroy()
        mal, avisos = D.revisar(self.d)
        hay = bool(self.d["horario"])
        rotos = D.choques(self.d) if hay and not mal else []
        self.b_generar.config(text="Volver a generar" if hay else "Generar horario")
        self.b_generar.habilitar(not mal)
        self.b_excel.habilitar(hay and not mal and not rotos)
        if not self.app.edita:
            if not hay:
                self._lista("Todavía no hay un horario generado.", [], tema.AVISO, "#fdf3e1")
        elif mal:
            self._lista("Antes de generar falta:", mal, tema.PELIGRO, "#fdecea")
        elif rotos:
            self._lista("Los datos cambiaron. Vuelva a generar el horario:", [(None, t) for t in rotos], tema.AVISO, "#fdf3e1")
        elif avisos and not hay:
            self._lista("Se puede generar. Tome en cuenta:", avisos, tema.AVISO, "#fdf3e1")
        if hay:
            self.barra.pack(fill="x", pady=(8, 6), after=self.avisos)
            self.c.pack(expand=True, fill="both", after=self.barra)
            self.llenar()
        else:
            self.barra.pack_forget()
            self.c.pack_forget()
            self.pie.config(text="")

    def _lista(self, titulo, puntos, color, fondo):
        caja = tk.Frame(self.avisos, bg=fondo, padx=14, pady=10)
        caja.pack(fill="x", pady=(0, 4))
        tk.Label(caja, text=titulo, bg=fondo, fg=color, font=(tema.FUENTE, 10, "bold"), anchor="w").pack(fill="x")
        for paso, t in puntos[:6]:
            l = tk.Label(caja, text="•  " + t + ("   Ir  →" if paso else ""), bg=fondo, fg=tema.TINTA, font=(tema.FUENTE, 10), anchor="w",
                         justify="left", wraplength=tema.px(820))
            l.pack(fill="x")
            if paso:
                l.config(cursor="hand2")
                l.bind("<Button-1>", lambda e, p=paso: self.app.ir(p))
        if len(puntos) > 6:
            tk.Label(caja, text=f"y {len(puntos) - 6} más", bg=fondo, fg=tema.GRIS, font=(tema.FUENTE, 9), anchor="w").pack(fill="x")

    # --- generar ---
    def generar(self):
        if self.hilo:
            return
        fijas = sum(h["fija"] for h in self.d["horario"])
        if self.d["horario"] and not messagebox.askyesno(
                "Volver a generar", "Se armará otro horario y se perderán los cambios hechos a mano. "
                + (f"Las {fijas} clases fijadas no se mueven." if fijas > 1 else "La clase fijada no se mueve." if fijas else
                   "Para conservar una clase, fíjela primero con clic derecho.") + "\n\n¿Desea continuar?"):
            return
        self.motor = D.preparar(self.d, random.randrange(10 ** 6))
        self.avance, self.parar, self.salida, self.arranque = 0, False, None, time.monotonic()
        self.dlg = Progreso(self, self.detener)
        gc.collect()  # Lo de Tk solo puede liberarse en este hilo: se limpia antes y se espera a que el otro termine
        gc.disable()
        self.hilo = threading.Thread(target=self._buscar, daemon=True)
        self.hilo.start()
        self.after(100, self._mirar)

    def _buscar(self):
        def avisar(a):
            self.avance = a
            time.sleep(0)  # Deja que la ventana responda
            return not self.parar
        try:
            bien = self.motor.resolver(SEGUNDOS, avisar)
            if bien and not self.parar:
                self.motor.mejorar(6, avisar)
            self.salida = bien, None
        except Exception as e:  # noqa: BLE001 (se muestra en la ventana)
            self.salida = False, e

    def detener(self):
        self.parar = True

    def _mirar(self):
        if self.salida is None:
            self.dlg.poner(self.avance, time.monotonic() - self.arranque)
            self.after(100, self._mirar)
            return
        self.hilo.join()
        gc.enable()
        self.hilo = None
        self.dlg.destroy()
        bien, error = self.salida
        if bien:
            nuevo = D.resultado(self.d, self.motor)
            malo = D.choques(dict(self.d, horario=nuevo))
            if malo:  # No debería ocurrir: nunca se entrega un horario con choques
                messagebox.showerror("No se guardó el horario", "El resultado no pasó la comprobación:\n\n" + "\n".join(malo[:5]))
                return
            self.d["horario"] = nuevo
            self.app.cambio()
            self.pintar()
            ui.avisar(self, "Horario listo, sin choques")
        elif error:
            messagebox.showerror("Error", f"No se pudo armar el horario.\n\nDetalle: {error}")
        elif self.parar:
            messagebox.showinfo("Búsqueda detenida", "No se cambió nada.")
        else:
            messagebox.showwarning("No se encontró un horario", self.explicar())

    def explicar(self):
        """Qué quedó sin resolver, para que el docente sepa dónde ceder."""
        m, nom, asig = self.motor, D.por_id(self.d["docentes"]), D.por_id(self.d["asignaturas"])
        malas = getattr(m, "sin_lugar", []) or m.vetadas()
        if m.choque_fijo:
            return "Dos clases fijadas chocan entre sí o ya no caben en la jornada. Suéltelas y vuelva a generar."
        lista = "\n".join(f"•  {asig[c.asig]['nombre']} de {c.sec}, con {nom[c.doc]['nombre']}" for c in malas[:6])
        otras = f"\n   y {len(malas) - 6} más" if len(malas) > 6 else ""
        return (f"En {SEGUNDOS} segundos no se logró acomodar:\n\n{lista}{otras}\n\nVuelva a intentarlo o ceda en algo: permitir que una "
                "asignatura de 90 se parta, quitar horas en que un docente no puede o pasar alguna clase a otro docente.")

    # --- ver ---
    def opciones(self):
        if self.modo.get() == "Sección":
            return [(s, s) for s in self.d["secciones"]]
        n = D.carga(self.d)
        return [(x["nombre"], x["id"]) for x in sorted(self.d["docentes"], key=lambda x: ui.normalizar(x["nombre"])) if n[x["id"]]]

    def llenar(self, i=None):
        self.mapa = dict(self.opciones())
        nombres = list(self.mapa)
        self.combo["values"] = nombres
        if i is not None or self.quien.get() not in self.mapa:
            self.quien.set(nombres[i or 0])
        self.soltar()

    def pasar(self, paso):
        nombres = list(self.mapa)
        self.quien.set(nombres[(nombres.index(self.quien.get()) + paso) % len(nombres)])
        self.soltar()

    def soltar(self):
        self.elegida = None
        self.dibujar()

    def mias(self):
        campo = "sec" if self.modo.get() == "Sección" else "doc"
        return [h for h in self.d["horario"] if h[campo] == self.mapa[self.quien.get()]]

    def dibujar(self):
        c = self.c
        c.delete("all")
        if not self.d["horario"] or c.winfo_width() < 50 or not hasattr(self, "mapa"):
            return
        jornadas = [D.filas_del_dia(self.d, i) for i in range(5)]
        ancho, cab = c.winfo_width() / 5, tema.px(26)
        minimo = min(D.minutos(j[0][0]) for j in jornadas)
        maximo = max(D.minutos(j[-1][1]) for j in jornadas)
        self.escala = lambda t: cab + (D.minutos(t) - minimo) * (c.winfo_height() - cab - 2) / (maximo - minimo)
        asig, nom = D.por_id(self.d["asignaturas"]), D.por_id(self.d["docentes"])
        orden = {a["id"]: i for i, a in enumerate(self.d["asignaturas"])}
        por_seccion = self.modo.get() == "Sección"
        self.celdas = []
        for dia, filas in enumerate(jornadas):
            x = dia * ancho
            c.create_text(x + ancho / 2, cab / 2, text=D.DIAS[dia], font=self.fb, fill=tema.GRIS)
            b = 0
            for ini, fin, tipo in filas:
                y0, y1 = self.escala(ini), self.escala(fin)
                if tipo == D.CLASE:
                    self.celdas.append((dia, b, x, y0, y1))
                    lugar = self.lugares.get((dia, b)) if self.elegida else None
                    c.create_rectangle(x + 2, y0 + 1, x + ancho - 2, y1 - 1, fill="#eaf6ee" if lugar == "" else "#fafbfc", width=0)
                    c.create_text(x + 8, y0 + 4, text=ini, anchor="nw", font=self.f, fill="#9aa5ad")
                    b += 1
                else:
                    c.create_rectangle(x + 2, y0 + 1, x + ancho - 2, y1 - 1, fill="#f1f3f5", width=0)
                    guia = self._guia() if D.la_da_el_guia(self.d, tipo) else None
                    c.create_text(x + ancho / 2, (y0 + y1) / 2, text=tipo + (f"\n{guia}" if guia else ""), font=self.f, fill=tema.GRIS,
                                  justify="center")
        lado = {(d, b): (y0, y1) for d, b, _, y0, y1 in self.celdas}
        for h in self.mias():
            x, y0, y1 = h["dia"] * ancho, lado[h["dia"], h["ini"]][0], lado[h["dia"], h["ini"] + h["largo"] - 1][1]
            es = h is self.elegida
            destino = self.elegida and not es and self.lugares.get((h["dia"], h["ini"])) == ""
            c.create_rectangle(x + 2, y0 + 1, x + ancho - 2, y1 - 1, fill=COLORES[orden[h["asig"]] % len(COLORES)],
                               outline=tema.PRIMARIO if es else tema.EXITO if destino else "", width=3 if es else 2 if destino else 0)
            abajo = nom[h["doc"]]["nombre"] if por_seccion else f"Sección {h['sec']}"
            while self.f.measure(abajo) > ancho - 14 and len(abajo) > 4:
                abajo = abajo[:-2].rstrip("…") + "…"
            ini, fin = D.horas(self.d, h["dia"])[h["ini"]][0], D.horas(self.d, h["dia"])[h["ini"] + h["largo"] - 1][1]
            medio, alto = (y0 + y1) / 2, self.f.metrics("linespace")
            c.create_text(x + ancho / 2, medio - alto / 2, text=("📌 " if h["fija"] else "") + asig[h["asig"]]["corto"], font=self.fb, fill=tema.TINTA)
            c.create_text(x + ancho / 2, medio + alto / 2 + 2, text=abajo, font=self.f, fill=tema.GRIS)
            if h["largo"] == 2:
                c.create_text(x + ancho / 2, y1 - 5, text=f"{ini} - {fin}", anchor="s", font=self.f, fill="#8795a0")
        self._resumen(por_seccion)

    def _guia(self):
        """Segunda línea de la hora del docente guía: su nombre, o la sección que guía."""
        quien = self.mapa[self.quien.get()]
        if self.modo.get() == "Sección":
            return D.por_id(self.d["docentes"]).get(self.d["guias"].get(quien), {}).get("nombre")
        return next((f"Sección {s}" for s, x in self.d["guias"].items() if x == quien), None)

    def _resumen(self, por_seccion):
        mias = self.mias()
        n = sum(h["largo"] for h in mias)
        t = f"{n} bloques por semana"
        if not por_seccion:
            huecos = 0
            for dia in range(5):
                con = sorted(b for h in mias if h["dia"] == dia for b in range(h["ini"], h["ini"] + h["largo"]))
                huecos += con[-1] - con[0] + 1 - len(con) if con else 0
            ins = D.inspectoria(self.d)[self.mapa[self.quien.get()]]
            t += f" y {ins} de inspectoría" if ins else ""
            t += f"  ·  {huecos} {'hueco' if huecos == 1 else 'huecos'} entre clases"
        self.lbl.config(text=t)
        if not self.elegida:
            p = D.partidas(self.d)
            self.pie.config(fg=tema.GRIS, text=("Clic en una clase para moverla. Clic derecho: fijarla o partirla." if self.app.edita else "")
                            + (f"   En toda la escuela, {p} clases de 90 quedaron en dos de 45." if p > 1 else ""))

    # --- mover ---
    def _celda(self, e):
        ancho = self.c.winfo_width() / 5
        return next(((d, b) for d, b, x, y0, y1 in getattr(self, "celdas", ()) if x <= e.x < x + ancho and y0 <= e.y < y1), None)

    def _clase_en(self, celda):
        return next((h for h in self.mias() if celda and h["dia"] == celda[0] and h["ini"] <= celda[1] < h["ini"] + h["largo"]), None)

    def _motivo(self, celda):
        return self.lugares.get(celda, "")

    def _elegir(self, h):
        self.elegida = h
        self.c.focus_set()  # Para soltarla con Esc
        self.lugares = {}
        for dia in range(5):
            for b in range(len(D.horas(self.d, dia))):
                self.lugares[dia, b] = D.cambio(self.d, h, dia, b)[1] or ""
        libres = sum(not v for v in self.lugares.values())
        self.pie.config(text=f"Elija a dónde moverla: {libres} lugares posibles, en verde. Esc o clic en ella para soltarla." if libres else
                        "Esta clase no se puede mover sin crear un choque. Pase el ratón por una hora para ver por qué.", fg=tema.PRIMARIO)
        self.dibujar()

    def _clic(self, e):
        celda = self._celda(e)
        h = self._clase_en(celda)
        if not self.elegida:
            if h and h["fija"]:
                self.pie.config(text="Está fijada. Suéltela con clic derecho para moverla.", fg=tema.AVISO)
            elif h:
                self._elegir(h)
            return
        if celda is None or h is self.elegida:
            self.soltar()
            return
        nuevas, motivo = D.cambio(self.d, self.elegida, *celda)
        if motivo:
            self.pie.config(text=motivo, fg=tema.PELIGRO)
            return
        D.aplicar(nuevas)
        self.app.cambio()
        self.soltar()

    def _sobre(self, e):
        if self.elegida:
            celda = self._celda(e)
            motivo = self._motivo(celda) if celda else ""
            if celda and (celda != getattr(self, "_ultima", None)):
                self.pie.config(text=motivo or "Clic para moverla aquí.", fg=tema.PELIGRO if motivo else tema.EXITO)
            self._ultima = celda

    def opciones_de(self, h):
        """[(texto, función)] del clic derecho."""
        def fijar():
            h["fija"] = not h["fija"]
            self.app.cambio()
            self.soltar()

        def partir():
            D.partir(self.d, h)
            self.app.cambio()
            self.soltar()
        op = [("Soltar: puede moverse" if h["fija"] else "Fijar: no moverla al generar", fijar)]
        return op + ([("Partir en dos de 45 minutos", partir)] if h["largo"] == 2 and not h["fija"] else [])

    def _menu(self, e):
        h = self._clase_en(self._celda(e))
        if h:
            m = tk.Menu(self, tearoff=0, font=(tema.FUENTE, 10), bg="white", fg=tema.TINTA, activebackground=tema.ELEGIDO,
                        activeforeground=tema.TINTA, relief="flat")
            for t, f in self.opciones_de(h):
                m.add_command(label=t, command=f)
            m.tk_popup(e.x_root, e.y_root)

    def exportar(self):
        ui.guardar_excel("Horario", f"{self.d['escuela']} {D.titulo(self.d)}".strip(), lambda ruta: excel.generar(self.d, ruta))

    def salir(self):
        return self.hilo is None


class Progreso(ui.Dialogo):
    def __init__(self, parent, detener):
        super().__init__(parent, "Armando el horario", f"Puede tardar hasta {SEGUNDOS} segundos.")
        self.barra = tk.Canvas(self.cuerpo, bg="#e6ebef", height=10, width=tema.px(400), highlightthickness=0)
        self.barra.pack(pady=(6, 8))
        self.lbl = ui.ayuda(self.cuerpo, "", font=(tema.FUENTE, 10))
        self.lbl.pack(fill="x")
        ui.Boton(self.pie, "Detener", detener).pack(side="right")
        self.bind("<Escape>", lambda e: detener())
        self.protocol("WM_DELETE_WINDOW", detener)
        self.mostrar(ancho=460)

    def poner(self, avance, segundos):
        self.barra.delete("all")
        self.barra.create_rectangle(0, 0, tema.px(400) * min(1, avance), 10, fill=tema.PRIMARIO, width=0)
        self.lbl.config(text=("Colocando las clases" if avance < .5 else "Repartiendo las asignaturas en la semana" if avance < .9 else
                              "Quitando huecos a los docentes") + f"…  {segundos:.0f} s")
