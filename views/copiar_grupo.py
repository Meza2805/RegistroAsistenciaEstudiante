"""Ventana para crear un grupo a partir de otro: copia el plan y las evaluaciones con fechas nuevas."""
import re
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox

import database
from cuaderno import fechas
from views import tema


def _fecha(texto):
    try:
        return datetime.strptime(texto.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def siguiente_temporada(texto):
    """'XIV' -> 'XV', '14' -> '15'. Vacío si no se reconoce un número."""
    m = re.search(r"\d+|\b[IVXL]+\b", texto or "", re.IGNORECASE)
    if not m:
        return ""
    n = m[0]
    if n.isdigit():
        nuevo = str(int(n) + 1)
    else:
        valores = [{"I": 1, "V": 5, "X": 10, "L": 50}[c] for c in n.upper()]
        total = sum(-v if v < max(valores[i:]) else v for i, v in enumerate(valores)) + 1
        nuevo = ""
        for v, r in ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
            nuevo += r * (total // v)
            total %= v
    return texto[:m.start()] + nuevo + texto[m.end():]


def _corta(f):
    return f"{fechas.DIAS[f.weekday()][:3]} {f:%d/%m/%Y}"


class CopiarGrupo(tk.Toplevel):
    """Al crear, llama a al_crear(id_grupo)."""

    def __init__(self, parent, usuario_id, id_origen, al_crear):
        super().__init__(parent)
        self.usuario_id, self.id_origen, self.al_crear = usuario_id, id_origen, al_crear
        self.origen = next(r for r in database.obtener_todos_grupos() if r[0] == id_origen)
        self.datos = database.obtener_datos_cuaderno(id_origen)
        self.plan = database.obtener_plan(id_origen)
        self.anios = {r[1]: r[0] for r in database.obtener_todos_anios() if r[3] or r[0] == self.origen[16]}
        self.turnos = {f"{r[1]} ({r[2]} - {r[3]})": r[0] for r in database.obtener_todos_turnos()
                       if r[4] or r[0] == self.origen[17]}
        self._fechas_plan = {}
        self._fin = None

        self.title("Copiar grupo")
        self.configure(bg="white")
        self.transient(parent.winfo_toplevel())
        self._construir()
        self._calcular()

        self.update_idletasks()
        w = min(max(980, self.winfo_reqwidth()), self.winfo_screenwidth() - 40)
        h = min(self.winfo_reqheight(), self.winfo_screenheight() - 90)
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+"
                      f"{max(0, (self.winfo_screenheight() - h) // 2 - 30)}")
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.ent_codigo.focus_set()

    # --- interfaz ---
    def _construir(self):
        tk.Label(self, text="Grupo nuevo a partir de otro", bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 12, "bold")).pack(fill="x", ipady=10)
        tk.Label(self, text=f"A partir de:  {database.etiqueta_grupo(self.origen)}", bg="#f1f2f6", fg="#2d3436",
                 font=(tema.FUENTE, 10), anchor="w", padx=25).pack(fill="x", ipady=7)

        pie = tk.Frame(self, bg="white", padx=25, pady=12)
        pie.pack(side="bottom", fill="x")
        self.btn_crear = tk.Button(pie, text="Crear grupo", bg="#27ae60", fg="white",
                                   font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2", padx=20, pady=7,
                                   command=self._crear)
        self.btn_crear.pack(side="left", padx=(0, 10))
        tk.Button(pie, text="Cancelar", bg="#ecf0f1", fg="#2d3436", font=(tema.FUENTE, 10), relief="flat",
                  cursor="hand2", padx=20, pady=7, command=self.destroy).pack(side="left")
        tk.Label(pie, text="No se copian estudiantes, asistencia ni notas.", bg="white", fg="#636e72",
                 font=(tema.FUENTE, 9)).pack(side="left", padx=15)

        cuerpo = tk.Frame(self, bg="white")
        cuerpo.pack(expand=True, fill="both")
        form = tk.Frame(cuerpo, bg="white", padx=25, pady=12)
        form.pack(side="left", fill="y")

        def campo(texto, var, valores=None, ayuda=None, en=None):
            """en: fila compartida (tk.Frame) para poner dos campos lado a lado."""
            form = campo.base if en is None else tk.Frame(en, bg="white")
            if en is not None:
                form.pack(side="left", expand=True, fill="x", padx=(0 if not en.winfo_children()[:-1] else 10, 0))
            tk.Label(form, text=texto, bg="white", font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")
            if valores is None:
                w = tk.Entry(form, textvariable=var, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat",
                             width=36 if en is None else 12)
            else:
                w = ttk.Combobox(form, textvariable=var, values=valores, state="readonly", font=(tema.FUENTE, 10),
                                 width=34 if en is None else 12)
            w.pack(fill="x", pady=(2, 2 if ayuda else 9), ipady=4)
            if ayuda:
                tk.Label(form, text=ayuda, bg="white", fg="#636e72", font=(tema.FUENTE, 9),
                         anchor="w").pack(fill="x", pady=(0, 7))
            return w

        campo.base = form

        def fila():
            f = tk.Frame(form, bg="white")
            f.pack(fill="x")
            return f

        self.var_codigo = tk.StringVar()
        self.var_inicio = tk.StringVar()
        self.var_clases = tk.StringVar(value=str(fechas.clases_del_curso(self.datos) or max(len(self.plan), 1)))
        self.var_sin_clase = tk.StringVar()
        self.var_anio = tk.StringVar(value=self.origen[5])
        self.var_turno = tk.StringVar(
            value=next((k for k, v in self.turnos.items() if v == self.origen[17]), ""))
        self.var_feriados = tk.BooleanVar(value=True)
        self.var_textos = tk.BooleanVar(value=True)

        # La temporada solo aplica a sedes con Cuaderno Docente (CI Nicaragua)
        self.con_temporada = database.grupo_genera_cuaderno(self.id_origen)
        self.var_temporada = tk.StringVar(value=siguiente_temporada(self.origen[19]) if self.con_temporada else "")
        doble = fila() if self.con_temporada else None
        self.ent_codigo = campo("Código de grupo", self.var_codigo, ayuda="Vacío si aún no lo tiene", en=doble)
        if self.con_temporada:
            campo("Temporada", self.var_temporada, ayuda="Ej. XV", en=doble)
        doble = fila()
        campo("Fecha de inicio *", self.var_inicio, ayuda="AAAA-MM-DD", en=doble)
        campo("Cantidad de clases *", self.var_clases, ayuda="Las del curso anterior", en=doble)
        tk.Label(form, text="Días de clase *", bg="white", font=(tema.FUENTE, 9, "bold"), anchor="w").pack(fill="x")
        marco = tk.Frame(form, bg="white")
        marco.pack(fill="x", pady=(0, 7))
        self.vars_dias = {}
        for i, dia in enumerate(fechas.DIAS):
            v = tk.BooleanVar(value=dia in self.datos["dias_clase"])
            tk.Checkbutton(marco, text=dia[:3], variable=v, bg="white", activebackground="white",
                           font=(tema.FUENTE, 9), command=self._calcular).grid(row=0, column=i)
            self.vars_dias[dia] = v
        campo("Otros días sin clase", self.var_sin_clase, ayuda="AAAA-MM-DD, separados por coma")
        doble = fila()
        campo("Año lectivo *", self.var_anio, list(self.anios), en=doble)
        campo("Turno *", self.var_turno, list(self.turnos), en=doble)
        for texto, var in (("Saltar los feriados nacionales", self.var_feriados),
                           ("Copiar los textos del informe (para adaptarlos)", self.var_textos)):
            tk.Checkbutton(form, text=texto, variable=var, bg="white", activebackground="white",
                           font=(tema.FUENTE, 9), command=self._calcular).pack(anchor="w")

        vista = tk.Frame(cuerpo, bg="white")
        vista.pack(side="left", expand=True, fill="both", padx=(0, 25), pady=12)
        self.lbl_resumen = tk.Label(vista, bg="white", font=(tema.FUENTE, 10, "bold"), anchor="w", justify="left")
        self.lbl_resumen.pack(fill="x")
        self.lbl_detalle = tk.Label(vista, bg="white", fg="#636e72", font=(tema.FUENTE, 9), anchor="w",
                                    justify="left", wraplength=560)
        self.lbl_detalle.pack(fill="x", pady=(2, 8))
        tabla = tk.Frame(vista, bg="white")
        tabla.pack(expand=True, fill="both")
        self.tree = ttk.Treeview(tabla, columns=("horas", "antes", "nueva"), show="tree headings", height=14)
        for c, t, w in (("#0", "Plan que se copia", 300), ("horas", "Horas", 55), ("antes", "Antes", 110),
                        ("nueva", "Fecha nueva", 125)):
            self.tree.heading(c, text=t, anchor="w")
            self.tree.column(c, width=w, anchor="w", stretch=c == "#0")
        sb = ttk.Scrollbar(tabla, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", expand=True, fill="both")

        self.var_inicio.trace_add("write", self._cambio_inicio)
        for var in (self.var_clases, self.var_sin_clase):
            var.trace_add("write", self._calcular)

    def _cambio_inicio(self, *_):
        inicio = _fecha(self.var_inicio.get())
        if inicio and str(inicio.year) in self.anios:
            self.var_anio.set(str(inicio.year))
        self._calcular()

    # --- cálculo de fechas ---
    def _leer(self):
        """(inicio, dias, clases, sin_clase, error)"""
        inicio = _fecha(self.var_inicio.get())
        dias = [d for d, v in self.vars_dias.items() if v.get()]
        texto = self.var_clases.get().strip()
        clases = int(texto) if texto.isdecimal() and 0 < int(texto) <= 300 else None
        partes = [p for p in re.split(r"[,;\s]+", self.var_sin_clase.get()) if p]
        sin_clase = {_fecha(p) for p in partes}
        error = ("Escriba la fecha de inicio con el formato AAAA-MM-DD." if not inicio else
                 "Marque los días de clase." if not dias else
                 "La cantidad de clases debe ser un número entre 1 y 300." if not clases else
                 "Hay una fecha inválida en «Otros días sin clase»." if None in sin_clase else None)
        return inicio, dias, clases, sin_clase, error

    def _calcular(self, *_):
        inicio, dias, clases, sin_clase, error = self._leer()
        nuevas, omitidas = [], {}
        if not error:
            nuevas, omitidas = fechas.calendario(inicio, dias, clases, sin_clase, self.var_feriados.get())
            if len(nuevas) < clases:
                error = "No hay suficientes días de clase para esa cantidad."
        antes = [_fecha(p[5] or "") for p in self.plan]
        asignadas = [None] * len(self.plan) if error else fechas.repartir(
            antes, [s["fecha"] for s in self.datos["sesiones"]],
            (self.datos.get("fecha_inicio"), self.datos.get("fecha_fin")), nuevas)
        self._fechas_plan = {p[0]: f.isoformat() if f else None for p, f in zip(self.plan, asignadas)}
        self._fin = None if error else nuevas[-1]

        if error:
            self.lbl_resumen.config(text="Vista previa", fg="#2d3436")
            self.lbl_detalle.config(text=error)
        else:
            self.lbl_resumen.config(text=f"Del {_corta(nuevas[0])} al {_corta(nuevas[-1])}  ·  {len(nuevas)} clases",
                                    fg="#1e8449")
            self.lbl_detalle.config(text="Se omiten: " + ", ".join(
                f"{_corta(f)} ({m})" for f, m in omitidas.items()) if omitidas else "No cae ningún día sin clase.")
        self._pintar(antes, asignadas)

    def _pintar(self, antes, asignadas):
        self.tree.delete(*self.tree.get_children())
        evaluaciones = database.obtener_evaluaciones(self.id_origen)
        for id_u, numero, nombre in database.obtener_unidades(self.id_origen):
            n = sum(1 for e in evaluaciones if e[1] == id_u)
            self.tree.insert("", "end", iid=f"u{id_u}", open=True,
                             text=f"Unidad {numero}: {nombre}")
            self.tree.item(f"u{id_u}", values=("", "", f"{n} evaluación" if n == 1 else f"{n} evaluaciones"))
        for p, a, f in zip(self.plan, antes, asignadas):
            self.tree.insert(f"u{p[1]}", "end", text=p[3], values=(
                f"{p[4]:g}" if p[4] is not None else "", f"{a:%d/%m/%Y}" if a else "-", _corta(f) if f else "-"))

    # --- crear ---
    def _crear(self):
        inicio, dias, _, _, error = self._leer()
        codigo, temporada = self.var_codigo.get().strip(), self.var_temporada.get().strip()
        id_anio, id_turno = self.anios.get(self.var_anio.get()), self.turnos.get(self.var_turno.get())
        self._calcular()
        if not error and not self._fin:
            error = self.lbl_detalle.cget("text")
        elif not error and not (id_anio and id_turno):
            error = "Seleccione el año lectivo y el turno."
        if error:
            messagebox.showwarning("Revise los datos", error, parent=self)
            return
        en_uso = database.grupo_con_codigo(codigo)
        if en_uso:
            messagebox.showerror("Código repetido", f"El código {codigo} ya lo usa otro grupo:\n{en_uso}", parent=self)
            return
        if database.verificar_duplicado_grupo(self.origen[14], self.origen[15], id_anio, id_turno,
                                              codigo=codigo, temporada=temporada):
            messagebox.showerror("Duplicado", "Ya existe un grupo de este curso en ese año y turno.\n\nEscriba el código"
                                 + (" o la temporada" if self.con_temporada else "") + " del grupo nuevo.", parent=self)
            return
        try:
            id_nuevo = database.copiar_grupo(
                self.id_origen, id_anio, id_turno, codigo, temporada, inicio.isoformat(), self._fin.isoformat(),
                ",".join(dias), self._fechas_plan, self.var_textos.get(), self.usuario_id)
        except database.sqlite3.Error as e:
            messagebox.showerror("Error", f"No se creó el grupo ni se guardó ningún cambio.\n\nDetalle: {e}",
                                 parent=self)
            return
        self.destroy()
        nombre = database.etiqueta_grupo(next(r for r in database.obtener_todos_grupos() if r[0] == id_nuevo))
        messagebox.showinfo("Grupo creado", f"Se creó con su plan y sus evaluaciones:\n{nombre}\n\n"
                            "Siguiente paso: inscriba a los estudiantes en la pestaña Inscripciones.")
        self.al_crear(id_nuevo)
