"""
Pestaña Cuaderno Docente (INATEC) y la base que comparte con Calificaciones (views/calificaciones.py).

- CuadernoTab: datos que exige el Cuaderno Docente para grupos de sedes marcadas
  (p. ej. CI Nicaragua), revisión de faltantes y generación del Excel oficial.
"""
import re
import textwrap
import tkinter as tk
from datetime import date
from tkinter import ttk, messagebox

import database
from cuaderno import fechas, generador, minimos, notas, proyecto
from views import tema, ui
from views.indicadores import indicador
from views.permisos import tiene_permiso, verificar_permiso
from views.ui import numero, pedir, validar_fecha

NIVELES_FORMACION = ["Bachillerato Técnico", "Técnico General", "Técnico Especialista",
                     "Habilitación", "Complementación", "Especialización"]
CORCHETES = re.compile(r"\[[^\]]+\]")  # Lo que el borrador deja para que complete el docente


def _n(cantidad, singular, plural=None):
    return f"{cantidad} {singular if cantidad == 1 else plural or singular + 's'}"


def ajustar(lbl):
    """El texto baja de línea según el ancho que tenga la etiqueta."""
    lbl.bind("<Configure>", lambda e: lbl.config(wraplength=max(e.width, 80)))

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

    def editar_pesos(self):
        """Porcentaje de cada unidad en la nota final. True si se guardó."""
        id_g = self.id_grupo()
        unidades = database.obtener_unidades(id_g)
        if not unidades or not self._puede_editar():
            return False
        pesos = database.obtener_pesos(id_g)
        if not any(pesos.values()):  # Si el curso ya suma 100, sus puntos son el porcentaje y la nota final no cambia
            puntos = {u: 0 for u, *_ in unidades}
            for _, id_u, _, _, p in database.obtener_evaluaciones(id_g):
                puntos[id_u] += p
            if abs(sum(puntos.values()) - 100) < 0.01 and all(puntos.values()):
                pesos = puntos

        def validar(d):
            if any(v is None or v <= 0 for v in d.values()):
                return "Escriba el porcentaje de cada unidad."
            suma = sum(d.values())
            return None if abs(suma - 100) < 0.01 else f"Suman {suma:g} %. Deben sumar 100 %."
        d = pedir(self, "Porcentajes de las unidades", [
            (str(i), f"{generador.romano(n)}. {nombre} (%)", "numero", pesos.get(i), None) for i, n, nombre in unidades],
            validar, "Cuánto vale cada unidad en la nota final. Use los de la guía didáctica.")
        if not d:
            return False
        database.guardar_pesos({int(k): v for k, v in d.items()})
        return True

    @staticmethod
    def _validar_unidad(d):
        if d["numero"] is None or d["numero"] < 1 or not float(d["numero"]).is_integer():
            return "El número de unidad debe ser un entero positivo."
        if not d["nombre"]:
            return "El nombre de la unidad es obligatorio."
        return None


# =============================================================================
# CUADERNO DOCENTE
# =============================================================================

class CuadernoTab(_BaseGrupoTab):
    """Pasos a la izquierda, cada uno con lo que le falta; a la derecha, el paso elegido."""
    solo_cuaderno = True

    PASOS = [("datos", "Datos generales"), ("plan", "Plan calendario"),
             ("proyecto", "Proyecto de evaluación"),  # Solo si el grupo lo lleva
             ("informe", "Informe Memoria"), ("valoracion", "Valoración del curso"),
             ("revisar", "Revisar y generar")]
    SECCIONES_DATOS = [  # título, [(clave, etiqueta, tipo, ayuda)]; * = obligatorio para generar
        ("Curso", [
            ("centro_tecnologico", "Centro tecnológico *", "texto", ""),
            ("nivel_formacion", "Nivel de competencia / Modo de formación *", "combo", ""),
            ("carrera_curso", "Carrera técnica / Curso *", "texto", ""),
            ("modulo_formativo", "Módulo formativo / Asignatura *", "texto", ""),
            ("codigo_grupo", "Código de grupo *", "texto", "Ej. CCA-0161-07-2026"),
            ("docente", "Docente / Facilitador *", "texto", ""),
            ("sector", "Sector", "texto", "Ej. Comercio y Servicio"),
            ("nota_minima", "Nota mínima de aprobación", "numero", "")]),
        ("Fechas y horario", [
            ("fecha_inicio", "Fecha de inicio *", "fecha", "AAAA-MM-DD"),
            ("fecha_fin", "Fecha de finalización *", "fecha", "AAAA-MM-DD"),
            ("carga_horaria", "Carga horaria (horas) *", "numero", ""),
            ("horario", "Horario", "texto", "Ej. 6:00 PM - 8:00 PM")]),
        ("Lugar", [
            ("lugar_realizacion", "Lugar de realización", "texto", ""),
            ("aula", "Aula", "texto", "")]),
    ]
    OPCIONES = [  # Qué hojas lleva el Excel de este grupo: (clave, texto, explicación)
        ("con_asistencia", "Incluir la hoja de asistencia",
         "Quítela si en su centro la asistencia se entrega en un documento aparte."),
        ("con_proyecto", "Incluir el proyecto de evaluación por unidad",
         "Agrega un paso para indicar qué evalúa cada unidad, con qué instrumento y cuándo."),
        ("con_ponderacion", "Calificar cada unidad sobre 100, con un porcentaje",
         "La nota final sale de los porcentajes y se redondea. Quien reprueba una unidad no aprueba el curso."),
        ("con_cualitativa", "Poner «Competencia en desarrollo» a quien no aprueba",
         "En el registro por módulo sale ese texto en lugar de la nota final, como indica la guía de INATEC."),
    ]
    CONCLUSIONES = [
        ("concl_programacion", "1. Cumplimiento de la programación"),
        ("concl_asistencia", "2. Asistencia y retención"),
        ("concl_rendimiento", "3. Aprendizaje y rendimiento académico"),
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
        self._edita = tiene_permiso(usuario_id, "grupos", "editar")
        self.ir_a = None          # Lo pone la ventana principal: ir_a(sección, apartado)
        self._inicial = {}        # Valores guardados de los formularios, para saber si hay cambios
        self._cargado = self._datos = self.paso = self._espera = None
        self._nuevo = False       # Todavía no se ha guardado: muestra datos sugeridos
        self.grupo.pack_configure(expand=True, fill="x")
        self.lbl_estado.pack_forget()
        self.aviso_vacio = tk.Label(
            self.contenido, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 11), justify="center",
            text="No hay grupos de sedes que requieran el Cuaderno Docente.\n\n"
                 "Marque «Genera Cuaderno Docente (INATEC)» en Configuración → Sedes\n"
                 "para la sede correspondiente (por ejemplo, CI Nicaragua).")
        self.cuerpo = tk.Frame(self.contenido, bg="white")
        self._build_menu()
        derecha = tk.Frame(self.cuerpo, bg="white")
        derecha.pack(side="left", expand=True, fill="both")
        self._build_pie(derecha)
        self.paginas = {k: tk.Frame(derecha, bg="white") for k, _ in self.PASOS}
        self._build_datos(self.paginas["datos"])
        self._build_plan(self.paginas["plan"])
        self._build_proyecto(self.paginas["proyecto"])
        self._build_informe(self.paginas["informe"])
        self._build_valoracion(self.paginas["valoracion"])
        self.revision = ui.desplazable(self.paginas["revisar"])
        for var in [v for v, _ in self._vars_datos.values()] + [
                *self._vars_dias.values(), *self._vars_opciones.values(), *self._vars_val.values(),
                self.var_puntaje, self.var_fecha_informe, self.var_fecha_val]:
            var.trace_add("write", self._cambio_formulario)
        self.refrescar()

    def destroy(self):
        if self._espera is not None:
            self.after_cancel(self._espera)
            self._espera = None
        super().destroy()

    # --- pasos ---
    def pasos(self):
        """Los pasos de este grupo: el del proyecto de evaluación, solo si lo lleva."""
        return [k for k, _ in self.PASOS if k != "proyecto" or (self._datos and self._datos.get("con_proyecto"))]

    def _acomodar_menu(self):
        for f, *_ in self._menu.values():
            f.pack_forget()
        for k in self.pasos():
            self._menu[k][0].pack(fill="x", pady=1)

    def _build_menu(self):
        menu = tk.Frame(self.cuerpo, bg="white", width=tema.px(236))
        menu.pack(side="left", fill="y", padx=(16, 0), pady=(0, 16))
        menu.pack_propagate(False)
        tk.Frame(self.cuerpo, bg=tema.BORDE, width=1).pack(side="left", fill="y", padx=(12, 4), pady=(0, 16))
        self._menu = {}
        for i, (clave, titulo) in enumerate(self.PASOS, 1):
            f = tk.Frame(menu, bg="white", cursor="hand2", padx=10, pady=9)
            f.pack(fill="x", pady=1)
            num = tk.Label(f, text=str(i), width=3, bg="#e8edf1", fg=tema.GRIS, font=(tema.FUENTE, 10, "bold"), pady=3)
            num.pack(side="left", padx=(0, 10))
            textos = tk.Frame(f, bg="white")
            textos.pack(side="left", fill="x", expand=True)
            nombre = tk.Label(textos, text=titulo, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 10, "bold"), anchor="w")
            nombre.pack(fill="x")
            estado = tk.Label(textos, bg="white", font=(tema.FUENTE, 9), anchor="w")
            estado.pack(fill="x")
            for w in (f, num, textos, nombre, estado):
                w.bind("<Button-1>", lambda e, c=clave: self.ir(c))
            self._menu[clave] = f, num, textos, nombre, estado

    def _build_pie(self, parent):
        """Guardar siempre a la vista, fuera de la zona que se desplaza."""
        pie = tk.Frame(parent, bg="white", padx=16, pady=12)
        pie.pack(side="bottom", fill="x")
        self.btn_siguiente = ui.Boton(pie, "Siguiente paso  →", self._siguiente)
        self.btn_siguiente.pack(side="right")
        self.btn_guardar = ui.Boton(pie, "Guardar", self.guardar, "exito")
        if self._edita:
            self.btn_guardar.pack(side="right", padx=8)
        self.lbl_pie = tk.Label(pie, bg="white", font=(tema.FUENTE, 10), anchor="w", justify="left")
        self.lbl_pie.pack(side="left", fill="x", expand=True)
        self.lbl_pie.bind("<Configure>", lambda e: self.lbl_pie.config(wraplength=max(e.width, 120)))

    def ir(self, paso):
        """Muestra un paso. Lo escrito en los demás se conserva."""
        self.paso = paso
        for k, p in self.paginas.items():
            p.pack_forget()
            fondo = tema.ELEGIDO if k == paso else "white"
            f, _, textos, nombre, estado = self._menu[k]
            for w in (f, textos, nombre, estado):
                w.config(bg=fondo)
        self.paginas[paso].pack(expand=True, fill="both")
        if paso == "revisar":
            self._revisar()
        self._pintar_pie()

    def _siguiente(self):
        claves = self.pasos()
        self.ir(claves[min(claves.index(self.paso) + 1, len(claves) - 1)])

    def _poner_estado(self, paso, texto, color, completo=False):
        _, num, _, _, estado = self._menu[paso]
        estado.config(text=texto, fg=color)
        i = self.pasos().index(paso) + 1
        num.config(text="✔" if completo else str(i), bg=tema.EXITO if completo else "#e8edf1",
                   fg="white" if completo else tema.GRIS)

    def _actualizar_pasos(self):
        """Vuelve a leer lo guardado y pone en cada paso lo que falta."""
        d = self._datos = database.obtener_datos_cuaderno(self.id_grupo())
        self._pendientes = generador.pendientes(d)
        self._acomodar_menu()
        faltan = [p for p in self._pendientes if p["obligatorio"]]

        n = sum(1 for p in faltan if p["paso"] == "datos")
        if self._nuevo:
            self._poner_estado("datos", "Revise lo sugerido y guarde", tema.AVISO)
        else:
            self._poner_estado("datos", _n(n, "dato por corregir", "datos por corregir") if n else "Completo",
                               tema.PELIGRO if n else tema.EXITO, not n)

        acts = [a for u in d["unidades"] for a in u["actividades"]]
        horas, carga = sum(a.get("horas") or 0 for a in acts), d.get("carga_horaria")
        pasadas = sum(1 for a in acts if a.get("impartida") is None and a.get("fecha") and a["fecha"] <= date.today())
        if not acts:
            self._poner_estado("plan", "Sin actividades" if d["unidades"] else "Sin unidades",
                               tema.AVISO if d["unidades"] else tema.PELIGRO)
        elif pasadas:
            self._poner_estado("plan", f"{pasadas} por marcar", tema.AVISO)
        elif carga and abs(horas - carga) > 0.01:
            self._poner_estado("plan", f"{horas:g} de {carga:g} horas", tema.AVISO)
        else:
            completo = all(a.get("impartida") is not None for a in acts)
            self._poner_estado("plan", "Completo" if completo else "Al día", tema.EXITO, completo)

        if d.get("con_proyecto"):
            evs = [ev for u in d["unidades"] for ev in u["evaluaciones"]]
            listas = sum(1 for ev in evs if ev["instrumento"] and ev["fecha"])
            completo = bool(evs) and not any(p["paso"] == "proyecto" for p in self._pendientes)
            self._poner_estado("proyecto", "Completo" if completo else f"{listas} de {len(evs)} evaluaciones listas" if evs
                               else "Sin evaluaciones", tema.EXITO if completo else tema.GRIS, completo)
            self._cargar_proyecto()

        textos = [(d.get(c) or "").strip() for c, _ in self.CONCLUSIONES]
        listos = sum(1 for t in textos if t and not CORCHETES.search(t))
        self._poner_estado("informe", "Completo" if listos == len(textos) else f"{listos} de {len(textos)} textos listos",
                           tema.EXITO if listos == len(textos) else tema.GRIS, listos == len(textos))
        claves = [c for c, _ in self.PREGUNTAS] + ["val_puntaje"]
        dadas = sum(1 for c in claves if d.get(c) is not None)
        self._poner_estado("valoracion", "Completa" if dadas == len(claves) else f"{dadas} de {len(claves)} respuestas",
                           tema.EXITO if dadas == len(claves) else tema.GRIS, dadas == len(claves))
        avisos = len(self._pendientes) - len(faltan)
        self._poner_estado("revisar", _n(len(faltan), "obligatorio pendiente", "obligatorios pendientes") if faltan else
                           "Ya se puede generar" if avisos else "Listo para generar",
                           tema.PELIGRO if faltan else tema.EXITO, not self._pendientes)
        if self.paso == "revisar":
            self._revisar()

    # --- cambios sin guardar ---
    def _formulario(self):
        """Lo que hay escrito en los pasos con formulario."""
        v = {k: var.get().strip() for k, (var, _) in self._vars_datos.items()}
        v.update({f"dia {d}": bool(var.get()) for d, var in self._vars_dias.items()})
        v.update({k: bool(var.get()) for k, var in self._vars_opciones.items()})
        informe = {k: t.get("1.0", tk.END).strip() for k, t in self._txt_concl.items()}
        informe.update({k: var.get() for k, var in self._vars_val.items()})
        informe.update(puntaje=self.var_puntaje.get(), f1=self.var_fecha_informe.get().strip(),
                       f2=self.var_fecha_val.get().strip())
        return {"datos": v, "informe": informe}

    def _cambiados(self):
        actual = self._formulario()
        return [k for k in actual if self._inicial and actual[k] != self._inicial[k]]

    def _cambio_formulario(self, *_):
        """Algo cambió en pantalla: se revisa una vez, cuando terminen todos los cambios seguidos."""
        if self._espera is None:
            self._espera = self.after_idle(self._revisar_formulario)

    def _revisar_formulario(self):
        self._espera = None
        for clave, (var, _) in self._vars_datos.items():
            lbl, ayuda, obligatorio = self._notas_datos[clave]
            falta = obligatorio and not var.get().strip()
            lbl.config(text="Falta" if falta else ayuda, fg=tema.PELIGRO if falta else tema.GRIS)
            self._marcar_campo(clave, False)
        self._contar_clases()
        self._sugerir_proyecto()
        for clave, t in self._txt_concl.items():
            self._pintar_texto(clave, t)
        for pintar in self._pintar_botones:
            pintar()
        self._pintar_pie()

    def _pintar_pie(self, error=None):
        cambios = bool(self._cambiados())
        self.btn_guardar.habilitar(cambios or self._nuevo)
        self.btn_siguiente.habilitar(self.paso != "revisar")
        if error:
            texto, color = "⚠  " + error, tema.PELIGRO
        elif not self._edita:
            texto, color = "Su rol solo permite consultar el cuaderno.", tema.GRIS
        elif cambios:
            texto, color = "●  Hay cambios sin guardar", tema.AVISO
        elif self._nuevo:
            texto, color = "Cuaderno nuevo con datos sugeridos: revíselos y guarde.", tema.AVISO
        elif self.paso == "plan":
            texto, color = "El plan se guarda solo. Clic en «¿Impartida?» para marcar; doble clic para editar.", tema.GRIS
        else:
            texto, color = "✔  Todo guardado", tema.GRIS
        self.lbl_pie.config(text=texto, fg=color)

    def guardar(self):
        """Guarda los formularios con cambios. False si algún dato no es válido."""
        cambiados = ["datos"] if self._nuevo else []
        cambiados += [k for k in self._cambiados() if k not in cambiados]
        return all(self._guardar_datos() if k == "datos" else self._guardar_informe() for k in cambiados)

    def puede_salir(self):
        """Ofrece guardar lo escrito. False si el docente decide quedarse o un dato no es válido."""
        if not self._cambiados():
            return True
        r = messagebox.askyesnocancel("Cuaderno sin guardar",
                                      "Hay cambios sin guardar en el Cuaderno Docente.\n\n¿Desea guardarlos?")
        if r is None:
            return False
        if r:
            return self.guardar()
        self.cargar()  # Descarta lo escrito
        return True

    def refrescar_si_no_hay_cambios(self):
        if self._cambiados():
            self._actualizar_pasos()  # Las notas o la asistencia pudieron cambiar
        else:
            self.refrescar()

    def _grupo_elegido(self):
        nuevo = self.id_grupo()
        self.grupo.poner(self._cargado)  # Lo pendiente se guarda en el grupo que está en pantalla
        if self.puede_salir():
            self.grupo.poner(nuevo)
            super()._grupo_elegido()

    # --- piezas de los formularios ---
    @staticmethod
    def _titulo(parent, texto, ayuda=""):
        ui.etiqueta(parent, texto, font=(tema.FUENTE, 13, "bold")).pack(fill="x")
        if ayuda:
            lbl = ui.ayuda(parent, ayuda, font=(tema.FUENTE, 10))
            lbl.pack(fill="x", pady=(2, 0))
            ajustar(lbl)

    def _campo_fecha(self, parent, texto):
        f = tk.Frame(parent, bg="white")
        f.pack(fill="x", pady=(18, 0))
        ui.etiqueta(f, texto).pack(side="left")
        var = tk.StringVar(self)
        ui.entrada(f, textvariable=var, width=12, font=(tema.FUENTE, 10), bd=5, justify="center").pack(side="left", padx=8)
        ui.Boton(f, "Hoy", lambda: var.set(date.today().isoformat()), padx=10, pady=4).pack(side="left")
        ui.ayuda(f, "AAAA-MM-DD").pack(side="left", padx=8)
        return var

    # --- Datos generales ---
    def _build_datos(self, pagina):
        form = tk.Frame(ui.desplazable(pagina), bg="white", padx=16, pady=2)
        form.pack(fill="both")
        self._vars_datos, self._campos_datos, self._notas_datos = {}, {}, {}
        for n, (titulo, campos) in enumerate(self.SECCIONES_DATOS):
            ui.etiqueta(form, titulo, font=(tema.FUENTE, 12, "bold")).pack(fill="x", pady=(14 if n else 0, 2))
            rejilla = tk.Frame(form, bg="white")
            rejilla.pack(fill="x")
            rejilla.columnconfigure((0, 1), weight=1, uniform="c")
            for i, (clave, etiqueta, tipo, ayuda) in enumerate(campos):
                celda = tk.Frame(rejilla, bg="white")
                celda.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0 if i % 2 == 0 else 18, 0), pady=5)
                cab = tk.Frame(celda, bg="white")
                cab.pack(fill="x", pady=(0, 3))
                ui.etiqueta(cab, etiqueta).pack(side="left")
                nota = ui.ayuda(cab, ayuda)
                nota.pack(side="right")
                var = tk.StringVar(self)
                w = ttk.Combobox(celda, textvariable=var, values=NIVELES_FORMACION) if tipo == "combo" else \
                    ui.entrada(celda, textvariable=var, font=(tema.FUENTE, 10), bd=6)
                w.pack(fill="x")
                self._vars_datos[clave], self._campos_datos[clave] = (var, tipo), w
                self._notas_datos[clave] = nota, ayuda, etiqueta.endswith("*")
            if titulo == "Fechas y horario":
                dias = tk.Frame(form, bg="white")
                dias.pack(fill="x", pady=(8, 0))
                ui.etiqueta(dias, "Días de clase").pack(side="left", padx=(0, 8))
                self._vars_dias = {}
                for dia in generador.DIAS:
                    self._vars_dias[dia] = tk.BooleanVar(self)
                    ui.casilla(dias, dia[:3], self._vars_dias[dia]).pack(side="left", padx=(0, 6))
                self.lbl_clases = ui.ayuda(form, "")
                self.lbl_clases.pack(fill="x", pady=(2, 0))

        self._build_opciones(form)

    def _build_opciones(self, form):
        ui.etiqueta(form, "Opciones de este grupo", font=(tema.FUENTE, 12, "bold")).pack(fill="x", pady=(18, 0))
        ui.ayuda(form, "Opcional. Solo cambia este grupo.").pack(fill="x", pady=(0, 6))
        self._vars_opciones, self._notas_opciones = {}, {}
        for clave, texto, ayuda in self.OPCIONES:
            self._vars_opciones[clave] = tk.BooleanVar(self)
            ui.casilla(form, texto, self._vars_opciones[clave]).pack(anchor="w")
            nota = self._notas_opciones[clave] = ui.ayuda(form, ayuda)
            nota.pack(fill="x", padx=(28, 0), pady=(0, 8))
            ajustar(nota)

    def _sugerir_proyecto(self):
        """En los cursos largos lo recuerda junto a la casilla; nunca lo activa ni lo exige."""
        try:
            horas = numero(self._vars_datos["carga_horaria"][0].get()) or 0
        except ValueError:
            horas = 0
        nota = dict((k, a) for k, _, a in self.OPCIONES)["con_proyecto"]
        sugerir = horas > proyecto.HORAS_SUGERIDO and not self._vars_opciones["con_proyecto"].get()
        if sugerir:
            nota += f" El instructivo de INATEC lo pide en cursos de más de {proyecto.HORAS_SUGERIDO} horas."
        self._notas_opciones["con_proyecto"].config(text=nota)

    def _marcar_campo(self, clave, mal):
        w = self._campos_datos[clave]
        if not isinstance(w, ttk.Combobox):
            w.config(highlightbackground=tema.PELIGRO if mal else tema.BORDE,
                     highlightcolor=tema.PELIGRO if mal else tema.PRIMARIO)

    def _contar_clases(self):
        """Cuántas clases caben entre las fechas: ayuda a notar una fecha mal escrita."""
        textos = [self._vars_datos[k][0].get().strip() for k in ("fecha_inicio", "fecha_fin")]
        dias = [d for d, v in self._vars_dias.items() if v.get()]
        texto, color = "", tema.GRIS
        if all(textos) and not any(validar_fecha(t) for t in textos):
            ini, fin = map(date.fromisoformat, textos)
            if fin < ini:
                texto, color = "La fecha de finalización es anterior a la de inicio.", tema.PELIGRO
            elif dias:
                clases = sum(1 for f in fechas.calendario(ini, dias, 400)[0] if f <= fin)
                texto = f"{_n(clases, 'clase')} entre esas fechas, sin contar los feriados nacionales."
        self.lbl_clases.config(text=texto, fg=color)

    def _error_datos(self, clave, texto):
        """Lleva al campo con el problema. Devuelve False para que quien guarda se detenga."""
        self.ir("datos")
        self._marcar_campo(clave, True)
        self._campos_datos[clave].focus_set()
        self._pintar_pie(texto)
        return False

    def _guardar_datos(self):
        """True si quedó guardado."""
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return False
        self.update_idletasks()  # Lo que esté por pintarse borraría la marca del error
        datos = {}
        for clave, (var, tipo) in self._vars_datos.items():
            texto = var.get().strip()
            if tipo == "numero":
                try:
                    datos[clave] = numero(texto)
                except ValueError:
                    return self._error_datos(clave, f"«{texto}» no es un número.")
                if datos[clave] is not None and not 0 <= datos[clave] < float("inf"):
                    return self._error_datos(clave, f"«{texto}» no es válido.")
            else:
                error = validar_fecha(texto) if tipo == "fecha" else None
                if error:
                    return self._error_datos(clave, error)
                datos[clave] = texto or None
        if datos["fecha_inicio"] and datos["fecha_fin"] and datos["fecha_fin"] < datos["fecha_inicio"]:
            return self._error_datos("fecha_fin", "La fecha de finalización es anterior a la de inicio.")
        en_uso = database.grupo_con_codigo(datos["codigo_grupo"], id_g)
        if en_uso:
            return self._error_datos("codigo_grupo", f"El código {datos['codigo_grupo']} ya lo usa otro grupo: {en_uso}")
        datos["dias_clase"] = ",".join(d for d, v in self._vars_dias.items() if v.get())
        datos.update({k: int(v.get()) for k, v in self._vars_opciones.items()})
        database.guardar_cuaderno(id_g, datos, self.usuario_id)
        self._guardado("datos")
        if datos["con_ponderacion"] and not notas.pesos_completos(database.obtener_pesos(id_g).values()) \
                and self.editar_pesos():
            self._guardado("datos")
        return True

    def _guardado(self, parte):
        self._nuevo = False
        self._inicial[parte] = self._formulario()[parte]
        self._cargar_plan()  # La carga horaria se compara con las horas del plan
        self._pintar_pie()
        ui.avisar(self, "Datos generales guardados" if parte == "datos" else "Informe y valoración guardados")

    # --- Plan calendario ---
    def _build_plan(self, pagina):
        bar = tk.Frame(pagina, bg="white", padx=16)
        bar.pack(fill="x", pady=(0, 10))
        if self._edita:
            ui.Boton(bar, "＋  Actividad", self._nueva_actividad, "primario").pack(side="left", padx=(0, 8))
            ui.Boton(bar, "＋  Unidad", self.nueva_unidad).pack(side="left", padx=(0, 8))
        self.btn_plan = (ui.Boton(bar, "Editar", self._editar_plan), ui.Boton(bar, "Eliminar", self._eliminar_plan, "peligro"))
        if self._edita:
            self.btn_plan[1].pack(side="right")
            self.btn_plan[0].pack(side="right", padx=8)
        res = tk.Frame(pagina, bg="#f7f9fa", padx=14, pady=8)
        res.pack(fill="x", padx=16, pady=(0, 10))
        self.lbl_horas = tk.Label(res, bg="#f7f9fa", font=(tema.FUENTE, 11, "bold"))
        self.lbl_horas.pack(side="left")
        self.lbl_impartidas = ui.ayuda(res, "")
        self.lbl_impartidas.pack(side="left", padx=14)
        self.btn_marcar = ui.Boton(res, "", self.marcar_con_asistencia, pady=4)
        marco = tk.Frame(pagina, bg="white")
        marco.pack(expand=True, fill="both", padx=16)
        cols = ("horas", "fecha", "impartida", "incidencias", "estrategia")
        self.tree_plan = ttk.Treeview(marco, columns=cols, show="tree headings", selectmode="browse")
        sb = ttk.Scrollbar(marco, orient="vertical", command=self.tree_plan.yview)
        self.tree_plan.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree_plan.heading("#0", text="Unidad / Actividad", anchor="w")
        self.tree_plan.column("#0", width=tema.px(280), minwidth=tema.px(180))
        for col, t, w in zip(cols, ("Horas", "Fecha", "¿Impartida?", "Incidencias", "Recuperación"),
                             (62, 110, 105, 150, 150)):
            lado = "center" if col in ("horas", "impartida") else "w"
            self.tree_plan.heading(col, text=t, anchor=lado)
            self.tree_plan.column(col, width=tema.px(w), minwidth=tema.px(min(w, 105)), anchor=lado, stretch=w > 110)
        self.tree_plan.tag_configure("unidad", background="#eef1f4", font=(tema.FUENTE, 10, "bold"))
        self.tree_plan.tag_configure("vencida", foreground="#8a5a0b", background="#fdf3e1")
        self.tree_plan.tag_configure("no", foreground=tema.PELIGRO)
        self.tree_plan.pack(side="left", expand=True, fill="both")
        self.tree_plan.bind("<Double-1>", lambda e: (self._editar_plan(), "break")[1])
        self.tree_plan.bind("<<TreeviewSelect>>", lambda e: self._sel_plan())
        self.tree_plan.bind("<ButtonRelease-1>", self._clic_plan)

    def _sel_plan(self):
        for b in self.btn_plan:
            b.habilitar(bool(self.tree_plan.selection()))

    def _clic_plan(self, e):
        """En la columna «¿Impartida?» se marca sin abrir el formulario."""
        fila = self.tree_plan.identify_row(e.y)
        if not self._edita or not fila.startswith("a") or self.tree_plan.identify_column(e.x) != "#3":
            return
        menu = tk.Menu(self, tearoff=0, font=(tema.FUENTE, 10), bg="white", fg=tema.TINTA, activebackground=tema.ELEGIDO,
                       activeforeground=tema.TINTA, relief="flat")
        id_a = int(fila[1:])
        menu.add_command(label="Sí, se impartió", command=lambda: self.marcar([id_a], 1))
        menu.add_command(label="No: explicar qué pasó…", command=lambda: self._editar_actividad(id_a, impartida=0))
        menu.add_separator()
        menu.add_command(label="Sin marcar", command=lambda: self.marcar([id_a], None))
        menu.tk_popup(e.x_root, e.y_root)

    def marcar(self, ids, valor):
        if self._puede_editar():
            database.marcar_impartidas(ids, valor)
            self._cargar_plan()

    def _con_asistencia(self):
        """Actividades sin marcar cuya fecha tiene lista de asistencia: esa clase sí se dio."""
        dadas = {s["fecha"] for s in self._datos["sesiones"]}
        return [a[0] for a in self._plan if a[6] is None and a[5] and date.fromisoformat(a[5]) in dadas]

    def marcar_con_asistencia(self):
        ids = self._con_asistencia()
        if ids and self._edita and messagebox.askyesno(
                "Marcar clases dadas", f"{_n(len(ids), 'actividad tiene', 'actividades tienen')} lista de asistencia en su "
                "fecha.\n\n¿Desea marcarlas como impartidas?"):
            self.marcar(ids, 1)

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
        self._editar_actividad(int(sel[0][1:]))

    def _editar_actividad(self, id_act, **cambios):
        """cambios: valores que el formulario trae ya puestos, por ejemplo impartida=0."""
        if not self._puede_editar():
            return
        a = next(p for p in database.obtener_plan(self.id_grupo()) if p[0] == id_act)
        if "impartida" in cambios:
            a = (*a[:6], cambios["impartida"], *a[7:])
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

    # --- Proyecto de evaluación ---
    def _build_proyecto(self, pagina):
        cab = tk.Frame(pagina, bg="white", padx=16)
        cab.pack(fill="x", pady=(0, 10))
        self.btn_proyecto = ui.Boton(cab, "Editar", self._editar_proyecto)
        if self._edita:
            self.btn_proyecto.pack(side="right", padx=(8, 0))
            ui.Boton(cab, "Ir a Calificaciones", lambda: self.corregir("calificaciones")).pack(side="right", padx=(12, 0))
        textos = tk.Frame(cab, bg="white")
        textos.pack(side="left", fill="x", expand=True)
        self._titulo(textos, "Proyecto de evaluación", "Sale una hoja por unidad. Doble clic en una unidad o evaluación para "
                     "completarla. Las evaluaciones se crean en Calificaciones; al tocar su título allí, también "
                     "puede calificarlas con lista de cotejo o escala.")
        for lbl in textos.winfo_children():
            lbl.config(width=1)  # Sin esto el texto y el ancho de la página se empujan uno al otro sin fin
        marco = tk.Frame(pagina, bg="white")
        marco.pack(expand=True, fill="both", padx=16)
        cols = ("instrumento", "fecha", "puntos")
        self.tree_proyecto = ttk.Treeview(marco, columns=cols, show="tree headings", selectmode="browse")
        sb = ttk.Scrollbar(marco, orient="vertical", command=self.tree_proyecto.yview)
        self.tree_proyecto.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree_proyecto.heading("#0", text="Unidad / Evaluación", anchor="w")
        self.tree_proyecto.column("#0", width=tema.px(400), minwidth=tema.px(220))
        for col, t, w, lado in (("instrumento", "Instrumento", 170, "w"), ("fecha", "Fecha", 110, "w"),
                                ("puntos", "Puntos", 70, "center")):
            self.tree_proyecto.heading(col, text=t, anchor=lado)
            self.tree_proyecto.column(col, width=tema.px(w), minwidth=tema.px(w), anchor=lado, stretch=col == "instrumento")
        self.tree_proyecto.tag_configure("unidad", background="#eef1f4", font=(tema.FUENTE, 10, "bold"))
        self.tree_proyecto.tag_configure("capacidad", foreground=tema.GRIS)
        self.tree_proyecto.tag_configure("falta", foreground=tema.AVISO)
        self.tree_proyecto.pack(side="left", expand=True, fill="both")
        self.tree_proyecto.bind("<Double-1>", lambda e: (self._editar_proyecto(), "break")[1])
        self.tree_proyecto.bind("<<TreeviewSelect>>",
                                lambda e: self.btn_proyecto.habilitar(bool(self.tree_proyecto.selection())))

    def _cargar_proyecto(self):
        t = self.tree_proyecto
        elegido, arriba = t.selection(), t.yview()[0]
        t.delete(*t.get_children())
        capacidades, _ = database.obtener_proyecto(self.id_grupo())
        ids = {num: i for i, num, _ in database.obtener_unidades(self.id_grupo())}
        for u in self._datos["unidades"]:
            id_u, capacidad = ids[u["numero"]], capacidades.get(ids[u["numero"]])
            nodo = t.insert("", "end", iid=f"u{id_u}", open=True, tags=("unidad",),
                            text=f"Unidad {generador.romano(u['numero'])}: {u['nombre']}",
                            values=("", "", f"{sum(ev['puntos'] for ev in u['evaluaciones']):g}"))
            t.insert(nodo, "end", iid=f"c{id_u}", tags=("capacidad",) if capacidad else ("falta",),
                     text="Evalúa: " + textwrap.shorten(capacidad, 48, placeholder="…") if capacidad else "Falta qué capacidades evalúa")
            for ev in u["evaluaciones"]:
                t.insert(nodo, "end", iid=f"e{ev['id']}", text=ev["nombre"], values=(
                    ev["instrumento"] or "—", ui.fecha_corta(ev["fecha"].isoformat()) if ev["fecha"] else "—",
                    f"{ev['puntos']:g}"), tags=() if ev["instrumento"] and ev["fecha"] else ("falta",))
        t.selection_set([i for i in elegido if t.exists(i)])
        t.yview_moveto(arriba)
        self.btn_proyecto.habilitar(bool(t.selection()))

    def _editar_proyecto(self):
        sel = self.tree_proyecto.selection()
        if not sel or not self._puede_editar():
            return
        tipo, ident = sel[0][0], int(sel[0][1:])
        capacidades, evaluaciones = database.obtener_proyecto(self.id_grupo())
        if tipo == "e":
            instrumento, fecha = evaluaciones[ident]
            nombre = next(e[3] for e in database.obtener_evaluaciones(self.id_grupo()) if e[0] == ident)
            por_criterios = ident in database.obtener_instrumentos(self.id_grupo())
            d = pedir(self, "Evaluación", [
                ("nombre", "Actividad a evaluar", "fijo", nombre, None),
                ("instrumento", "Instrumento de evaluación", "fijo" if por_criterios else "combo", instrumento or "",
                 "Se cambia en Calificaciones, con sus criterios." if por_criterios else proyecto.INSTRUMENTOS),
                ("fecha", "Fecha de evaluación", "fecha", fecha or "", "AAAA-MM-DD")])
            if d:
                database.guardar_instrumento(ident, d["instrumento"], d["fecha"])
        else:
            d = pedir(self, "Qué evalúa la unidad", [
                ("capacidad", "Elemento de competencia o capacidades a evaluar", "area", capacidades.get(ident) or "", None)])
            if d:
                database.guardar_capacidad(ident, d["capacidad"])
        if d:
            self._actualizar_pasos()

    # --- Informe Memoria ---
    def _build_informe(self, pagina):
        form = tk.Frame(ui.desplazable(pagina), bg="white", padx=16, pady=2)
        form.pack(fill="both")
        cab = tk.Frame(form, bg="white")
        cab.pack(fill="x")
        if self._edita:
            ui.Boton(cab, "Proponer borrador", self._proponer_borrador, "primario").pack(side="right", padx=(12, 0))
        textos = tk.Frame(cab, bg="white")
        textos.pack(side="left", fill="x", expand=True)
        self._titulo(textos, "Informe Memoria", "El borrador redacta las conclusiones con las cifras del grupo. Complete "
                     "usted lo que quede entre [corchetes].")
        self._txt_concl, self._chips = {}, {}
        for clave, etiqueta in self.CONCLUSIONES:
            f = tk.Frame(form, bg="white")
            f.pack(fill="x", pady=(14, 3))
            ui.etiqueta(f, etiqueta, font=(tema.FUENTE, 10, "bold")).pack(side="left")
            self._chips[clave] = tk.Label(f, bg="white", font=(tema.FUENTE, 9, "bold"))
            self._chips[clave].pack(side="right")
            t = self._txt_concl[clave] = ui.area(form, height=4, spacing1=1, spacing3=2)
            t.tag_configure("corchete", background="#fbe3b5", foreground="#7a4d06")
            t.bind("<<Modified>>", lambda e: (e.widget.edit_modified(False), self._cambio_formulario()))
            t.pack(fill="x")
        self.var_fecha_informe = self._campo_fecha(form, "Fecha de entrega del informe")

    def _pintar_texto(self, clave, t):
        """Resalta lo que falta completar y lo resume al lado del título."""
        texto = t.get("1.0", "end-1c")
        t.tag_remove("corchete", "1.0", tk.END)
        huecos = list(CORCHETES.finditer(texto))
        for h in huecos:
            t.tag_add("corchete", f"1.0+{h.start()}c", f"1.0+{h.end()}c")
        self._chips[clave].config(
            text="Vacío" if not texto.strip() else _n(len(huecos), "parte por completar", "partes por completar")
            if huecos else "✔ Listo",
            fg=tema.GRIS if not texto.strip() else tema.AVISO if huecos else tema.EXITO)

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
        ui.avisar(self, "Borrador listo: complete los [corchetes] y guarde")

    # --- Valoración del curso ---
    def _build_valoracion(self, pagina):
        form = tk.Frame(ui.desplazable(pagina), bg="white", padx=16, pady=2)
        form.pack(fill="both")
        self._titulo(form, "Valoración del curso", "Su opinión sobre las condiciones en que dio el curso. "
                     "Otro clic en la respuesta la quita.")
        self._vars_val, self._pintar_botones = {}, []
        tabla = tk.Frame(form, bg="white")
        tabla.pack(fill="x", pady=(10, 0))
        for clave, pregunta in self.PREGUNTAS:
            f = tk.Frame(tabla, bg="white", pady=6)
            f.pack(fill="x")
            tk.Frame(tabla, bg="#e6ebef", height=1).pack(fill="x")
            self._vars_val[clave] = tk.StringVar(self)
            self._opciones(f, self._vars_val[clave], (("Sí", "1"), ("No", "0")), 6).pack(side="right", padx=(12, 0))
            lbl = tk.Label(f, text=pregunta, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 10), anchor="w", justify="left")
            lbl.pack(side="left", fill="x", expand=True)
            ajustar(lbl)
        ui.etiqueta(form, "Valoración de la asesoría recibida, de 0 a 10", font=(tema.FUENTE, 10, "bold")).pack(
            fill="x", pady=(18, 6))
        self.var_puntaje = tk.StringVar(self)
        self._opciones(form, self.var_puntaje, [(str(i), str(i)) for i in range(11)], 4).pack(anchor="w")
        self.var_fecha_val = self._campo_fecha(form, "Fecha de la valoración")

    def _opciones(self, parent, var, opciones, ancho):
        """Botones de una sola elección. Se pueden recorrer con Tab y pulsar con la barra espaciadora."""
        f = tk.Frame(parent, bg="white")
        botones = {}
        for texto, valor in opciones:
            b = botones[valor] = tk.Button(f, text=texto, width=ancho, relief="flat", bd=0, pady=5, cursor="hand2",
                                           font=(tema.FUENTE, 10, "bold"), activebackground=tema.ELEGIDO,
                                           command=lambda v=valor: var.set("" if var.get() == v else v))
            b.pack(side="left", padx=(0, 4))

        def pintar():
            for valor, b in botones.items():
                si = var.get() == valor
                b.config(bg=tema.PRIMARIO if si else "#e8edf1", fg="white" if si else tema.TINTA)
        self._pintar_botones.append(pintar)
        pintar()
        return f

    def _guardar_informe(self):
        """True si quedó guardado."""
        id_g = self.id_grupo()
        if not id_g or not self._puede_editar():
            return False
        for var, paso in ((self.var_fecha_informe, "informe"), (self.var_fecha_val, "valoracion")):
            error = validar_fecha(var.get().strip())
            if error:
                self.ir(paso)
                self._pintar_pie(error)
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

    # --- Revisar y generar ---
    def _revisar(self):
        """Pinta el resultado de la revisión, hecha con lo que está guardado."""
        for w in self.revision.winfo_children():
            w.destroy()
        d, pendientes = self._datos, self._pendientes
        hoja = tk.Frame(self.revision, bg="white", padx=16, pady=2)
        hoja.pack(fill="both")
        faltan = [p for p in pendientes if p["obligatorio"]]
        avisos = [p for p in pendientes if not p["obligatorio"]]
        etapa = minimos.etapa(d)

        if faltan:
            color, fondo, titulo = tema.PELIGRO, "#fdecea", "Todavía no se puede generar"
            texto = f"Complete {_n(len(faltan), 'punto obligatorio', 'puntos obligatorios')} de la lista de abajo."
        elif avisos:
            color, fondo, titulo = tema.EXITO, "#e8f5ec", "Ya se puede generar"
            texto = "No falta nada obligatorio. " + (
                "Hay 1 punto recomendado: puede completarlo" if len(avisos) == 1 else
                f"Hay {len(avisos)} puntos recomendados: puede completarlos") + " ahora o generar así."
        else:
            color, fondo, titulo = tema.EXITO, "#e8f5ec", "Todo listo"
            texto = "El cuaderno está completo."
        if etapa["estado"] != "terminado" and not faltan:
            texto += " El curso aún no termina, así que el Excel saldría con las cifras de hoy."
        panel = tk.Frame(hoja, bg=fondo)
        panel.pack(fill="x")
        tk.Frame(panel, bg=color, width=5).pack(side="left", fill="y")
        self.btn_generar = ui.Boton(panel, "Generar Excel", self._generar, "primario", pady=9)
        self.btn_generar.pack(side="right", padx=16, pady=14)
        self.btn_generar.habilitar(not faltan)
        f = tk.Frame(panel, bg=fondo, padx=14, pady=12)
        f.pack(side="left", fill="x", expand=True)
        tk.Label(f, text=titulo, bg=fondo, fg=color, font=(tema.FUENTE, 14, "bold"), anchor="w").pack(fill="x")
        lbl = tk.Label(f, text=texto, bg=fondo, fg=tema.TINTA, font=(tema.FUENTE, 10), anchor="w", justify="left")
        lbl.pack(fill="x")
        ajustar(lbl)

        self._que_lleva(hoja, d)
        r = generador.resumen(d)
        cab = tk.Frame(hoja, bg="white")
        cab.pack(fill="x", pady=(18, 8))
        ui.etiqueta(cab, "Mínimos de INATEC", font=(tema.FUENTE, 12, "bold")).pack(side="left")
        ui.ayuda(cab, f"{_n(r['matricula_inicial']['total'], 'matriculado')}, {r['matricula_final']['total']} activos  ·  "
                 f"{_n(len(d['sesiones']), 'clase registrada', 'clases registradas')}").pack(side="right")
        fila = tk.Frame(hoja, bg="white")
        fila.pack(fill="x")
        for k, i in enumerate(minimos.evaluar(d)):
            fila.columnconfigure(k, weight=1, uniform="m")
            celda = tk.Frame(fila, bg="white")
            celda.grid(row=0, column=k, sticky="new", padx=(0 if k == 0 else 20, 0))
            indicador(celda, i).pack(fill="x")
            lbl = ui.ayuda(celda, i["detalle"])
            lbl.pack(fill="x", pady=(5, 0))
            ajustar(lbl)

        for titulo, grupo, simbolo, tono in (("Obligatorio para generar", faltan, "✖", tema.PELIGRO),
                                             ("Recomendado", avisos, "○", tema.AVISO)):
            if grupo:
                ui.etiqueta(hoja, titulo, font=(tema.FUENTE, 12, "bold")).pack(fill="x", pady=(20, 0))
                ui.ayuda(hoja, "Sin esto no se puede generar el Excel." if grupo is faltan else
                         "Puede generar el Excel sin esto: esas partes saldrán en blanco o con lo que haya hoy."
                         ).pack(fill="x", pady=(0, 4))
            for p in grupo:
                self._pendiente(hoja, p, simbolo, tono)

    def _que_lleva(self, parent, d):
        """Las hojas opcionales de este grupo y dónde se cambian."""
        f = tk.Frame(parent, bg="white")
        f.pack(fill="x", pady=(12, 0))
        ui.Boton(f, "Cambiar", lambda: self.ir("datos"), padx=10, pady=4).pack(side="right", padx=(12, 0))
        lbl = ui.ayuda(f, "El Excel lleva: portada, plan, " + ("asistencia, " if generador.con_asistencia(d) else "")
                       + ("proyecto de evaluación, " if d.get("con_proyecto") else "")
                       + ("listas de cotejo o escalas, " if any(ev["criterios"] for u in d["unidades"]
                                                                for ev in u["evaluaciones"]) else "")
                       + "calificaciones, informe y valoración."
                       + ("" if generador.con_asistencia(d) else " La asistencia va aparte."))
        lbl.pack(side="left", fill="x", expand=True)
        ajustar(lbl)

    def _pendiente(self, parent, p, simbolo, color):
        f = tk.Frame(parent, bg="white", pady=5)
        f.pack(fill="x")
        tk.Frame(parent, bg="#e6ebef", height=1).pack(fill="x")
        tk.Label(f, text=simbolo, bg="white", fg=color, font=(tema.FUENTE, 11), width=2).pack(side="left", anchor="n")
        if self._destino(p["paso"]):
            ui.Boton(f, "Corregir  →", lambda: self.corregir(p["paso"]), padx=10, pady=4).pack(side="right", padx=(12, 0))
        textos = tk.Frame(f, bg="white")
        textos.pack(side="left", fill="x", expand=True, padx=(6, 0))
        for t, letra, tono in ((generador.LUGARES[p["paso"]], 9, tema.GRIS), (p["texto"], 10, tema.TINTA),
                               (", ".join(p["nombres"]), 9, tema.GRIS)):
            if t:
                lbl = tk.Label(textos, text=t, bg="white", fg=tono, font=(tema.FUENTE, letra), anchor="w", justify="left")
                lbl.pack(fill="x")
                ajustar(lbl)

    def _destino(self, paso):
        """Función que lleva a donde se corrige, o None si el rol no puede abrir esa pantalla."""
        if paso in self.paginas:
            return lambda: self.ir(paso)
        if paso in ("inscripciones", "calificaciones"):
            return lambda: self.master.select(1 if paso == "inscripciones" else 2)
        seccion, apartado, modulo = {"sexo": ("estudiantes", "registro", "estudiantes"),
                                     "carnet": ("estudiantes", "carnets", "estudiantes"),
                                     "asistencia": ("asistencia", None, "asistencia")}[paso]
        if self.ir_a and tiene_permiso(self.usuario_id, modulo, "ver"):
            return lambda: self.ir_a(seccion, apartado)
        return None

    def corregir(self, paso):
        ui.Sesion.grupo = self.id_grupo()
        self._destino(paso)()

    def _generar(self):
        if not self.puede_salir():  # El Excel se arma con lo guardado
            return
        self._actualizar_pasos()
        faltan = [p for p in self._pendientes if p["obligatorio"]]
        if faltan:
            self.ir("revisar")
            messagebox.showerror("Faltan datos", "Complete primero lo obligatorio:\n\n" +
                                 "\n".join("•  " + p["texto"] for p in faltan))
            return
        n = len(self._pendientes)
        if n and not messagebox.askyesno("Puntos recomendados", f"Queda{'n' if n > 1 else ''} "
                                         f"{_n(n, 'punto recomendado', 'puntos recomendados')} sin completar. No son "
                                         "obligatorios.\n\n¿Desea generar el cuaderno así?"):
            return
        datos = self._datos
        ui.guardar_excel("Cuaderno Docente", datos.get("temporada") or datos.get("codigo_grupo"),
                         lambda ruta: generador.generar(datos, ruta))

    # --- carga ---
    def cargar(self):
        otro = self._cargado != self.id_grupo()
        id_g = self._cargado = self.id_grupo()
        self._inicial = {}
        if not id_g:
            self.cuerpo.pack_forget()
            self.aviso_vacio.pack(expand=True)
            return
        self.aviso_vacio.pack_forget()
        self.cuerpo.pack(expand=True, fill="both")

        datos = database.obtener_cuaderno(id_g)
        self._nuevo = datos is None
        if self._nuevo:
            datos = database.datos_sugeridos_cuaderno(id_g, self.usuario_id)
        for clave, (var, tipo) in self._vars_datos.items():
            valor = datos.get(clave)
            var.set(f"{valor:g}" if tipo == "numero" and valor is not None else (valor or ""))
        dias = (datos.get("dias_clase") or "").split(",")
        for dia, v in self._vars_dias.items():
            v.set(dia in dias)
        for clave, v in self._vars_opciones.items():
            v.set(bool(datos.get(clave)))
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
        # Un cuaderno nuevo empieza por sus datos; uno empezado, por lo que le falta
        self.ir(self.paso if self.paso and not otro else "datos" if self._nuevo else "revisar")

    def _cargar_plan(self):
        id_g, hoy = self.id_grupo(), date.today().isoformat()
        elegido, arriba = self.tree_plan.selection(), self.tree_plan.yview()[0]
        self.tree_plan.delete(*self.tree_plan.get_children())
        plan = self._plan = database.obtener_plan(id_g)
        for id_u, num, nombre in database.obtener_unidades(id_g):
            acts = [p for p in plan if p[1] == id_u]
            horas = sum(p[4] or 0 for p in acts)
            nodo = self.tree_plan.insert("", "end", iid=f"u{id_u}", open=True, tags=("unidad",),
                                         text=f"Unidad {generador.romano(num)}: {nombre}", values=(f"{horas:g}",))
            for id_a, _, _, act, h, fecha, imp, inc, est in acts:
                vencida = imp is None and fecha and fecha <= hoy
                self.tree_plan.insert(nodo, "end", iid=f"a{id_a}", text=act, values=(
                    "" if h is None else f"{h:g}", ui.fecha_corta(fecha) if fecha else "",
                    {1: "✔ Sí", 0: "✖ No"}.get(imp, "Marcar ▾" if vencida else "—"), inc or "", est or ""),
                    tags=("vencida",) if vencida else ("no",) if imp == 0 else ())
        self.tree_plan.selection_set([i for i in elegido if self.tree_plan.exists(i)])
        self.tree_plan.yview_moveto(arriba)
        self._actualizar_pasos()
        total, carga = sum(p[4] or 0 for p in plan), self._datos.get("carga_horaria")
        ok = carga and abs(total - carga) < 0.01
        self.lbl_horas.config(text=f"{total:g}" + (f" de {carga:g}" if carga else "") + " horas planificadas",
                              fg=tema.EXITO if ok else tema.AVISO)
        self.lbl_impartidas.config(text=f"{sum(1 for p in plan if p[6] == 1)} de {_n(len(plan), 'actividad', 'actividades')} "
                                   "ya impartidas" if plan else "Empiece por crear una unidad.")
        n = len(self._con_asistencia())
        if n and self._edita:
            self.btn_marcar.config(text=f"Marcar {_n(n, 'clase dada', 'clases dadas')}")
            self.btn_marcar.pack(side="right")
        else:
            self.btn_marcar.pack_forget()
        self._sel_plan()
