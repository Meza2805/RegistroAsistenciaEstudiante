"""Pestaña Pasar Lista: un clic o una tecla por estudiante, con el total a la vista."""
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import ttk, messagebox

import database
from cuaderno import fechas
from cuaderno.generador import AUSENTE, PRESENTE
from views import tema
from views.permisos import verificar_permiso

ESTADOS = {  # código: (nombre, color, fondo de la fila)
    "P": ("Presente", "#1e8449", "#eafaf1"),
    "A": ("Ausente", "#c0392b", "#fdedec"),
    "T": ("Tardía", "#b9770e", "#fef5e7"),
    "E": ("Excusa", "#7d3c98", "#f5eef8"),
    "J": ("Justificada", "#2471a3", "#ebf5fb"),
}
SIN_MARCAR = "#eef1f4"
FOCO = "#2d3436"


class PasarListaTab(tk.Frame):
    _ultimo_grupo = None  # Se conserva al salir y volver a la pantalla

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="white")
        self.usuario_id = usuario_id
        self.estudiantes = []      # [(id, cédula, nombres, apellidos)]
        self.estados = {}          # {id: código o None}
        self.id_sesion = None
        self.pendiente = False     # Hay cambios sin guardar
        self._observaciones = {}
        self._filas = {}
        self._foco = 0
        self._cargado = (None, None)  # (id_grupo, texto de la fecha) en pantalla
        self._construir()
        self.refrescar_grupos()

    # --- interfaz ---
    def _construir(self):
        def boton(parent, texto, color, comando, fg="white", **kw):
            return tk.Button(parent, text=texto, bg=color, fg=fg, font=(tema.FUENTE, 10, "bold"), relief="flat",
                             cursor="hand2", padx=12, pady=4, command=comando, **kw)

        sel = tk.Frame(self, bg="#f8f9fa", padx=20, pady=12)
        sel.pack(fill="x")
        tk.Label(sel, text="Grupo:", bg="#f8f9fa", font=(tema.FUENTE, 10, "bold")).pack(side="left")
        self.var_grupo = tk.StringVar()
        self.cmb_grupo = ttk.Combobox(sel, textvariable=self.var_grupo, state="readonly", font=(tema.FUENTE, 10))
        self.cmb_grupo.bind("<<ComboboxSelected>>", lambda e: self._cambio())
        boton(sel, "Hoy", "#dfe6e9", lambda: self._ir_a(date.today()), fg="#2d3436").pack(side="right", padx=(6, 0))
        boton(sel, "▶", "#dfe6e9", lambda: self._mover_dia(1), fg="#2d3436").pack(side="right")
        self.var_fecha = tk.StringVar(value=date.today().isoformat())
        self.ent_fecha = tk.Entry(sel, textvariable=self.var_fecha, font=(tema.FUENTE, 11), width=11, relief="flat",
                                  bg="white", justify="center", highlightthickness=1, highlightbackground="#dfe6e9")
        self.ent_fecha.pack(side="right", padx=4, ipady=4)
        for evento in ("<Return>", "<FocusOut>"):
            self.ent_fecha.bind(evento, lambda e: self._cambio())
        boton(sel, "◀", "#dfe6e9", lambda: self._mover_dia(-1), fg="#2d3436").pack(side="right")
        tk.Label(sel, text="Fecha:", bg="#f8f9fa", font=(tema.FUENTE, 10, "bold")).pack(side="right", padx=(15, 6))
        self.cmb_grupo.pack(side="left", padx=8, expand=True, fill="x")

        # Resumen en vivo
        res = tk.Frame(self, bg="white", padx=20, pady=8)
        res.pack(fill="x")
        izq = tk.Frame(res, bg="white")
        izq.pack(side="left")
        self.lbl_total = tk.Label(izq, bg="white", fg="#1e272e", font=(tema.FUENTE, 20, "bold"))
        self.lbl_total.pack(side="left")
        self.lbl_detalle = tk.Label(izq, bg="white", fg="#636e72", font=(tema.FUENTE, 10), justify="left", anchor="w")
        self.lbl_detalle.pack(side="left", padx=14)
        self.btn_guardar = boton(res, "💾  Guardar  (Ctrl+S)", "#27ae60", self._pedir_guardar, state="disabled")
        self.btn_guardar.pack(side="right")
        self.btn_resto = boton(res, "✔  Los demás, presentes", "#eafaf1", self.marcar_resto, fg="#1e8449",
                               state="disabled")
        self.btn_resto.pack(side="right", padx=10)
        self.barra = tk.Canvas(self, height=8, bg="#eef1f4", highlightthickness=0)
        self.barra.pack(fill="x", padx=20)
        self.barra.bind("<Configure>", lambda e: self._pintar_barra())

        self.lbl_aviso = tk.Label(self, bg="white", font=(tema.FUENTE, 10), anchor="w")
        self.lbl_aviso.pack(fill="x", padx=20, pady=(8, 2))
        tk.Label(self, text="Teclado:  P presente   A ausente   T tardía   E excusa   J justificada   "
                 "↑ ↓ cambiar de estudiante", bg="white", fg="#7f8c8d", font=(tema.FUENTE, 9),
                 anchor="w").pack(side="bottom", fill="x", padx=20, pady=(2, 8))

        marco = tk.Frame(self, bg="white")
        marco.pack(expand=True, fill="both", padx=(20, 8), pady=(2, 0))
        self.canvas = tk.Canvas(marco, bg="white", highlightthickness=0, takefocus=True)
        sb = ttk.Scrollbar(marco, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", expand=True, fill="both")
        self.lista = tk.Frame(self.canvas, bg="white")
        ventana = self.canvas.create_window((0, 0), window=self.lista, anchor="nw")
        self.lista.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(ventana, width=e.width))
        self.canvas.bind("<Key>", self._tecla)
        self.canvas.bind("<FocusIn>", lambda e: self._enfocar(self._foco))
        self.canvas.bind("<FocusOut>", lambda e: self._enfocar(self._foco, visible=False))
        self._rueda(self.canvas)
        for w in (self.canvas, self.ent_fecha, self.cmb_grupo):
            w.bind("<Control-s>", lambda e: self._pedir_guardar())

    def _rueda(self, w):
        w.bind("<MouseWheel>", lambda e: self._desplazar(-1 if e.delta > 0 else 1))
        w.bind("<Button-4>", lambda e: self._desplazar(-1))
        w.bind("<Button-5>", lambda e: self._desplazar(1))

    def _desplazar(self, paso):
        if self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(paso * 2, "units")

    # --- grupo y fecha ---
    def refrescar_grupos(self):
        self._mapa = {database.etiqueta_grupo(r): r[0] for r in database.obtener_todos_grupos() if r[9]}
        self.cmb_grupo["values"] = list(self._mapa)
        if self.var_grupo.get() not in self._mapa:
            anterior = next((k for k, v in self._mapa.items() if v == PasarListaTab._ultimo_grupo), None)
            self.var_grupo.set(anterior or next(iter(self._mapa), ""))
        self.cargar()

    def id_grupo(self):
        return self._mapa.get(self.var_grupo.get())

    def _fecha(self):
        try:
            return datetime.strptime(self.var_fecha.get().strip(), "%Y-%m-%d").date()
        except ValueError:
            return None

    def _ir_a(self, f):
        self.var_fecha.set(f.isoformat())
        self._cambio()

    def _mover_dia(self, sentido):
        """Clase anterior o siguiente según los días del grupo; si no se conocen, un día."""
        f = self._fecha() or date.today()
        dias = self._dias_de_clase()
        for _ in range(7):
            f += timedelta(days=sentido)
            if not dias or fechas.DIAS[f.weekday()] in dias:
                break
        self._ir_a(f)

    def _dias_de_clase(self):
        c = database.obtener_cuaderno(self.id_grupo()) if self.id_grupo() else None
        return [d for d in ((c or {}).get("dias_clase") or "").split(",") if d]

    def _seleccion(self):
        """(id_grupo, fecha) elegidos arriba, que pueden no ser todavía los de la lista en pantalla."""
        f = self._fecha()
        return self.id_grupo(), f.isoformat() if f else self.var_fecha.get().strip()

    def _cambio(self):
        if self._seleccion() == self._cargado:
            return
        if not self.puede_salir():
            etiqueta = next((k for k, v in self._mapa.items() if v == self._cargado[0]), "")
            self.var_grupo.set(etiqueta)
            self.var_fecha.set(self._cargado[1])
            return
        self.cargar()

    def puede_salir(self):
        """Pregunta qué hacer con los cambios sin guardar. False si el docente decide quedarse."""
        if not self.pendiente:
            return True
        r = messagebox.askyesnocancel("Asistencia sin guardar",
                                      f"La lista del {self._cargado[1]} tiene cambios sin guardar.\n\n¿Desea guardarlos?")
        if r is None:
            return False
        if r:
            return self.guardar()
        self.pendiente = False
        return True

    # --- cargar ---
    def cargar(self):
        id_g, f = self.id_grupo(), self._fecha()
        self._cargado = self._seleccion()
        self.var_fecha.set(self._cargado[1])  # 2026-1-5 pasa a 2026-01-05
        self.estudiantes, self.estados, self._observaciones = [], {}, {}
        self.id_sesion, self.pendiente, self._foco = None, False, 0
        previas = {}
        if id_g and f:
            PasarListaTab._ultimo_grupo = id_g
            sesion = database.obtener_sesion(id_g, f.isoformat())
            detalle = database.obtener_detalle_sesion(sesion[0]) if sesion else []
            self.id_sesion = sesion[0] if sesion else None
            # En una sesión guardada también aparecen quienes después causaron baja
            lista = {d[1]: (d[1], d[2], d[3], d[4]) for d in detalle}
            for r in database.obtener_estudiantes_de_grupo(id_g):
                if r[7]:
                    lista.setdefault(r[1], (r[1], r[2], r[3], r[4]))
            self.estudiantes = sorted(lista.values(), key=lambda e: (e[3], e[2]))
            self.estados = {e[0]: None for e in self.estudiantes}
            self.estados.update({d[1]: d[5] for d in detalle})
            self._observaciones = {d[1]: d[6] or "" for d in detalle}
            previas = database.obtener_estados_previos(id_g, f.isoformat())
        self._avisar(id_g, f)
        self._pintar_filas(previas)
        self._actualizar()
        if self.estudiantes and self.winfo_viewable():
            self.canvas.focus_set()

    def _avisar(self, id_g, f):
        texto, color = "", "#636e72"
        if not id_g:
            texto = "No hay grupos activos. Cree uno en la sección Grupos."
        elif not f:
            texto, color = "Fecha inválida. Use el formato AAAA-MM-DD.", "#c0392b"
        elif not self.estudiantes:
            texto = "Este grupo no tiene estudiantes inscritos activos."
        else:
            dia = f"{fechas.DIAS[f.weekday()]} {f:%d/%m/%Y}"
            texto = f"{dia}  ·  " + ("Asistencia ya guardada: puede corregirla." if self.id_sesion else "Clase nueva")
            dias, feriado = self._dias_de_clase(), fechas.feriados(f.year).get(f)
            if not self.id_sesion and (feriado or (dias and fechas.DIAS[f.weekday()] not in dias)):
                color = "#b9770e"
                texto += f"  ·  ⚠ Feriado: {feriado}" if feriado else "  ·  ⚠ No es día de clase de este grupo"
        self.lbl_aviso.config(text=texto, fg=color)

    def _pintar_filas(self, previas):
        for w in self.lista.winfo_children():
            w.destroy()
        self._filas = {}
        self.canvas.yview_moveto(0)
        for i, (id_est, cedula, nombres, apellidos) in enumerate(self.estudiantes):
            fila = tk.Frame(self.lista, bg="white", highlightthickness=2, highlightbackground="white")
            fila.pack(fill="x", pady=1)
            partes = [tk.Label(fila, text=str(i + 1), width=3, bg="white", fg="#7f8c8d", font=(tema.FUENTE, 10)),
                      tk.Label(fila, text=f"{apellidos}, {nombres}", bg="white", fg="#1e272e", anchor="w",
                               font=(tema.FUENTE, 11, "bold"))]
            partes[0].pack(side="left", padx=(4, 0), pady=6)
            botones = {}
            for cod in reversed(ESTADOS):
                b = tk.Label(fila, text=ESTADOS[cod][0], width=10, bg=SIN_MARCAR, fg="#636e72", cursor="hand2",
                             font=(tema.FUENTE, 9, "bold"), pady=5)
                b.pack(side="right", padx=2)
                b.bind("<Button-1>", lambda e, k=i, c=cod: self._clic(k, c))
                self._rueda(b)
                botones[cod] = b
            faltas = self._faltas_seguidas(previas.get(id_est, []))
            if faltas >= 2:
                chip = tk.Label(fila, text=f"⚠ {faltas} faltas seguidas", bg="#fdebd0", fg="#a04000",
                                font=(tema.FUENTE, 9, "bold"), padx=8, pady=2)
                chip.pack(side="right", padx=10)
                self._rueda(chip)
            obs = self._observaciones.get(id_est)
            if obs:
                partes.append(tk.Label(fila, text=obs, bg="white", fg="#636e72", font=(tema.FUENTE, 9, "italic")))
                partes[2].pack(side="right", padx=10)
            partes[1].pack(side="left", padx=6, expand=True, fill="x")
            for w in [fila] + partes:
                w.bind("<Button-1>", lambda e, k=i: self._clic(k))
                self._rueda(w)
            self._filas[id_est] = (fila, partes, botones, faltas)
            self._pintar_estado(id_est)

    @staticmethod
    def _faltas_seguidas(estados):
        """estados: de la clase más reciente a la más antigua."""
        n = 0
        for e in estados:
            if e not in AUSENTE:
                break
            n += 1
        return n

    # --- marcar ---
    def _pintar_estado(self, id_est):
        fila, partes, botones, _ = self._filas[id_est]
        actual = self.estados[id_est]
        fondo = ESTADOS[actual][2] if actual else "white"
        for w in [fila] + partes:
            w.config(bg=fondo)
        for cod, b in botones.items():
            b.config(bg=ESTADOS[cod][1] if cod == actual else SIN_MARCAR, fg="white" if cod == actual else "#636e72")
        if fila.cget("highlightbackground") != FOCO:
            fila.config(highlightbackground=fondo)

    def _clic(self, indice, cod=None):
        if self._seleccion() != self._cargado:  # Escribió otra fecha: primero se abre esa lista
            self._cambio()
            return
        self.canvas.focus_set()
        self._enfocar(indice)
        if cod:
            id_est = self.estudiantes[indice][0]
            self.marcar(id_est, None if self.estados[id_est] == cod else cod)  # Otro clic la quita

    def _tecla(self, e):
        if e.state & 0x4 or not self.estudiantes:  # Ctrl + tecla no marca
            return None
        cod = e.keysym.upper()
        if cod in ESTADOS:
            self.marcar(self.estudiantes[self._foco][0], cod)
            self._enfocar(self._foco + 1)
        elif cod in ("UP", "DOWN"):
            self._enfocar(self._foco + (1 if cod == "DOWN" else -1))
        elif cod in ("DELETE", "BACKSPACE"):
            self.marcar(self.estudiantes[self._foco][0], None)
        else:
            return None
        return "break"

    def _enfocar(self, indice, visible=True):
        """Resalta la fila que recibirá la tecla y la mantiene a la vista."""
        if not self.estudiantes:
            return
        anterior = self.estudiantes[min(self._foco, len(self.estudiantes) - 1)][0]
        fila, partes, *_ = self._filas[anterior]
        fila.config(highlightbackground=partes[0].cget("bg"))
        self._foco = max(0, min(indice, len(self.estudiantes) - 1))
        if not visible:
            return
        fila = self._filas[self.estudiantes[self._foco][0]][0]
        fila.config(highlightbackground=FOCO)
        alto, y, h = self.lista.winfo_height(), fila.winfo_y(), fila.winfo_height()
        arriba, visible_h = self.canvas.canvasy(0), self.canvas.winfo_height()
        if alto > visible_h > 1:
            if y < arriba:
                self.canvas.yview_moveto(y / alto)
            elif y + h > arriba + visible_h:
                self.canvas.yview_moveto((y + h - visible_h) / alto)

    def marcar(self, id_est, cod):
        if self.estados[id_est] != cod:
            self.estados[id_est] = cod
            self.pendiente = True
            self._pintar_estado(id_est)
            self._actualizar()

    def marcar_resto(self):
        """Presentes todos los que siguen sin marcar: basta con señalar antes a quienes faltaron."""
        for id_est, cod in list(self.estados.items()):
            if cod is None:
                self.marcar(id_est, "P")
        self.canvas.focus_set()

    def _conteo(self):
        return {c: sum(1 for v in self.estados.values() if v == c) for c in [*ESTADOS, None]}

    def _actualizar(self):
        n, total = self._conteo(), len(self.estudiantes)
        asisten = sum(n[c] for c in PRESENTE)
        self.lbl_total.config(text=f"{asisten} de {total}" if total else "")
        partes = [f"{n[c]} {nombre}" for c, nombre in (("T", "tardía"), ("A", "ausente"), ("E", "excusa"),
                                                       ("J", "justificada")) if n[c]]
        partes = [p if p.startswith("1 ") else p + "s" for p in partes]
        self.lbl_detalle.config(text="" if not total else (
            f"asisten  ({asisten / total * 100:.0f} %)\n" + (" · ".join(partes) + ("  ·  " if n[None] else "")
                                                             if partes else "")
            + (f"{n[None]} sin marcar" if n[None] else "")))
        self.btn_resto.config(state="normal" if n[None] else "disabled")
        self.btn_guardar.config(state="normal" if self.pendiente else "disabled")
        self._pintar_barra()

    def _pintar_barra(self):
        self.barra.delete("all")
        total, n, x = len(self.estudiantes), self._conteo(), 0
        ancho = self.barra.winfo_width()
        for cod, (_, color, _) in ESTADOS.items():
            if total and n[cod]:
                self.barra.create_rectangle(x, 0, x + ancho * n[cod] / total, 8, fill=color, width=0)
                x += ancho * n[cod] / total

    # --- guardar ---
    def _pedir_guardar(self):
        """Si se escribió otra fecha sin abrirla, no se guarda en ella la lista que está en pantalla."""
        if self._seleccion() != self._cargado:
            self._cambio()
        else:
            self.guardar()

    def guardar(self):
        """True si quedó guardado."""
        if not self.pendiente or not verificar_permiso(self.usuario_id, "asistencia", "editar"):
            return False
        id_g, texto = self._cargado
        f = datetime.strptime(texto, "%Y-%m-%d").date()
        if not self.id_sesion and f > date.today() and not messagebox.askyesno(
                "Fecha futura", f"La fecha {f:%d/%m/%Y} todavía no ha llegado.\n\n¿Desea guardar la asistencia?"):
            return False
        faltan = [i for i, v in self.estados.items() if v is None]
        if faltan:
            uno = len(faltan) == 1
            if not messagebox.askyesno("Estudiantes sin marcar",
                                       ("Hay 1 estudiante sin marcar." if uno else
                                        f"Hay {len(faltan)} estudiantes sin marcar.") + "\n\n"
                                       + ("¿Desea guardarlo como ausente?" if uno else
                                          "¿Desea guardarlos como ausentes?")):
                return False
            for i in faltan:
                self.marcar(i, "A")
        if self.id_sesion and not database.obtener_sesion(id_g, texto):
            self.id_sesion = None  # Se eliminó en el historial: se guarda como clase nueva
        registros = [(i, v, self._observaciones.get(i, "")) for i, v in self.estados.items()]
        try:
            if self.id_sesion:
                database.guardar_detalle_asistencia(self.id_sesion, registros)
            else:
                self.id_sesion = database.registrar_asistencia(id_g, texto, "", self.usuario_id, registros)
        except database.sqlite3.Error as e:
            messagebox.showerror("Error", f"No se guardó la asistencia.\n\nDetalle: {e}")
            return False
        if not self.id_sesion:
            messagebox.showerror("Error", "Ya existe una clase guardada en esa fecha. Vuelva a abrirla para corregirla.")
            return False
        self.pendiente = False
        self._actualizar()
        self.lbl_aviso.config(text=f"✔  Guardado: {fechas.DIAS[f.weekday()]} {f:%d/%m/%Y}", fg="#1e8449")
        return True
