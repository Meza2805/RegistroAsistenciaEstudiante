"""
Pestañas de Grupos para Calificaciones y Cuaderno Docente (INATEC).

- CalificacionesTab: unidades, evaluaciones por unidad y notas de cada estudiante.
- CuadernoTab: datos que exige el Cuaderno Docente para grupos de sedes marcadas
  (p. ej. CI Nicaragua), revisión de faltantes y generación del Excel oficial.
"""
import os
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox, filedialog

import database
from cuaderno import generador, minimos
from views import tema, ui
from views.permisos import tiene_permiso, verificar_permiso
from views.ui import numero, pedir, validar_fecha

NIVELES_FORMACION = ["Bachillerato Técnico", "Técnico General", "Técnico Especialista",
                     "Habilitación", "Complementación", "Especialización"]

# =============================================================================
# BASE: SELECTOR DE GRUPO + GESTIÓN DE UNIDADES
# =============================================================================

class _BaseGrupoTab(tk.Frame):
    solo_cuaderno = False

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="white")
        self.usuario_id = usuario_id
        barra = tk.Frame(self, bg="white", padx=16, pady=12)
        barra.pack(fill="x")
        self.grupo = ui.SelectorGrupo(barra, self._grupo_elegido, solo_cuaderno=self.solo_cuaderno)
        self.grupo.pack(side="left")
        self.lbl_estado = tk.Label(barra, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 10))
        self.lbl_estado.pack(side="left", padx=14)
        self.contenido = tk.Frame(self, bg="white")
        self.contenido.pack(expand=True, fill="both")

    def refrescar(self, seleccionar=None):
        self.grupo.refrescar(seleccionar)
        self.cargar()

    def _grupo_elegido(self):
        ui.Sesion.grupo = self.id_grupo()
        self.cargar()

    def id_grupo(self):
        return self.grupo.id()

    def cargar(self):
        raise NotImplementedError

    def cargar_unidades(self):
        self.cargar()

    def _puede_editar(self):
        return verificar_permiso(self.usuario_id, "grupos", "editar")

    # --- Unidades (compartidas entre calificaciones y plan calendario) ---
    def nueva_unidad(self):
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return
        siguiente = max([u[1] for u in database.obtener_unidades(id_g)] or [0]) + 1
        datos = pedir(self, "Nueva Unidad Didáctica",
                      [("numero", "Número de unidad *", "numero", siguiente, None),
                       ("nombre", "Nombre de la unidad *", "texto", "", "Ej. Fundamentos de Java")],
                      validar=self._validar_unidad)
        if not datos:
            return
        if not database.guardar_unidad(id_g, int(datos["numero"]), datos["nombre"]):
            messagebox.showerror("Duplicado", f"Ya existe la unidad número {int(datos['numero'])}.")
        self.cargar_unidades()

    def editar_unidad(self, id_unidad):
        if not self._puede_editar():
            return
        u = next((u for u in database.obtener_unidades(self.id_grupo()) if u[0] == id_unidad), None)
        if not u:
            return
        datos = pedir(self, "Editar Unidad Didáctica",
                      [("numero", "Número de unidad *", "numero", u[1], None),
                       ("nombre", "Nombre de la unidad *", "texto", u[2], None)],
                      validar=self._validar_unidad)
        if not datos:
            return
        if not database.guardar_unidad(self.id_grupo(), int(datos["numero"]), datos["nombre"], id_unidad):
            messagebox.showerror("Duplicado", f"Ya existe la unidad número {int(datos['numero'])}.")
        self.cargar_unidades()

    def eliminar_unidad(self, id_unidad):
        if not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        if messagebox.askyesno("Eliminar unidad",
                               "Se eliminará la unidad con sus actividades del plan, evaluaciones y NOTAS.\n"
                               "¿Desea continuar?", icon="warning"):
            database.eliminar_unidad(id_unidad)
            self.cargar_unidades()

    @staticmethod
    def _validar_unidad(d):
        if d["numero"] is None or d["numero"] < 1 or not float(d["numero"]).is_integer():
            return "El número de unidad debe ser un entero positivo."
        if not d["nombre"]:
            return "El nombre de la unidad es obligatorio."
        return None


# =============================================================================
# CALIFICACIONES
# =============================================================================

class CalificacionesTab(_BaseGrupoTab):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, usuario_id)
        self._edita = tiene_permiso(usuario_id, "grupos", "editar")
        self._evaluaciones = []
        self._editor = self._celda = None
        panel = tk.Frame(self.contenido, bg="white")
        panel.pack(expand=True, fill="both", padx=16, pady=(0, 16))
        panel.rowconfigure(0, weight=1)
        panel.columnconfigure(1, weight=1)

        # Izquierda: unidades y evaluaciones
        izq = tk.Frame(panel, bg="white")
        izq.grid(row=0, column=0, sticky="nsew", padx=(0, 20))
        cab = tk.Frame(izq, bg="white")
        cab.pack(fill="x", pady=(0, 8))
        ui.etiqueta(cab, "Evaluaciones", font=(tema.FUENTE, 11, "bold")).pack(side="left")
        self.lbl_puntos = tk.Label(cab, bg="white", font=(tema.FUENTE, 10, "bold"))
        self.lbl_puntos.pack(side="right")
        pie = tk.Frame(izq, bg="white")
        pie.pack(side="bottom", fill="x", pady=(10, 0))
        ui.Boton(pie, "＋ Unidad", self.nueva_unidad, padx=10).pack(side="left", padx=(0, 6))
        ui.Boton(pie, "＋ Evaluación", self._nueva_evaluacion, padx=10).pack(side="left", padx=(0, 6))
        self.btn_quitar = ui.Boton(pie, "Eliminar", self._eliminar_sel, "peligro", padx=10)
        self.btn_quitar.pack(side="right")
        self.btn_editar = ui.Boton(pie, "Editar", self._editar_sel, padx=10)
        self.btn_editar.pack(side="right", padx=(0, 6))
        self.tree_ev = ttk.Treeview(izq, columns=("puntos",), show="tree headings", height=14, selectmode="browse")
        self.tree_ev.heading("#0", text="Unidad / Evaluación", anchor="w")
        self.tree_ev.heading("puntos", text="Puntos")
        self.tree_ev.column("#0", width=tema.px(280))
        self.tree_ev.column("puntos", width=tema.px(65), anchor="center")
        self.tree_ev.pack(expand=True, fill="both")
        self.tree_ev.bind("<Double-1>", lambda e: (self._editar_sel(), "break")[1])
        self.tree_ev.bind("<<TreeviewSelect>>", lambda e: self._sel_ev())

        # Derecha: notas
        der = tk.Frame(panel, bg="white")
        der.grid(row=0, column=1, sticky="nsew")
        cab = tk.Frame(der, bg="white")
        cab.pack(fill="x", pady=(0, 8))
        ui.etiqueta(cab, "Notas", font=(tema.FUENTE, 11, "bold")).pack(side="left")
        ui.ayuda(cab, "Clic en una celda para escribir. Enter guarda y baja."
                 if self._edita else "Su rol solo permite consultarlas.").pack(side="left", padx=12)
        marco = tk.Frame(der, bg="white")
        marco.pack(expand=True, fill="both")
        self.tree_notas = ttk.Treeview(marco, show="headings", selectmode="browse")
        sy = ttk.Scrollbar(marco, orient="vertical", command=self.tree_notas.yview)
        sx = ttk.Scrollbar(marco, orient="horizontal", command=self.tree_notas.xview)

        def mover(barra):
            def f(a, b):
                barra.set(a, b)
                self._colocar_editor()
            return f
        self.tree_notas.configure(yscrollcommand=mover(sy), xscrollcommand=mover(sx))
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.tree_notas.pack(expand=True, fill="both")
        self.tree_notas.tag_configure("retirado", foreground="#7b8790", background="#f4f4f4")
        self.tree_notas.tag_configure("par", background="#f8fafb")
        self.tree_notas.bind("<ButtonRelease-1>", self._clic_celda)
        self._sel_ev()
        self.refrescar()

    def _sel_ev(self):
        for b in (self.btn_editar, self.btn_quitar):
            b.habilitar(bool(self.tree_ev.selection()))

    def cargar(self):
        self._cerrar_editor()
        self.tree_ev.delete(*self.tree_ev.get_children())
        self.tree_notas.delete(*self.tree_notas.get_children())
        self._sel_ev()
        id_g = self.id_grupo()
        if not id_g:
            self.lbl_estado.config(text="No hay grupos activos.")
            self.lbl_puntos.config(text="")
            return
        self.lbl_estado.config(text="")
        unidades = database.obtener_unidades(id_g)
        self._evaluaciones = database.obtener_evaluaciones(id_g)
        total = 0
        for id_u, num, nombre in unidades:
            evs = [e for e in self._evaluaciones if e[1] == id_u]
            puntos_u = sum(e[4] for e in evs)
            total += puntos_u
            nodo = self.tree_ev.insert("", "end", iid=f"u{id_u}", text=f"Unidad {generador.romano(num)}: {nombre}",
                                       values=(f"{puntos_u:g}",), open=True)
            for id_ev, _, _, nom_ev, pts in evs:
                self.tree_ev.insert(nodo, "end", iid=f"e{id_ev}", text=nom_ev, values=(f"{pts:g}",))
        self.lbl_puntos.config(text=f"{total:g} de 100 puntos", fg=tema.EXITO if abs(total - 100) < 0.01 else tema.AVISO)

        # Grilla de notas: cada columna es tan ancha como su título
        fuente = tkfont.Font(root=self, font=(tema.FUENTE, 9, "bold"))
        self.tree_notas["columns"] = ["est"] + [f"e{e[0]}" for e in self._evaluaciones] + ["total"]
        self.tree_notas.heading("est", text="Estudiante", anchor="w")
        self.tree_notas.column("est", width=tema.px(250), anchor="w", stretch=not self._evaluaciones)
        for id_ev, _, num, nom, pts in self._evaluaciones:
            texto = f"{generador.romano(num)}. {nom} ({pts:g})"
            self.tree_notas.heading(f"e{id_ev}", text=texto)
            self.tree_notas.column(f"e{id_ev}", width=max(tema.px(80), min(tema.px(240), fuente.measure(texto) + 30)), anchor="center",
                                   stretch=True)
        self.tree_notas.heading("total", text="Total")
        self.tree_notas.column("total", width=tema.px(70), anchor="center", stretch=False)

        notas = database.obtener_calificaciones(id_g)
        for i, r in enumerate(database.obtener_estudiantes_de_grupo(id_g)):
            id_est, activo = r[1], r[7]
            valores = [f"{r[4]}, {r[3]}" + ("" if activo else "  (retirado)")]
            for e in self._evaluaciones:
                n = notas.get((e[0], id_est))
                valores.append("" if n is None else f"{n:g}")
            self.tree_notas.insert("", "end", iid=str(id_est), values=valores + [""],
                                   tags=("retirado",) if not activo else ("par",) if i % 2 else ())
            self._poner_total(id_est)

    def _poner_total(self, id_est):
        puestas = [numero(self.tree_notas.set(str(id_est), f"e{e[0]}")) for e in self._evaluaciones]
        puestas = [n for n in puestas if n is not None]
        # Sin notas no es lo mismo que 0
        self.tree_notas.set(str(id_est), "total", f"{sum(puestas):g}" if puestas else "")

    # --- Evaluaciones ---
    def _unidad_seleccionada(self):
        sel = self.tree_ev.selection()
        if not sel:
            return None
        iid = sel[0] if sel[0].startswith("u") else self.tree_ev.parent(sel[0])
        return int(iid[1:])

    def _validar_eval(self, d):
        if not d["nombre"]:
            return "El nombre de la evaluación es obligatorio."
        if d["puntos"] is None or d["puntos"] <= 0:
            return "Los puntos deben ser mayores que cero."
        return None

    def _nueva_evaluacion(self):
        if not self.id_grupo() or not self._puede_editar():
            return
        id_u = self._unidad_seleccionada()
        if not id_u:
            messagebox.showwarning("Atención", "Elija primero la unidad (o cree una con «＋ Unidad»).")
            return
        datos = pedir(self, "Nueva Evaluación",
                      [("nombre", "Nombre *", "texto", "", "Ej. Reto 1: Sistema de Registro"),
                       ("puntos", "Puntos *", "numero", None, None)], validar=self._validar_eval)
        if datos:
            database.guardar_evaluacion(id_u, datos["nombre"], datos["puntos"])
            self.cargar()

    def _editar_sel(self):
        sel = self.tree_ev.selection()
        if not sel:
            return
        if sel[0].startswith("u"):
            self.editar_unidad(int(sel[0][1:]))
            return
        if not self._puede_editar():
            return
        id_ev = int(sel[0][1:])
        ev = next(e for e in self._evaluaciones if e[0] == id_ev)
        datos = pedir(self, "Editar Evaluación",
                      [("nombre", "Nombre *", "texto", ev[3], None),
                       ("puntos", "Puntos *", "numero", ev[4], None)], validar=self._validar_eval)
        if datos:
            database.guardar_evaluacion(ev[1], datos["nombre"], datos["puntos"], id_ev)
            self.cargar()

    def _eliminar_sel(self):
        sel = self.tree_ev.selection()
        if not sel:
            return
        if sel[0].startswith("u"):
            self.eliminar_unidad(int(sel[0][1:]))
            return
        if not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        if messagebox.askyesno("Eliminar evaluación", "Se eliminará la evaluación y todas sus notas. ¿Continuar?",
                               icon="warning"):
            database.eliminar_evaluacion(int(sel[0][1:]))
            self.cargar()

    # --- Edición de notas en la grilla ---
    def _clic_celda(self, event):
        fila, col = self.tree_notas.identify_row(event.y), self.tree_notas.identify_column(event.x)
        if fila and col and self.tree_notas.identify_region(event.x, event.y) == "cell":
            self._editar_celda(fila, self.tree_notas["columns"][int(col[1:]) - 1])

    def _editar_celda(self, fila, columna):
        if self._editor and not self._guardar_celda():
            return
        if not self._edita or not columna.startswith("e") or columna == "est":
            return
        self.tree_notas.see(fila)
        self.tree_notas.selection_set(fila)
        self._celda = fila, columna
        self._editor = tk.Entry(self.tree_notas, justify="center", font=(tema.FUENTE, 11), relief="flat",
                                highlightthickness=2, highlightcolor=tema.PRIMARIO, highlightbackground=tema.PRIMARIO)
        self._editor.insert(0, self.tree_notas.set(fila, columna))
        self._editor.select_range(0, tk.END)
        self._colocar_editor()
        self._editor.focus_set()
        for tecla, paso in (("<Return>", 1), ("<KP_Enter>", 1), ("<Down>", 1), ("<Up>", -1)):
            self._editor.bind(tecla, lambda e, p=paso: self._mover_editor(p))
        self._editor.bind("<Escape>", lambda e: self._cerrar_editor())
        self._editor.bind("<FocusOut>", lambda e: self._guardar_celda(avisar=False))

    def _colocar_editor(self):
        """El campo sigue a su celda al desplazar la tabla."""
        if self._editor:
            caja = self.tree_notas.bbox(*self._celda)
            if caja:
                self._editor.place(x=caja[0], y=caja[1], width=caja[2], height=caja[3])
            else:
                self._editor.place_forget()

    def _mover_editor(self, paso):
        if not self._editor:
            return "break"
        fila, columna = self._celda
        if self._guardar_celda():
            siguiente = self.tree_notas.next(fila) if paso > 0 else self.tree_notas.prev(fila)
            if siguiente:
                self._editar_celda(siguiente, columna)
        return "break"

    def _cerrar_editor(self):
        editor, self._editor = self._editor, None  # Antes de destruirlo: pierde el foco y volvería a guardar
        if editor:
            editor.destroy()

    def _guardar_celda(self, avisar=True):
        """Guarda la celda abierta. False si la nota no es válida (sin avisar, se descarta)."""
        if not self._editor:
            return True
        fila, columna = self._celda
        texto, id_ev = self._editor.get().strip(), int(columna[1:])
        maximo = next(e[4] for e in self._evaluaciones if e[0] == id_ev)
        try:
            nota = numero(texto)
            valida = nota is None or 0 <= nota <= maximo
        except ValueError:
            valida = False
        cambia = valida and self.tree_notas.set(fila, columna) != ("" if nota is None else f"{nota:g}")
        if cambia:
            valida = database.guardar_calificacion(id_ev, int(fila), nota)
        if not valida and avisar:
            messagebox.showerror("Nota inválida", f"«{texto}» no es una nota válida.\n\nEscriba un número entre 0 y "
                                 f"{maximo:g}, o déjela vacía para borrarla.")
            if self._editor:
                self._editor.focus_set()
            return False
        self._cerrar_editor()
        if cambia and valida:
            self.tree_notas.set(fila, columna, "" if nota is None else f"{nota:g}")
            self._poner_total(int(fila))
        return bool(valida)


# =============================================================================
# CUADERNO DOCENTE
# =============================================================================

class CuadernoTab(_BaseGrupoTab):
    solo_cuaderno = True

    CAMPOS_GENERALES = [  # clave, etiqueta, tipo, ayuda
        ("centro_tecnologico", "Centro tecnológico *", "texto", ""),
        ("nivel_formacion", "Nivel de competencia / Modo de formación *", "combo", ""),
        ("carrera_curso", "Carrera técnica / Curso *", "texto", ""),
        ("modulo_formativo", "Módulo formativo / Asignatura *", "texto", ""),
        ("codigo_grupo", "Código de grupo *", "texto", "Ej. CCA-0161-07-2026"),
        ("carga_horaria", "Carga horaria (horas) *", "numero", ""),
        ("fecha_inicio", "Fecha de inicio *", "fecha", "AAAA-MM-DD"),
        ("fecha_fin", "Fecha de finalización *", "fecha", "AAAA-MM-DD"),
        ("docente", "Docente / Facilitador *", "texto", ""),
        ("horario", "Horario", "texto", "Ej. 6:00 PM - 8:00 PM"),
        ("lugar_realizacion", "Lugar de realización", "texto", ""),
        ("aula", "Aula", "texto", ""),
        ("sector", "Sector", "texto", "Ej. Comercio y Servicio"),
        ("nota_minima", "Nota mínima de aprobación", "numero", ""),
    ]
    CONCLUSIONES = [
        ("concl_programacion", "1. Conclusiones sobre el cumplimiento de la programación"),
        ("concl_asistencia", "2. Conclusiones sobre la asistencia y retención"),
        ("concl_rendimiento", "3. Conclusiones sobre el aprendizaje y rendimiento académico"),
        ("concl_incidencias", "4. Conclusiones e incidencias generales"),
        ("propuestas_mejora", "5. Propuestas de mejora"),
    ]
    PREGUNTAS = [
        ("val_material", "¿Recibió con anticipación el material para su programación y planificación?"),
        ("val_fungible", "¿Recibió a tiempo el material fungible para las clases prácticas?"),
        ("val_ambientes", "¿Contó con la disponibilidad de los ambientes didácticos para las prácticas?"),
        ("val_condiciones", "¿El ambiente didáctico cuenta con las condiciones para realizar las prácticas?"),
        ("val_asesoria", "¿Recibió asesoría técnica/metodológica?"),
        ("val_estructura", "¿Considera que la estructura del módulo formativo es asertiva?"),
    ]

    def __init__(self, parent, usuario_id):
        super().__init__(parent, usuario_id)
        self._inicial = {}  # Valores guardados de los formularios, para saber si hay cambios
        self.aviso_vacio = tk.Label(
            self.contenido, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 11), justify="center",
            text="No hay grupos de sedes que requieran el Cuaderno Docente.\n\n"
                 "Marque «Genera Cuaderno Docente (INATEC)» en Configuración → Sedes\n"
                 "para la sede correspondiente (por ejemplo, CI Nicaragua).")
        self.sub = ttk.Notebook(self.contenido)
        self.tab_datos, self.tab_plan, self.tab_informe, self.tab_generar = (tk.Frame(self.sub, bg="white")
                                                                             for _ in range(4))
        for tab, texto in ((self.tab_datos, "1. Datos generales"), (self.tab_plan, "2. Plan calendario"),
                           (self.tab_informe, "3. Informe y valoración"), (self.tab_generar, "4. Revisar y generar")):
            self.sub.add(tab, text=texto)
        self._build_datos()
        self._build_plan()
        self._build_informe()
        self._build_generar()
        self.sub.bind("<<NotebookTabChanged>>", self._cambio_paso)
        self.refrescar()

    # --- cambios sin guardar ---
    def _formulario(self):
        """Lo que hay escrito en los pasos 1 y 3."""
        v = {k: var.get().strip() for k, (var, _) in self._vars_datos.items()}
        v.update({f"dia {d}": bool(var.get()) for d, var in self._vars_dias.items()})
        informe = {k: t.get("1.0", tk.END).strip() for k, t in self._txt_concl.items()}
        informe.update({k: var.get() for k, var in self._vars_val.items()})
        informe.update(puntaje=self.var_puntaje.get(), f1=self.var_fecha_informe.get().strip(),
                       f2=self.var_fecha_val.get().strip())
        return {"datos": v, "informe": informe}

    def puede_salir(self):
        """Ofrece guardar lo escrito. False si el docente decide quedarse o un dato no es válido."""
        actual = self._formulario()
        cambiados = [k for k in actual if self._inicial and actual[k] != self._inicial[k]]
        if not cambiados:
            return True
        r = messagebox.askyesnocancel("Cuaderno sin guardar",
                                      "Hay cambios sin guardar en el Cuaderno Docente.\n\n¿Desea guardarlos?")
        if r is None:
            return False
        if r:
            return all([self._guardar_datos() if k == "datos" else self._guardar_informe() for k in cambiados])
        self._inicial = actual
        return True

    def refrescar_si_no_hay_cambios(self):
        if not self._inicial or self._formulario() == self._inicial:
            self.refrescar()

    def _grupo_elegido(self):
        nuevo = self.id_grupo()
        self.grupo.poner(self._cargado)  # Lo pendiente se guarda en el grupo que está en pantalla
        if self.puede_salir():
            self.grupo.poner(nuevo)
            super()._grupo_elegido()

    def _cambio_paso(self, _evento=None):
        if self.sub.index("current") == 3 and self.id_grupo():
            self._revisar()

    def _pie(self, tab, texto, comando):
        """Botón de guardar siempre a la vista, fuera de la zona que se desplaza."""
        pie = tk.Frame(tab, bg="white", padx=20, pady=10)
        pie.pack(side="bottom", fill="x")
        ui.Boton(pie, texto, comando, "exito").pack(side="left")

    # --- 1. Datos generales ---
    def _build_datos(self):
        self._pie(self.tab_datos, "Guardar datos generales", self._guardar_datos)
        form = tk.Frame(ui.desplazable(self.tab_datos), bg="white", padx=12, pady=12)
        form.pack(fill="both")
        self._vars_datos = {}
        for i, (clave, etiqueta, tipo, ayuda) in enumerate(self.CAMPOS_GENERALES):
            fila, col = divmod(i, 2)
            celda = tk.Frame(form, bg="white")
            celda.grid(row=fila, column=col, sticky="ew", padx=10, pady=5)
            cab = tk.Frame(celda, bg="white")
            cab.pack(fill="x", pady=(0, 3))
            ui.etiqueta(cab, etiqueta).pack(side="left")
            ui.ayuda(cab, ayuda).pack(side="right")
            var = tk.StringVar()
            if tipo == "combo":
                ttk.Combobox(celda, textvariable=var, values=NIVELES_FORMACION).pack(fill="x")
            else:
                ui.entrada(celda, textvariable=var, font=(tema.FUENTE, 10), bd=5).pack(fill="x")
            self._vars_datos[clave] = (var, tipo)
        form.columnconfigure((0, 1), weight=1, uniform="c")

        dias = tk.Frame(form, bg="white")
        dias.grid(row=len(self.CAMPOS_GENERALES) // 2 + 1, column=0, columnspan=2, sticky="w", padx=10, pady=8)
        ui.etiqueta(dias, "Días de clase").pack(side="left", padx=(0, 8))
        self._vars_dias = {}
        for dia in generador.DIAS:
            self._vars_dias[dia] = tk.BooleanVar(self)
            ui.casilla(dias, dia, self._vars_dias[dia]).pack(side="left", padx=(0, 6))

    def _guardar_datos(self):
        """True si quedó guardado."""
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return False
        datos = {}
        for clave, (var, tipo) in self._vars_datos.items():
            texto = var.get().strip()
            if tipo == "numero":
                try:
                    datos[clave] = numero(texto)
                except ValueError:
                    messagebox.showerror("Dato inválido", f"«{texto}» no es un número válido.")
                    return False
            elif tipo == "fecha":
                error = validar_fecha(texto)
                if error:
                    messagebox.showerror("Dato inválido", error)
                    return False
                datos[clave] = texto or None
            else:
                datos[clave] = texto or None
        if datos["fecha_inicio"] and datos["fecha_fin"] and datos["fecha_fin"] < datos["fecha_inicio"]:
            messagebox.showerror("Fechas", "La fecha de finalización es anterior a la de inicio.")
            return False
        en_uso = database.grupo_con_codigo(datos["codigo_grupo"], id_g)
        if en_uso:
            messagebox.showerror("Código repetido", f"El código {datos['codigo_grupo']} ya lo usa otro grupo:\n{en_uso}")
            return False
        datos["dias_clase"] = ",".join(d for d, v in self._vars_dias.items() if v.get())
        database.guardar_cuaderno(id_g, datos, self.usuario_id)
        self._guardado("datos")
        return True

    def _guardado(self, parte):
        self._inicial[parte] = self._formulario()[parte]
        self.lbl_estado.config(text="")
        self._cargar_plan()  # La carga horaria se compara con las horas del plan
        ui.avisar(self, "Datos generales guardados" if parte == "datos" else "Informe y valoración guardados")

    # --- 2. Plan calendario ---
    def _build_plan(self):
        bar = tk.Frame(self.tab_plan, bg="white", padx=16, pady=12)
        bar.pack(fill="x")
        ui.Boton(bar, "＋ Actividad", self._nueva_actividad, "primario").pack(side="left", padx=(0, 8))
        ui.Boton(bar, "＋ Unidad", self.nueva_unidad).pack(side="left")
        self.lbl_horas = tk.Label(bar, text="", bg="white", font=(tema.FUENTE, 10, "bold"))
        self.lbl_horas.pack(side="right")
        pie = tk.Frame(self.tab_plan, bg="white", padx=16, pady=12)
        pie.pack(side="bottom", fill="x")
        self.btn_plan = ui.Boton(pie, "Editar", self._editar_plan), ui.Boton(pie, "Eliminar", self._eliminar_plan,
                                                                              "peligro")
        self.btn_plan[0].pack(side="left")
        self.btn_plan[1].pack(side="right")
        marco = tk.Frame(self.tab_plan, bg="white")
        marco.pack(expand=True, fill="both", padx=16)
        cols = ("horas", "fecha", "impartida", "incidencias", "estrategia")
        self.tree_plan = ttk.Treeview(marco, columns=cols, show="tree headings", selectmode="browse")
        sb = ttk.Scrollbar(marco, orient="vertical", command=self.tree_plan.yview)
        self.tree_plan.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree_plan.heading("#0", text="Unidad / Actividad", anchor="w")
        self.tree_plan.column("#0", width=tema.px(330))
        for col, t, w in zip(cols, ("Horas", "Fecha", "¿Impartida?", "Incidencias", "Estrategia de recuperación"),
                             (70, 105, 100, 220, 220)):
            lado = "center" if w < 105 else "w"
            self.tree_plan.heading(col, text=t, anchor=lado)
            self.tree_plan.column(col, width=tema.px(w), minwidth=tema.px(min(w, 120)), anchor=lado, stretch=w > 105)
        self.tree_plan.pack(side="left", expand=True, fill="both")
        self.tree_plan.bind("<Double-1>", lambda e: (self._editar_plan(), "break")[1])
        self.tree_plan.bind("<<TreeviewSelect>>", lambda e: self._sel_plan())

    def _sel_plan(self):
        for b in self.btn_plan:
            b.habilitar(bool(self.tree_plan.selection()))

    def cargar_unidades(self):
        self._cargar_plan()  # Sin tocar lo que esté escrito en los otros pasos

    def _campos_actividad(self, a=None):
        unidades = database.obtener_unidades(self.id_grupo())
        self._unidades_combo = {f"Unidad {generador.romano(n)}: {nom}": i for i, n, nom in unidades}
        actual = next((k for k, v in self._unidades_combo.items() if a and v == a[1]), None)
        return [("unidad", "Unidad *", "combo", actual or next(iter(self._unidades_combo), ""),
                 list(self._unidades_combo)),
                ("actividad", "Actividad *", "texto", a[3] if a else "", "Ej. A1. Configuración del entorno"),
                [("horas", "Horas asignadas", "numero", a[4] if a else None, None),
                 ("fecha", "Fecha programada", "fecha", a[5] if a else "", "AAAA-MM-DD")],
                ("impartida", "¿Se impartió en la fecha programada?", "sino", a[6] if a else None, None),
                ("incidencias", "Descripción de las incidencias", "area", a[7] if a else "", None),
                ("estrategia", "Estrategia de recuperación", "area", a[8] if a else "", None)]

    @staticmethod
    def _validar_actividad(d):
        if not d["unidad"]:
            return "Seleccione la unidad."
        if not d["actividad"]:
            return "Describa la actividad."
        if d["horas"] is not None and d["horas"] < 0:
            return "Las horas no pueden ser negativas."
        return None

    def _nueva_actividad(self):
        if not self.id_grupo() or not self._puede_editar():
            return
        if not database.obtener_unidades(self.id_grupo()):
            messagebox.showwarning("Atención", "Primero cree una unidad con «＋ Unidad».")
            return
        d = pedir(self, "Nueva Actividad", self._campos_actividad(), self._validar_actividad)
        if d:
            database.guardar_actividad(self._unidades_combo[d["unidad"]], d["actividad"], d["horas"], d["fecha"],
                                       d["impartida"], d["incidencias"], d["estrategia"])
            self._cargar_plan()

    def _editar_plan(self):
        sel = self.tree_plan.selection()
        if not sel:
            return
        if sel[0].startswith("u"):
            self.editar_unidad(int(sel[0][1:]))
            return
        if not self._puede_editar():
            return
        id_act = int(sel[0][1:])
        a = next(p for p in database.obtener_plan(self.id_grupo()) if p[0] == id_act)
        d = pedir(self, "Editar Actividad", self._campos_actividad(a), self._validar_actividad)
        if d:
            database.guardar_actividad(self._unidades_combo[d["unidad"]], d["actividad"], d["horas"], d["fecha"],
                                       d["impartida"], d["incidencias"], d["estrategia"], id_act)
            self._cargar_plan()

    def _eliminar_plan(self):
        sel = self.tree_plan.selection()
        if not sel:
            return
        if sel[0].startswith("u"):
            self.eliminar_unidad(int(sel[0][1:]))
            return
        if verificar_permiso(self.usuario_id, "grupos", "eliminar") and \
                messagebox.askyesno("Eliminar actividad", "¿Eliminar la actividad seleccionada?"):
            database.eliminar_actividad(int(sel[0][1:]))
            self._cargar_plan()

    # --- 3. Informe Memoria y Valoración ---
    def _build_informe(self):
        self._pie(self.tab_informe, "Guardar informe y valoración", self._guardar_informe)
        form = tk.Frame(ui.desplazable(self.tab_informe), bg="white", padx=22, pady=14)
        form.pack(fill="both")
        fila = tk.Frame(form, bg="white")
        fila.pack(fill="x")
        ui.etiqueta(fila, "Informe Memoria", font=(tema.FUENTE, 12, "bold")).pack(side="left")
        ui.Boton(fila, "Proponer borrador", self._proponer_borrador).pack(side="right")
        ui.ayuda(form, "El borrador redacta las conclusiones con las cifras del grupo. Complete lo que quede entre "
                 "[corchetes].").pack(fill="x", pady=(0, 4))
        self._txt_concl = {}
        for clave, etiqueta in self.CONCLUSIONES:
            ui.etiqueta(form, etiqueta).pack(fill="x", pady=(8, 3))
            self._txt_concl[clave] = ui.area(form)
            self._txt_concl[clave].pack(fill="x")

        def campo_fecha(texto):
            f = tk.Frame(form, bg="white")
            f.pack(fill="x", pady=(12, 0))
            ui.etiqueta(f, texto).pack(side="left")
            var = tk.StringVar()
            ui.entrada(f, textvariable=var, width=12, font=(tema.FUENTE, 10), bd=4).pack(side="left", padx=8)
            ui.ayuda(f, "AAAA-MM-DD").pack(side="left")
            return var
        self.var_fecha_informe = campo_fecha("Fecha de entrega del informe")

        tk.Frame(form, bg=tema.BORDE, height=1).pack(fill="x", pady=18)
        ui.etiqueta(form, "Valoración del curso", font=(tema.FUENTE, 12, "bold")).pack(fill="x", pady=(0, 6))
        self._vars_val = {}
        tabla = tk.Frame(form, bg="white")
        tabla.pack(fill="x")
        for i, (clave, pregunta) in enumerate(self.PREGUNTAS):
            tk.Label(tabla, text=pregunta, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 10),
                     anchor="w").grid(row=i, column=0, sticky="w", pady=2)
            var = self._vars_val[clave] = tk.StringVar(value="")
            for k, (texto, valor) in enumerate((("Sí", "1"), ("No", "0")), 1):
                tk.Radiobutton(tabla, text=texto, variable=var, value=valor, bg="white", activebackground="white",
                               font=(tema.FUENTE, 10), cursor="hand2").grid(row=i, column=k, padx=(16, 0))
        f = tk.Frame(form, bg="white")
        f.pack(fill="x", pady=(10, 0))
        ui.etiqueta(f, "Valoración de la asesoría recibida (0 a 10)").pack(side="left")
        self.var_puntaje = tk.StringVar()
        ttk.Combobox(f, textvariable=self.var_puntaje, values=[""] + [str(i) for i in range(11)],
                     state="readonly", width=5).pack(side="left", padx=8)
        self.var_fecha_val = campo_fecha("Fecha de la valoración")

    def _proponer_borrador(self):
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return
        datos = database.obtener_datos_cuaderno(id_g)
        if minimos.etapa(datos)["estado"] != "terminado" and not messagebox.askyesno(
                "El curso no ha terminado", "Las cifras del borrador serán las de hoy y pueden cambiar.\n\n"
                "¿Desea proponerlo de todas formas?"):
            return
        escritos = [c for c, t in self._txt_concl.items() if t.get("1.0", tk.END).strip()]
        reemplazar = bool(escritos) and messagebox.askyesnocancel(
            "Ya hay textos escritos", f"{len(escritos)} de {len(self._txt_concl)} conclusiones ya tienen texto.\n\n"
            "Sí: reemplazar todas por el borrador.\nNo: llenar solo las vacías.")
        if reemplazar is None:
            return
        for clave, texto in minimos.borrador(datos).items():
            if reemplazar or clave not in escritos:
                t = self._txt_concl[clave]
                t.delete("1.0", tk.END)
                t.insert("1.0", texto)
        messagebox.showinfo("Borrador listo", "Revise los textos, complete lo que está entre [corchetes] "
                            "y pulse «Guardar informe y valoración».")

    def _guardar_informe(self):
        """True si quedó guardado."""
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return False
        for var in (self.var_fecha_informe, self.var_fecha_val):
            error = validar_fecha(var.get().strip())
            if error:
                messagebox.showerror("Dato inválido", error)
                return False
        datos = {clave: t.get("1.0", tk.END).strip() or None for clave, t in self._txt_concl.items()}
        datos.update({clave: int(v.get()) if v.get() != "" else None for clave, v in self._vars_val.items()})
        datos["val_puntaje"] = int(self.var_puntaje.get()) if self.var_puntaje.get() else None
        datos["fecha_informe"] = self.var_fecha_informe.get().strip() or None
        datos["fecha_valoracion"] = self.var_fecha_val.get().strip() or None
        if database.obtener_cuaderno(id_g) is None:  # Cuaderno nuevo: conserva también los datos sugeridos
            datos = {**database.datos_sugeridos_cuaderno(id_g, self.usuario_id), **datos}
        database.guardar_cuaderno(id_g, datos, self.usuario_id)
        self._guardado("informe")
        return True

    # --- 4. Revisar y generar ---
    def _build_generar(self):
        bar = tk.Frame(self.tab_generar, bg="white", padx=16, pady=12)
        bar.pack(fill="x")
        ui.Boton(bar, "Generar Cuaderno Docente (Excel)", self._generar, "primario").pack(side="left", padx=(0, 8))
        ui.Boton(bar, "Revisar de nuevo", self._revisar).pack(side="left")
        self.txt_revision = tk.Text(self.tab_generar, wrap="word", font=(tema.FUENTE, 10), bg="#f8fafb",
                                    fg=tema.TINTA, relief="flat", padx=16, pady=12, spacing1=2)
        self.txt_revision.pack(expand=True, fill="both", padx=16, pady=(0, 16))
        self.txt_revision.tag_configure("titulo", font=(tema.FUENTE, 11, "bold"))
        self.txt_revision.tag_configure("falta", foreground=tema.PELIGRO)
        self.txt_revision.tag_configure("aviso", foreground=tema.AVISO)
        self.txt_revision.tag_configure("ok", foreground=tema.EXITO)

    def _revisar(self):
        id_g = self.id_grupo()
        t = self.txt_revision
        t.config(state="normal")
        t.delete("1.0", tk.END)
        if not id_g:
            t.config(state="disabled")
            return None
        datos = database.obtener_datos_cuaderno(id_g)
        faltan, avisos = generador.revisar(datos)
        r = generador.resumen(datos)

        def pct(x):
            return "—" if x is None else f"{x * 100:.1f} %"
        t.insert(tk.END, "Resumen del grupo\n", "titulo")
        t.insert(tk.END, f"  Matrícula inicial: {r['matricula_inicial']['total']}  (M: {r['matricula_inicial']['F']}, "
                         f"V: {r['matricula_inicial']['M']})     Matrícula final: {r['matricula_final']['total']}\n"
                         f"  Asistencia: {pct(r['asistencia'])}  ({r['asistencia_real']} de "
                         f"{r['asistencia_esperada']})     Retención: {pct(r['retencion'])}     "
                         f"Rendimiento: {pct(r['rendimiento'])}\n"
                         f"  Sesiones registradas: {len(datos['sesiones'])}     Horas del plan: {r['horas_plan']:g}"
                         f"     Puntos evaluados: {r['puntos_totales']:g}\n\n")
        t.insert(tk.END, "Mínimos de INATEC\n", "titulo")
        marcas = {"ok": ("✔", "ok"), "riesgo": ("⚠", "aviso"), "bajo": ("✖", "falta"), "sin_datos": ("·", None)}
        for i in minimos.evaluar(datos):
            simbolo, estilo = marcas[i["nivel"]]
            t.insert(tk.END, f"  {simbolo} {i['nombre']}: {minimos.pct(i['valor'])}  (mínimo {minimos.pct(i['minimo'])})"
                             f"  {i['detalle']}\n", estilo or ())
        t.insert(tk.END, "\n")
        if faltan:
            t.insert(tk.END, "Datos obligatorios que faltan (impiden generar):\n", "titulo")
            for f in faltan:
                t.insert(tk.END, f"  ✖ {f}\n", "falta")
            t.insert(tk.END, "\n")
        if avisos:
            t.insert(tk.END, "Advertencias (se puede generar, pero conviene revisar):\n", "titulo")
            for a in avisos:
                t.insert(tk.END, f"  ⚠ {a}\n", "aviso")
        if not faltan and not avisos:
            t.insert(tk.END, "✔ Todo completo. Puede generar el Cuaderno Docente.\n", "ok")
        t.config(state="disabled")
        return datos, faltan, avisos

    def _generar(self):
        if not self.puede_salir():  # El Excel se arma con lo guardado
            return
        resultado = self._revisar()
        if not resultado:
            return
        datos, faltan, avisos = resultado
        if faltan:
            messagebox.showerror("Faltan datos", "Complete los datos obligatorios marcados en rojo antes de generar.")
            return
        if avisos and not messagebox.askyesno(
                "Advertencias", f"Hay {len(avisos)} advertencia(s) (ver la lista).\n¿Desea generar el cuaderno de todas formas?"):
            return
        carpeta = next((c for c in (os.path.expanduser("~/Documentos"), os.path.expanduser("~/Documents"))
                        if os.path.isdir(c)), os.path.expanduser("~"))
        # Sin caracteres que Windows no admite en nombres de archivo
        codigo = "".join("-" if c in '\\/:*?"<>|' else c for c in (datos.get("temporada") or datos.get("codigo_grupo") or ""))
        nombre = f"Cuaderno Docente {codigo}".strip() + ".xlsx"
        ruta = filedialog.asksaveasfilename(title="Guardar Cuaderno Docente", initialdir=carpeta,
                                            initialfile=nombre, defaultextension=".xlsx",
                                            filetypes=[("Libro de Excel", "*.xlsx")])
        if not ruta:
            return
        try:
            generador.generar(datos, ruta)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo generar el cuaderno.\n\nDetalle: {e}")
            return
        if messagebox.askyesno("Cuaderno generado", f"Cuaderno guardado en:\n{ruta}\n\n¿Desea abrirlo ahora?"):
            abrir_archivo(ruta)

    # --- carga ---
    def cargar(self):
        id_g = self._cargado = self.id_grupo()
        self._inicial = {}
        if not id_g:
            self.sub.pack_forget()
            self.lbl_estado.config(text="")
            self.aviso_vacio.pack(expand=True)
            return
        self.aviso_vacio.pack_forget()
        self.sub.pack(expand=True, fill="both", padx=16, pady=(0, 16))

        datos = database.obtener_cuaderno(id_g)
        self.lbl_estado.config(text="", fg=tema.AVISO)
        if datos is None:
            datos = database.datos_sugeridos_cuaderno(id_g, self.usuario_id)
            self.lbl_estado.config(text="Cuaderno nuevo con datos sugeridos: revíselos y guarde.")
        for clave, (var, tipo) in self._vars_datos.items():
            valor = datos.get(clave)
            var.set(f"{valor:g}" if tipo == "numero" and valor is not None else (valor or ""))
        dias = (datos.get("dias_clase") or "").split(",")
        for dia, v in self._vars_dias.items():
            v.set(dia in dias)
        self.var_fecha_informe.set(datos.get("fecha_informe") or "")
        self.var_fecha_val.set(datos.get("fecha_valoracion") or "")
        for clave, t in self._txt_concl.items():
            t.delete("1.0", tk.END)
            t.insert("1.0", datos.get(clave) or "")
        for clave, v in self._vars_val.items():
            v.set("" if datos.get(clave) is None else str(datos[clave]))
        self.var_puntaje.set("" if datos.get("val_puntaje") is None else str(datos["val_puntaje"]))
        self._inicial = self._formulario()
        self._cargar_plan()
        self._cambio_paso()

    def _cargar_plan(self):
        id_g = self.id_grupo()
        self.tree_plan.delete(*self.tree_plan.get_children())
        plan = database.obtener_plan(id_g)
        for id_u, num, nombre in database.obtener_unidades(id_g):
            acts = [p for p in plan if p[1] == id_u]
            horas = sum(p[4] or 0 for p in acts)
            nodo = self.tree_plan.insert("", "end", iid=f"u{id_u}", open=True,
                                         text=f"Unidad {generador.romano(num)}: {nombre}", values=(f"{horas:g}",))
            for id_a, _, _, act, h, fecha, imp, inc, est in acts:
                self.tree_plan.insert(nodo, "end", iid=f"a{id_a}", text=act,
                                      values=("" if h is None else f"{h:g}", fecha or "",
                                              {1: "Sí", 0: "No"}.get(imp, "—"), inc or "", est or ""))
        total = sum(p[4] or 0 for p in plan)
        carga = (database.obtener_cuaderno(id_g) or {}).get("carga_horaria")
        ok = carga and abs(total - carga) < 0.01
        self.lbl_horas.config(text=f"{total:g}" + (f" de {carga:g}" if carga else "") + " horas",
                              fg=tema.EXITO if ok else tema.AVISO)
        self._sel_plan()


def abrir_archivo(ruta):
    """Abre un archivo con la aplicación predeterminada del sistema."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(ruta)  # noqa: S606 (solo Windows)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", ruta])
        else:
            subprocess.Popen(["xdg-open", ruta])
    except OSError as e:
        messagebox.showwarning("Aviso", f"No se pudo abrir el archivo automáticamente.\n{e}")
