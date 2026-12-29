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
from datetime import date, datetime
from tkinter import ttk, messagebox, filedialog

import database
from cuaderno import generador, minimos
from views import tema
from views.permisos import verificar_permiso

NIVELES_FORMACION = ["Bachillerato Técnico", "Técnico General", "Técnico Especialista",
                     "Habilitación", "Complementación", "Especialización"]
SI_NO = {"Sí": 1, "No": 0, "Sin indicar": None}


def _texto_fecha(valor):
    return valor.strftime("%Y-%m-%d") if isinstance(valor, date) else (valor or "")


def _validar_fecha(texto, obligatoria=False):
    if not texto:
        return None if not obligatoria else "La fecha es obligatoria."
    try:
        datetime.strptime(texto, "%Y-%m-%d")
        return None
    except ValueError:
        return f"Fecha inválida «{texto}». Use el formato AAAA-MM-DD."


def _numero(texto):
    texto = (texto or "").strip().replace(",", ".")
    return float(texto) if texto else None


# =============================================================================
# DIÁLOGO DE FORMULARIO GENÉRICO
# =============================================================================

class FormDialogo(tk.Toplevel):
    """
    Formulario modal. campos: [(clave, etiqueta, tipo, valor_inicial, opciones)]
    tipos: texto | numero | fecha | combo | sino | area.  validar(dict) -> str de error o None.
    Tras wait_window, self.resultado es el dict de valores o None si se canceló.
    """
    def __init__(self, parent, titulo, campos, validar=None):
        super().__init__(parent)
        self.title(titulo)
        self.configure(bg="white")
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.resultado = None
        self._validar = validar
        self._vars = {}

        tk.Label(self, text=titulo, bg="#1e272e", fg="white",
                 font=(tema.FUENTE, 11, "bold")).pack(fill="x", ipady=8)
        cuerpo = tk.Frame(self, bg="white", padx=25, pady=15)
        cuerpo.pack(fill="both")
        for clave, etiqueta, tipo, inicial, opciones in campos:
            tk.Label(cuerpo, text=etiqueta, bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
            if tipo == "area":
                w = tk.Text(cuerpo, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat", height=3, width=48,
                            wrap="word")
                w.insert("1.0", inicial or "")
                w.pack(fill="x", pady=(2, 8))
                self._vars[clave] = w
                continue
            var = tk.StringVar()
            if tipo == "combo":
                w = ttk.Combobox(cuerpo, textvariable=var, values=opciones, state="readonly", width=46)
                var.set(inicial or "")
            elif tipo == "sino":
                w = ttk.Combobox(cuerpo, textvariable=var, values=list(SI_NO), state="readonly", width=46)
                var.set(next((k for k, v in SI_NO.items() if v == inicial), "Sin indicar"))
            else:
                w = tk.Entry(cuerpo, textvariable=var, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat",
                             width=48)
                if tipo == "numero" and inicial is not None:
                    var.set(f"{inicial:g}")
                elif tipo == "fecha":
                    var.set(_texto_fecha(inicial))
                else:
                    var.set(inicial or "")
            w.pack(fill="x", pady=(2, 8), ipady=3)
            self._vars[clave] = (var, tipo)

        botones = tk.Frame(self, bg="white", pady=10)
        botones.pack()
        tk.Button(botones, text="💾  Guardar", bg="#27ae60", fg="white", font=(tema.FUENTE, 10, "bold"),
                  relief="flat", padx=16, pady=5, cursor="hand2", command=self._aceptar).pack(side="left", padx=5)
        tk.Button(botones, text="Cancelar", bg="#95a5a6", fg="white", font=(tema.FUENTE, 10),
                  relief="flat", padx=16, pady=5, cursor="hand2", command=self.destroy).pack(side="left", padx=5)
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.focus_force()

    def _aceptar(self):
        valores = {}
        for clave, item in self._vars.items():
            if isinstance(item, tk.Text):
                valores[clave] = item.get("1.0", tk.END).strip()
                continue
            var, tipo = item
            texto = var.get().strip()
            if tipo == "numero":
                try:
                    valores[clave] = _numero(texto)
                except ValueError:
                    messagebox.showerror("Dato inválido", f"«{texto}» no es un número.", parent=self)
                    return
            elif tipo == "fecha":
                error = _validar_fecha(texto)
                if error:
                    messagebox.showerror("Dato inválido", error, parent=self)
                    return
                valores[clave] = texto or None
            elif tipo == "sino":
                valores[clave] = SI_NO.get(texto)
            else:
                valores[clave] = texto
        error = self._validar(valores) if self._validar else None
        if error:
            messagebox.showerror("Revise los datos", error, parent=self)
            return
        self.resultado = valores
        self.destroy()


def pedir(parent, titulo, campos, validar=None):
    dlg = FormDialogo(parent, titulo, campos, validar)
    parent.wait_window(dlg)
    return dlg.resultado


# =============================================================================
# BASE: SELECTOR DE GRUPO + GESTIÓN DE UNIDADES
# =============================================================================

class _BaseGrupoTab(tk.Frame):
    solo_cuaderno = False

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg="white")
        self.usuario_id = usuario_id
        self._mapa = {}
        barra = tk.Frame(self, bg="white", pady=10)
        barra.pack(fill="x", padx=15)
        tk.Label(barra, text="Grupo:", bg="white", font=(tema.FUENTE, 10, "bold")).pack(side="left")
        self.var_grupo = tk.StringVar()
        self.cmb_grupo = ttk.Combobox(barra, textvariable=self.var_grupo, state="readonly", width=70)
        self.cmb_grupo.pack(side="left", padx=8)
        self.cmb_grupo.bind("<<ComboboxSelected>>", lambda e: self.cargar())
        tk.Button(barra, text="⟳", bg="#636e72", fg="white", relief="flat", cursor="hand2", padx=8,
                  command=self.refrescar).pack(side="left")
        self.lbl_estado = tk.Label(barra, text="", bg="white", fg="#7f8c8d", font=(tema.FUENTE, 9))
        self.lbl_estado.pack(side="left", padx=10)
        self.contenido = tk.Frame(self, bg="white")
        self.contenido.pack(expand=True, fill="both")

    def refrescar(self, seleccionar=None):
        anterior = seleccionar or self.id_grupo()
        self._mapa = {}
        for row in database.obtener_todos_grupos():
            if not row[9]:
                continue  # solo grupos activos
            if self.solo_cuaderno and not database.grupo_genera_cuaderno(row[0]):
                continue
            self._mapa[database.etiqueta_grupo(row)] = row[0]
        self.cmb_grupo["values"] = list(self._mapa)
        etiqueta = next((k for k, v in self._mapa.items() if v == anterior), None)
        if etiqueta is None and self._mapa:
            etiqueta = next(iter(self._mapa))
        self.var_grupo.set(etiqueta or "")
        self.cargar()

    def id_grupo(self):
        return self._mapa.get(self.var_grupo.get())

    def cargar(self):
        raise NotImplementedError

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
                       ("nombre", "Nombre de la unidad *  (ej. Fundamentos de Java)", "texto", "", None)],
                      validar=self._validar_unidad)
        if datos and not database.guardar_unidad(id_g, int(datos["numero"]), datos["nombre"]):
            messagebox.showerror("Duplicado", f"Ya existe la unidad número {int(datos['numero'])}.")
        self.cargar()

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
        if datos and not database.guardar_unidad(self.id_grupo(), int(datos["numero"]), datos["nombre"], id_unidad):
            messagebox.showerror("Duplicado", f"Ya existe la unidad número {int(datos['numero'])}.")
        self.cargar()

    def eliminar_unidad(self, id_unidad):
        if not verificar_permiso(self.usuario_id, "grupos", "eliminar"):
            return
        if messagebox.askyesno("Eliminar unidad",
                               "Se eliminará la unidad con sus actividades del plan, evaluaciones y NOTAS.\n"
                               "¿Desea continuar?", icon="warning"):
            database.eliminar_unidad(id_unidad)
            self.cargar()

    @staticmethod
    def _validar_unidad(d):
        if d["numero"] is None or d["numero"] < 1 or not float(d["numero"]).is_integer():
            return "El número de unidad debe ser un entero positivo."
        if not d["nombre"]:
            return "El nombre de la unidad es obligatorio."
        return None

    @staticmethod
    def _boton(parent, texto, color, comando):
        b = tk.Button(parent, text=texto, bg=color, fg="white", font=(tema.FUENTE, 9, "bold"), relief="flat",
                      cursor="hand2", padx=10, pady=4, command=comando)
        b.pack(side="left", padx=(0, 6))
        return b


# =============================================================================
# CALIFICACIONES
# =============================================================================

class CalificacionesTab(_BaseGrupoTab):
    def __init__(self, parent, usuario_id):
        super().__init__(parent, usuario_id)
        panel = tk.PanedWindow(self.contenido, orient="horizontal", bg="white", sashwidth=6)
        panel.pack(expand=True, fill="both", padx=15, pady=(0, 15))

        # Izquierda: unidades y evaluaciones
        izq = tk.Frame(panel, bg="white")
        tk.Label(izq, text="Unidades y evaluaciones", bg="white", fg="#2d3436",
                 font=(tema.FUENTE, 10, "bold")).pack(anchor="w")
        bar = tk.Frame(izq, bg="white", pady=5)
        bar.pack(fill="x")
        self._boton(bar, "+ Unidad", "#2980b9", self.nueva_unidad)
        self._boton(bar, "+ Evaluación", "#27ae60", self._nueva_evaluacion)
        self._boton(bar, "✏", "#f39c12", self._editar_sel)
        self._boton(bar, "🗑", "#e74c3c", self._eliminar_sel)
        self.tree_ev = ttk.Treeview(izq, columns=("puntos",), show="tree headings", height=14)
        self.tree_ev.heading("#0", text="Unidad / Evaluación")
        self.tree_ev.heading("puntos", text="Puntos")
        self.tree_ev.column("#0", width=260)
        self.tree_ev.column("puntos", width=70, anchor="center")
        self.tree_ev.pack(expand=True, fill="both")
        self.tree_ev.bind("<Double-1>", lambda e: self._editar_sel())
        self.lbl_puntos = tk.Label(izq, text="", bg="white", font=(tema.FUENTE, 9, "bold"))
        self.lbl_puntos.pack(anchor="w", pady=4)
        panel.add(izq, minsize=300)

        # Derecha: notas
        der = tk.Frame(panel, bg="white")
        tk.Label(der, text="Notas  (doble clic en una celda para escribir la nota; Enter guarda, vacío la borra)",
                 bg="white", fg="#2d3436", font=(tema.FUENTE, 10, "bold")).pack(anchor="w")
        marco = tk.Frame(der, bg="white")
        marco.pack(expand=True, fill="both", pady=5)
        self.tree_notas = ttk.Treeview(marco, show="headings")
        sy = ttk.Scrollbar(marco, orient="vertical", command=self.tree_notas.yview)
        sx = ttk.Scrollbar(marco, orient="horizontal", command=self.tree_notas.xview)
        self.tree_notas.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.tree_notas.pack(expand=True, fill="both")
        self.tree_notas.tag_configure("retirado", foreground="#b2bec3")
        self.tree_notas.bind("<Double-1>", self._editar_celda)
        panel.add(der, minsize=400)

        self._evaluaciones = []
        self._editor = None
        self.refrescar()

    def cargar(self):
        self.tree_ev.delete(*self.tree_ev.get_children())
        self.tree_notas.delete(*self.tree_notas.get_children())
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
        color = "#27ae60" if abs(total - 100) < 0.01 else "#e67e22"
        self.lbl_puntos.config(text=f"Total: {total:g} de 100 puntos", fg=color)

        # Grilla de notas
        cols = ["est"] + [f"e{e[0]}" for e in self._evaluaciones] + ["total"]
        self.tree_notas["columns"] = cols
        self.tree_notas.heading("est", text="Estudiante")
        self.tree_notas.column("est", width=240, anchor="w", stretch=False)
        for id_ev, _, num, nom, pts in self._evaluaciones:
            self.tree_notas.heading(f"e{id_ev}", text=f"U{num} · {nom} ({pts:g})")
            self.tree_notas.column(f"e{id_ev}", width=120, anchor="center", stretch=False)
        self.tree_notas.heading("total", text="Total")
        self.tree_notas.column("total", width=70, anchor="center", stretch=False)

        notas = database.obtener_calificaciones(id_g)
        for r in database.obtener_estudiantes_de_grupo(id_g):
            id_est, activo = r[1], r[7]
            valores = [f"{r[3]} {r[4]}"]
            puestas = []
            for e in self._evaluaciones:
                n = notas.get((e[0], id_est))
                valores.append("" if n is None else f"{n:g}")
                if n is not None:
                    puestas.append(n)
            valores.append(f"{sum(puestas):g}" if puestas else "")  # Sin notas no es lo mismo que 0
            self.tree_notas.insert("", "end", iid=str(id_est), values=valores,
                                   tags=() if activo else ("retirado",))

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
            messagebox.showwarning("Atención", "Seleccione primero la unidad (o cree una con «+ Unidad»).")
            return
        datos = pedir(self, "Nueva Evaluación",
                      [("nombre", "Nombre *  (ej. Reto 1: Sistema de Registro)", "texto", "", None),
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
    def _editar_celda(self, event):
        if self._editor:
            self._editor.destroy()
        fila = self.tree_notas.identify_row(event.y)
        col = self.tree_notas.identify_column(event.x)
        if not fila or not col:
            return
        nombre_col = self.tree_notas["columns"][int(col[1:]) - 1]
        if not nombre_col.startswith("e") or not self._puede_editar():
            return
        x, y, ancho, alto = self.tree_notas.bbox(fila, col)
        actual = self.tree_notas.set(fila, nombre_col)
        self._editor = tk.Entry(self.tree_notas, justify="center", font=(tema.FUENTE, 10))
        self._editor.insert(0, actual)
        self._editor.select_range(0, tk.END)
        self._editor.place(x=x, y=y, width=ancho, height=alto)
        self._editor.focus()
        guardar = lambda e=None: self._guardar_celda(int(fila), int(nombre_col[1:]))
        self._editor.bind("<Return>", guardar)
        self._editor.bind("<KP_Enter>", guardar)
        self._editor.bind("<Escape>", lambda e: self._cerrar_editor())
        self._editor.bind("<FocusOut>", lambda e: self._cerrar_editor())

    def _cerrar_editor(self):
        if self._editor:
            self._editor.destroy()
            self._editor = None

    def _guardar_celda(self, id_est, id_ev):
        texto = self._editor.get()
        try:
            nota = _numero(texto)
        except ValueError:
            messagebox.showerror("Nota inválida", f"«{texto}» no es un número.")
            return
        if not database.guardar_calificacion(id_ev, id_est, nota):
            maximo = next(e[4] for e in self._evaluaciones if e[0] == id_ev)
            messagebox.showerror("Nota inválida", f"La nota debe estar entre 0 y {maximo:g}.")
            return
        self._cerrar_editor()
        self.cargar()


# =============================================================================
# CUADERNO DOCENTE
# =============================================================================

class CuadernoTab(_BaseGrupoTab):
    solo_cuaderno = True

    CAMPOS_GENERALES = [
        ("centro_tecnologico", "Centro tecnológico *", "texto"),
        ("nivel_formacion", "Nivel de competencia / Modo de formación *", "combo"),
        ("carrera_curso", "Carrera técnica / Curso *", "texto"),
        ("modulo_formativo", "Módulo formativo / Asignatura *", "texto"),
        ("codigo_grupo", "Código de grupo *  (ej. CCA-0161-07-2026)", "texto"),
        ("carga_horaria", "Carga horaria (horas) *", "numero"),
        ("fecha_inicio", "Fecha de inicio *  (AAAA-MM-DD)", "fecha"),
        ("fecha_fin", "Fecha de finalización *  (AAAA-MM-DD)", "fecha"),
        ("lugar_realizacion", "Lugar de realización", "texto"),
        ("docente", "Docente / Facilitador *", "texto"),
        ("sector", "Sector  (ej. Comercio y Servicio)", "texto"),
        ("aula", "Aula", "texto"),
        ("horario", "Horario  (ej. 6:00 PM - 8:00 PM)", "texto"),
        ("nota_minima", "Nota mínima de aprobación", "numero"),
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
        self.aviso_vacio = tk.Label(
            self.contenido, bg="white", fg="#7f8c8d", font=(tema.FUENTE, 11), justify="center",
            text="No hay grupos de sedes que requieran el Cuaderno Docente.\n\n"
                 "Marque «Genera Cuaderno Docente (INATEC)» en Configuración → Sedes / Centros\n"
                 "para la sede correspondiente (por ejemplo, CI Nicaragua).")
        self.sub = ttk.Notebook(self.contenido)
        self.tab_datos = tk.Frame(self.sub, bg="white")
        self.tab_plan = tk.Frame(self.sub, bg="white")
        self.tab_informe = tk.Frame(self.sub, bg="white")
        self.tab_generar = tk.Frame(self.sub, bg="white")
        self.sub.add(self.tab_datos, text="  1. Datos generales  ")
        self.sub.add(self.tab_plan, text="  2. Plan calendario  ")
        self.sub.add(self.tab_informe, text="  3. Informe y valoración  ")
        self.sub.add(self.tab_generar, text="  4. Revisar y generar  ")
        self._build_datos()
        self._build_plan()
        self._build_informe()
        self._build_generar()
        self.refrescar()

    # --- utilidades de scroll para formularios largos ---
    @staticmethod
    def _desplazable(parent):
        canvas = tk.Canvas(parent, bg="white", highlightthickness=0)
        sb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        interior = tk.Frame(canvas, bg="white")
        interior.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=interior, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", expand=True, fill="both")
        return interior

    # --- 1. Datos generales ---
    def _build_datos(self):
        interior = self._desplazable(self.tab_datos)
        form = tk.Frame(interior, bg="white", padx=25, pady=15)
        form.pack(fill="both")
        self._vars_datos = {}
        for i, (clave, etiqueta, tipo) in enumerate(self.CAMPOS_GENERALES):
            fila, col = divmod(i, 2)
            celda = tk.Frame(form, bg="white")
            celda.grid(row=fila, column=col, sticky="ew", padx=10, pady=4)
            tk.Label(celda, text=etiqueta, bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w")
            var = tk.StringVar()
            if tipo == "combo":
                ttk.Combobox(celda, textvariable=var, values=NIVELES_FORMACION, width=45).pack(fill="x", ipady=2)
            else:
                tk.Entry(celda, textvariable=var, font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat",
                         width=48).pack(fill="x", ipady=3)
            self._vars_datos[clave] = (var, tipo)
        form.columnconfigure(0, weight=1)
        form.columnconfigure(1, weight=1)

        dias = tk.Frame(form, bg="white")
        dias.grid(row=len(self.CAMPOS_GENERALES) // 2 + 1, column=0, columnspan=2, sticky="w", padx=10, pady=8)
        tk.Label(dias, text="Días de clase:", bg="white", font=(tema.FUENTE, 9, "bold")).pack(side="left")
        self._vars_dias = {}
        for dia in generador.DIAS:
            v = tk.BooleanVar()
            tk.Checkbutton(dias, text=dia, variable=v, bg="white", activebackground="white").pack(side="left")
            self._vars_dias[dia] = v

        tk.Button(form, text="💾  Guardar datos generales", bg="#27ae60", fg="white",
                  font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2", padx=16, pady=6,
                  command=self._guardar_datos).grid(row=len(self.CAMPOS_GENERALES) // 2 + 2, column=0,
                                                    sticky="w", padx=10, pady=10)

    def _guardar_datos(self):
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return
        datos = {}
        for clave, (var, tipo) in self._vars_datos.items():
            texto = var.get().strip()
            if tipo == "numero":
                try:
                    datos[clave] = _numero(texto)
                except ValueError:
                    messagebox.showerror("Dato inválido", f"«{texto}» no es un número válido.")
                    return
            elif tipo == "fecha":
                error = _validar_fecha(texto)
                if error:
                    messagebox.showerror("Dato inválido", error)
                    return
                datos[clave] = texto or None
            else:
                datos[clave] = texto or None
        if datos["fecha_inicio"] and datos["fecha_fin"] and datos["fecha_fin"] < datos["fecha_inicio"]:
            messagebox.showerror("Fechas", "La fecha de finalización es anterior a la de inicio.")
            return
        en_uso = database.grupo_con_codigo(datos["codigo_grupo"], id_g)
        if en_uso:
            messagebox.showerror("Código repetido", f"El código {datos['codigo_grupo']} ya lo usa otro grupo:\n{en_uso}")
            return
        datos["dias_clase"] = ",".join(d for d, v in self._vars_dias.items() if v.get())
        database.guardar_cuaderno(id_g, datos, self.usuario_id)
        messagebox.showinfo("Guardado", "Datos generales del cuaderno guardados.")

    # --- 2. Plan calendario ---
    def _build_plan(self):
        bar = tk.Frame(self.tab_plan, bg="white", pady=8)
        bar.pack(fill="x", padx=15)
        self._boton(bar, "+ Unidad", "#2980b9", self.nueva_unidad)
        self._boton(bar, "+ Actividad", "#27ae60", self._nueva_actividad)
        self._boton(bar, "✏  Editar", "#f39c12", self._editar_plan)
        self._boton(bar, "🗑  Eliminar", "#e74c3c", self._eliminar_plan)
        self.lbl_horas = tk.Label(bar, text="", bg="white", font=(tema.FUENTE, 9, "bold"))
        self.lbl_horas.pack(side="right")
        cols = ("horas", "fecha", "impartida", "incidencias", "estrategia")
        self.tree_plan = ttk.Treeview(self.tab_plan, columns=cols, show="tree headings")
        self.tree_plan.heading("#0", text="Unidad / Actividad")
        self.tree_plan.column("#0", width=380)
        for c, t, w in zip(cols, ("Horas", "Fecha", "¿Se impartió?", "Incidencias", "Estrategia de recuperación"),
                           (60, 95, 95, 220, 220)):
            self.tree_plan.heading(c, text=t)
            self.tree_plan.column(c, width=w, anchor="center" if w < 100 else "w")
        self.tree_plan.pack(expand=True, fill="both", padx=15, pady=(0, 15))
        self.tree_plan.bind("<Double-1>", lambda e: self._editar_plan())

    def _campos_actividad(self, a=None):
        unidades = database.obtener_unidades(self.id_grupo())
        self._unidades_combo = {f"Unidad {generador.romano(n)}: {nom}": i for i, n, nom in unidades}
        actual = next((k for k, v in self._unidades_combo.items() if a and v == a[1]), None)
        return [("unidad", "Unidad *", "combo", actual or next(iter(self._unidades_combo), ""),
                 list(self._unidades_combo)),
                ("actividad", "Actividad *  (ej. A1. Configuración del entorno)", "texto", a[3] if a else "", None),
                ("horas", "Horas asignadas", "numero", a[4] if a else None, None),
                ("fecha", "Fecha programada (AAAA-MM-DD)", "fecha", a[5] if a else "", None),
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
            messagebox.showwarning("Atención", "Primero cree una unidad con «+ Unidad».")
            return
        d = pedir(self, "Nueva Actividad", self._campos_actividad(), self._validar_actividad)
        if d:
            database.guardar_actividad(self._unidades_combo[d["unidad"]], d["actividad"], d["horas"], d["fecha"],
                                       d["impartida"], d["incidencias"], d["estrategia"])
            self.cargar()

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
            self.cargar()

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
            self.cargar()

    # --- 3. Informe Memoria y Valoración ---
    def _build_informe(self):
        interior = self._desplazable(self.tab_informe)
        form = tk.Frame(interior, bg="white", padx=25, pady=10)
        form.pack(fill="both")
        tk.Label(form, text="INFORME MEMORIA", bg="white", fg="#2980b9",
                 font=(tema.FUENTE, 11, "bold")).pack(anchor="w")
        fila = tk.Frame(form, bg="white")
        fila.pack(anchor="w", pady=4)
        tk.Label(fila, text="Fecha de entrega del informe (AAAA-MM-DD):", bg="white",
                 font=(tema.FUENTE, 9, "bold")).pack(side="left")
        self.var_fecha_informe = tk.StringVar()
        tk.Entry(fila, textvariable=self.var_fecha_informe, width=14, bg="#f1f2f6", relief="flat").pack(side="left",
                                                                                                         padx=6)
        fila = tk.Frame(form, bg="white")
        fila.pack(anchor="w", pady=(6, 0))
        self._boton(fila, "✍  Proponer borrador", "#8e44ad", self._proponer_borrador)
        tk.Label(fila, text="Redacta las conclusiones con las cifras del grupo. Complete lo que está entre [corchetes].",
                 bg="white", fg="#636e72", font=(tema.FUENTE, 9)).pack(side="left", padx=8)
        self._txt_concl = {}
        for clave, etiqueta in self.CONCLUSIONES:
            tk.Label(form, text=etiqueta, bg="white", font=(tema.FUENTE, 9, "bold")).pack(anchor="w", pady=(6, 0))
            t = tk.Text(form, height=3, width=110, wrap="word", font=(tema.FUENTE, 10), bg="#f1f2f6", relief="flat")
            t.pack(fill="x")
            self._txt_concl[clave] = t

        tk.Label(form, text="VALORACIÓN DEL CURSO", bg="white", fg="#2980b9",
                 font=(tema.FUENTE, 11, "bold")).pack(anchor="w", pady=(15, 4))
        self._vars_val = {}
        for clave, pregunta in self.PREGUNTAS:
            f = tk.Frame(form, bg="white")
            f.pack(fill="x", pady=1)
            tk.Label(f, text=pregunta, bg="white", font=(tema.FUENTE, 9), width=80, anchor="w").pack(side="left")
            var = tk.StringVar(value="")
            for texto, valor in (("Sí", "1"), ("No", "0")):
                tk.Radiobutton(f, text=texto, variable=var, value=valor, bg="white",
                               activebackground="white").pack(side="left")
            self._vars_val[clave] = var
        f = tk.Frame(form, bg="white")
        f.pack(fill="x", pady=4)
        tk.Label(f, text="Valoración de la asesoría recibida (0 a 10):", bg="white",
                 font=(tema.FUENTE, 9)).pack(side="left")
        self.var_puntaje = tk.StringVar()
        ttk.Combobox(f, textvariable=self.var_puntaje, values=[""] + [str(i) for i in range(11)],
                     state="readonly", width=5).pack(side="left", padx=6)
        tk.Label(f, text="   Fecha de la valoración (AAAA-MM-DD):", bg="white",
                 font=(tema.FUENTE, 9)).pack(side="left")
        self.var_fecha_val = tk.StringVar()
        tk.Entry(f, textvariable=self.var_fecha_val, width=14, bg="#f1f2f6", relief="flat").pack(side="left", padx=6)

        tk.Button(form, text="💾  Guardar informe y valoración", bg="#27ae60", fg="white",
                  font=(tema.FUENTE, 10, "bold"), relief="flat", cursor="hand2", padx=16, pady=6,
                  command=self._guardar_informe).pack(anchor="w", pady=12)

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
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return
        for var in (self.var_fecha_informe, self.var_fecha_val):
            error = _validar_fecha(var.get().strip())
            if error:
                messagebox.showerror("Dato inválido", error)
                return
        datos = {clave: t.get("1.0", tk.END).strip() or None for clave, t in self._txt_concl.items()}
        datos.update({clave: int(v.get()) if v.get() != "" else None for clave, v in self._vars_val.items()})
        datos["val_puntaje"] = int(self.var_puntaje.get()) if self.var_puntaje.get() else None
        datos["fecha_informe"] = self.var_fecha_informe.get().strip() or None
        datos["fecha_valoracion"] = self.var_fecha_val.get().strip() or None
        database.guardar_cuaderno(id_g, datos, self.usuario_id)
        messagebox.showinfo("Guardado", "Informe Memoria y Valoración guardados.")

    # --- 4. Revisar y generar ---
    def _build_generar(self):
        bar = tk.Frame(self.tab_generar, bg="white", pady=10)
        bar.pack(fill="x", padx=15)
        self._boton(bar, "🔍  Revisar datos", "#2980b9", self._revisar)
        self._boton(bar, "📗  Generar Cuaderno Docente (Excel)", "#27ae60", self._generar)
        self.txt_revision = tk.Text(self.tab_generar, wrap="word", font=(tema.FUENTE, 10), bg="#fbfbfb",
                                    relief="flat", padx=12, pady=10)
        self.txt_revision.pack(expand=True, fill="both", padx=15, pady=(0, 15))
        self.txt_revision.tag_configure("titulo", font=(tema.FUENTE, 11, "bold"))
        self.txt_revision.tag_configure("falta", foreground="#c0392b")
        self.txt_revision.tag_configure("aviso", foreground="#d35400")
        self.txt_revision.tag_configure("ok", foreground="#27ae60")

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
        id_g = self.id_grupo()
        if not id_g:
            self.sub.pack_forget()
            self.aviso_vacio.pack(expand=True)
            return
        self.aviso_vacio.pack_forget()
        self.sub.pack(expand=True, fill="both", padx=15, pady=(0, 15))

        datos = database.obtener_cuaderno(id_g)
        if datos is None:
            datos = database.datos_sugeridos_cuaderno(id_g, self.usuario_id)
            self.lbl_estado.config(text="Cuaderno nuevo: se sugirieron datos del grupo. Revise y guarde.",
                                   fg="#d35400")
        else:
            self.lbl_estado.config(text="", fg="#7f8c8d")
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

        # Plan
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
        carga = datos.get("carga_horaria")
        ok = carga and abs(total - carga) < 0.01
        self.lbl_horas.config(text=f"Horas del plan: {total:g}" + (f" de {carga:g}" if carga else ""),
                              fg="#27ae60" if ok else "#d35400")
        self.txt_revision.config(state="normal")
        self.txt_revision.delete("1.0", tk.END)
        self.txt_revision.insert("1.0", "Pulse «Revisar datos» para ver qué falta antes de generar el cuaderno.")
        self.txt_revision.config(state="disabled")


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
