"""Inicio: qué toca hoy y cómo va cada grupo, o los primeros pasos si todavía no hay grupos."""
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime

import database
from cuaderno import fechas, minimos
from cuaderno.generador import PRESENTE, resumen
from views import tema, ui
from views.permisos import tiene_permiso

COLORES = {"ok": tema.EXITO, "riesgo": tema.AVISO, "bajo": tema.PELIGRO, "sin_datos": "#b2bec3", "neutro": tema.PRIMARIO}
SIMBOLOS = {"ok": "✔", "riesgo": "⚠", "bajo": "✖", "sin_datos": "·"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre"]
CLASES_GRAFICO = 12


def _dia(f, hoy=None):
    """'jueves 31 de diciembre', o 'mañana' si lo es."""
    if hoy and (f - hoy).days == 1:
        return "mañana"
    return f"{fechas.DIAS[f.weekday()].lower()} {f.day} de {MESES[f.month - 1]}"


def _n(cantidad, singular):
    return f"{cantidad} {singular}{'' if cantidad == 1 else 's'}"


class HomeView(tk.Frame):
    def __init__(self, parent, docente_nombre, usuario_id, abrir_cuaderno, pasar_lista, ir_a):
        super().__init__(parent, bg=tema.FONDO)
        self.abrir_cuaderno, self.pasar_lista, self.ir_a = abrir_cuaderno, pasar_lista, ir_a
        self.con_lista = tiene_permiso(usuario_id, "asistencia", "ver")
        self.con_telefono = tiene_permiso(usuario_id, "estudiantes", "ver")
        self.hoy = date.today()
        self.tarjetas = {}  # id_grupo -> indicadores mostrados
        self.pendientes_hoy = []  # (id_grupo, fecha o None) de cada botón del panel de hoy
        grupos = [r for r in database.obtener_todos_grupos() if r[9]] \
            if tiene_permiso(usuario_id, "grupos", "ver") or self.con_lista else []
        hora = datetime.now().hour
        saludo = "Buenos días" if hora < 12 else "Buenas tardes" if hora < 18 else "Buenas noches"
        ui.cabecera(self, f"{saludo}, {docente_nombre}", f"Hoy es {_dia(self.hoy)} de {self.hoy.year}")
        if grupos:
            self._tablero(grupos, tiene_permiso(usuario_id, "grupos", "ver"))
        elif tiene_permiso(usuario_id, "configuracion", "editar"):
            self._primeros_pasos()
        else:
            ui.ayuda(self, "Todavía no hay grupos. Pida al administrador que los cree.",
                     font=(tema.FUENTE, 11)).pack(anchor="w", padx=20)

    # --- grupos activos ---
    def _tablero(self, grupos, con_cuaderno):
        marco = tk.Frame(self, bg=tema.FONDO)
        marco.pack(expand=True, fill="both", padx=20, pady=(0, 16))
        lista = ui.desplazable(marco, tema.FONDO)
        orden = {"en_curso": 0, "sin_empezar": 1, "terminado": 2}
        filas = []
        for g in grupos:
            datos = database.obtener_datos_cuaderno(g[0])
            filas.append((g, datos, minimos.etapa(datos, self.hoy),
                          con_cuaderno and database.grupo_genera_cuaderno(g[0])))
        filas.sort(key=lambda f: orden[f[2]["estado"]])
        if self.con_lista:
            self._panel_hoy(lista, [(g, d) for g, d, e, _ in filas if e["estado"] != "terminado"])
        vigentes = [f for f in filas if f[2]["estado"] != "terminado"]
        terminados = [f for f in filas if f[2]["estado"] == "terminado"]
        for titulo, parte, dibujar in (("Sus grupos", vigentes, self._tarjeta), ("Terminados", terminados, self._terminado)):
            if parte:
                ui.etiqueta(lista, titulo, font=(tema.FUENTE, 12, "bold")).pack(anchor="w", pady=(4, 8))
            for f in parte:
                dibujar(lista, *f)

    @staticmethod
    def _nombre(g):
        return " · ".join(p for p in (database.nombre_temporada(g[19]), g[1]) if p)

    def _marco_tarjeta(self, lista, color, pady=14):
        t = ui.tarjeta(lista)
        t.pack(fill="x", pady=(0, 12), padx=(0, 12))
        tk.Frame(t, bg=color, width=6).pack(side="left", fill="y")
        c = tk.Frame(t, bg="white", padx=20, pady=pady)
        c.pack(side="left", expand=True, fill="both")
        return c

    # --- qué toca hoy ---
    def _panel_hoy(self, lista, grupos):
        """Clases de hoy y listas olvidadas. Solo aparece si algún grupo tiene indicados sus días de clase."""
        agendas = [(g, d, a) for g, d in grupos if (a := fechas.agenda(d, self.hoy))]
        if not agendas:
            return
        filas = []
        for g, d, a in agendas:
            if a["hoy"] or a["tomada"]:
                filas.append((g, None, "Lista de hoy registrada" if a["tomada"] else "Hoy hay clase",
                              d.get("horario"), "ok" if a["tomada"] else "hoy"))
            filas += [(g, f, f"Falta la lista del {_dia(f)}", None, "riesgo") for f in a["sin_lista"]]
        filas.sort(key=lambda f: ("hoy", "riesgo", "ok").index(f[4]))
        c = self._marco_tarjeta(lista, tema.PRIMARIO)
        proximas = sorted(((a["proxima"], self._nombre(g)) for g, _, a in agendas if a["proxima"]), key=lambda p: p[0])
        if not any(f[4] in ("hoy", "ok") for f in filas):
            tk.Label(c, text="Hoy no tiene clases", bg="white", fg=tema.TINTA,
                     font=(tema.FUENTE, 13, "bold")).pack(anchor="w")
        for g, f, texto, detalle, tipo in filas:
            fila = tk.Frame(c, bg="white")
            fila.pack(fill="x", pady=3)
            boton = {"hoy": "Pasar lista", "riesgo": "Registrar", "ok": "Ver lista"}[tipo]
            self.pendientes_hoy.append((g[0], f))
            ui.Boton(fila, boton, lambda i=g[0], cuando=f: self.pasar_lista(i, cuando),
                     "primario" if tipo == "hoy" else "secundario", width=11).pack(side="right")
            color = {"hoy": tema.PRIMARIO, "riesgo": tema.AVISO, "ok": tema.EXITO}[tipo]
            tk.Label(fila, text={"hoy": "●", "riesgo": "⚠", "ok": "✔"}[tipo], bg="white", fg=color, width=2,
                     font=(tema.FUENTE, 12)).pack(side="left")
            tk.Label(fila, text=texto, bg="white", fg=color, font=(tema.FUENTE, 11, "bold")).pack(side="left", padx=(4, 12))
            ui.ayuda(fila, "   ".join(p for p in (self._nombre(g), detalle) if p),
                     font=(tema.FUENTE, 10)).pack(side="left")
        if proximas:
            ui.ayuda(c, f"Próxima clase: {_dia(proximas[0][0], self.hoy)} · {proximas[0][1]}",
                     font=(tema.FUENTE, 10)).pack(anchor="w", pady=(4, 0))

    # --- tarjetas ---
    def _tarjeta(self, lista, g, datos, etapa, con_minimos):
        indicadores = minimos.evaluar(datos, self.hoy) if con_minimos else []
        if con_minimos:
            self.tarjetas[g[0]] = indicadores
        orden = ["sin_datos", "ok", "riesgo", "bajo"]
        peor = max((i["nivel"] for i in indicadores), key=orden.index, default="sin_datos")
        c = self._marco_tarjeta(lista, COLORES[peor])
        cab = tk.Frame(c, bg="white")
        cab.pack(fill="x")
        if self.con_lista:
            ui.Boton(cab, "Pasar lista", lambda: self.pasar_lista(g[0]),
                     "secundario" if fechas.agenda(datos, self.hoy) else "primario").pack(side="right")  # Ya está en el panel de hoy
        if con_minimos:
            ui.Boton(cab, "Cuaderno", lambda: self.abrir_cuaderno(g[0])).pack(side="right", padx=8)
        tk.Label(cab, text=self._nombre(g), bg="white", fg=tema.TINTA, font=(tema.FUENTE, 13, "bold")).pack(anchor="w")
        activos = sum(e["activo"] for e in datos["estudiantes"])
        ui.ayuda(cab, "  ·  ".join(p for p in (g[18], g[3], g[6], _n(activos, "estudiante"), self._avance(datos, etapa))
                                   if p), font=(tema.FUENTE, 10)).pack(anchor="w")
        if etapa["total"] and etapa["dadas"]:
            self._barra(c, etapa["dadas"] / etapa["total"], tema.PRIMARIO, alto=4).pack(fill="x", pady=(8, 0))

        if con_minimos or datos["sesiones"]:
            fila = tk.Frame(c, bg="white")
            fila.pack(fill="x", pady=(12, 2))
            fila.columnconfigure(tuple(range(5)), weight=1, uniform="i")
            # Los mínimos son de INATEC: en las demás sedes solo se muestra la asistencia, sin calificarla
            visibles = indicadores or [{"nombre": "Asistencia", "valor": resumen(datos)["asistencia"], "minimo": None,
                                        "nivel": "neutro"}]
            for k, i in enumerate(visibles):
                self._indicador(fila, i).grid(row=0, column=k, sticky="new", padx=(0, 24))
            if datos["sesiones"]:
                k = len(visibles)
                self._grafico(fila, datos, con_minimos).grid(row=0, column=k, sticky="new")
        for i in indicadores:
            if i["nivel"] in ("bajo", "riesgo"):
                self._aviso(c, f"{SIMBOLOS[i['nivel']]}  {i['nombre']}: {i['detalle']}", COLORES[i["nivel"]])
        faltas = minimos.por_contactar(datos) if etapa["estado"] == "en_curso" else []
        if faltas:
            self._contactos(c, faltas)

    def _terminado(self, lista, g, datos, etapa, con_minimos):
        """Una línea por grupo: lo que ya cerró no necesita más espacio."""
        indicadores = minimos.evaluar(datos, self.hoy) if con_minimos else []
        if con_minimos:
            self.tarjetas[g[0]] = indicadores
        bajo = any(i["nivel"] == "bajo" for i in indicadores)
        c = self._marco_tarjeta(lista, tema.PELIGRO if bajo else tema.EXITO if con_minimos else COLORES["sin_datos"], 10)
        if con_minimos:
            ui.Boton(c, "Cuaderno", lambda: self.abrir_cuaderno(g[0])).pack(side="right")
        elif self.con_lista:
            ui.Boton(c, "Ver lista", lambda: self.pasar_lista(g[0])).pack(side="right")
        tk.Label(c, text=self._nombre(g), bg="white", fg=tema.TINTA, font=(tema.FUENTE, 11, "bold")).pack(anchor="w")
        fila = tk.Frame(c, bg="white")
        fila.pack(anchor="w")
        fin = datos.get("fecha_fin")
        ui.ayuda(fila, "  ·  ".join(p for p in (g[18], f"Terminó el {ui.fecha_corta(fin.isoformat())}" if fin else "")
                                    if p), font=(tema.FUENTE, 10)).pack(side="left", padx=(0, 18))
        for i in indicadores:
            tk.Label(fila, text=f"{i['nombre']} {minimos.pct(i['valor'])}", bg="white", font=(tema.FUENTE, 10),
                     fg=tema.GRIS if i["nivel"] == "sin_datos" else COLORES[i["nivel"]]).pack(side="left", padx=(0, 18))

    def _avance(self, datos, etapa):
        if etapa["estado"] == "sin_empezar":
            return f"Empieza el {_dia(datos['fecha_inicio'])} (en {_n((datos['fecha_inicio'] - self.hoy).days, 'día')})"
        if not etapa["dadas"]:
            return "Sin clases registradas"
        return f"Clase {etapa['dadas']} de {etapa['total']}" if etapa["total"] else f"{_n(etapa['dadas'], 'clase')}"

    @staticmethod
    def _aviso(parent, texto, color):
        lbl = tk.Label(parent, text=texto, bg="white", fg=color, font=(tema.FUENTE, 10), anchor="w", justify="left")
        lbl.pack(fill="x", pady=(5, 0))
        lbl.bind("<Configure>", lambda e: lbl.configure(wraplength=max(200, e.width - 4)))

    # --- estudiantes que faltan ---
    def _contactos(self, parent, faltas):
        """Un botón por estudiante, que muestra su teléfono. Pasan a otra línea si no caben."""
        ui.etiqueta(parent, f"Por contactar: {minimos.FALTAS_SEGUIDAS} o más faltas seguidas", fg=tema.GRIS).pack(
            anchor="w", pady=(10, 4))
        texto = tk.Text(parent, bg="white", bd=0, highlightthickness=0, height=1, wrap="char", cursor="arrow",
                        takefocus=False)
        texto.pack(fill="x")
        for e, n in faltas:
            texto.window_create("end", window=ui.Boton(
                texto, f"{e['nombre']}  ·  {n} faltas", lambda e=e, n=n: self.contacto(e, n), "peligro",
                font=(tema.FUENTE, 10), padx=10, pady=3), padx=0, pady=2)
            texto.insert("end", "  ")
        texto.config(state="disabled")

        def ajustar(_):
            alto = texto.count("1.0", "end", "ypixels")
            alto = alto[0] if isinstance(alto, tuple) else alto
            linea = tkfont.Font(font=texto["font"]).metrics("linespace")
            lineas = max(1, -(-(alto or linea) // linea))
            if int(texto["height"]) != lineas:
                texto.config(height=lineas)
        texto.bind("<Configure>", lambda e: texto.after_idle(lambda: texto.winfo_exists() and ajustar(e)))

    def contacto(self, estudiante, faltas):
        telefono = next((r[4] for r in database.obtener_todos_estudiantes() if r[0] == estudiante["id"]), None) \
            if self.con_telefono else None
        d = ui.Dialogo(self, estudiante["nombre"], f"Faltó a las últimas {faltas} clases")
        ui.etiqueta(d.cuerpo, "Teléfono").pack(anchor="w")
        tk.Label(d.cuerpo, bg="white", fg=tema.TINTA if telefono else tema.GRIS,
                 text=telefono or ("Sin teléfono registrado. Agréguelo en Estudiantes." if self.con_telefono else
                                   "Su usuario no tiene permiso para ver los datos de estudiantes."),
                 font=(tema.FUENTE, 18 if telefono else 10, "bold" if telefono else "normal")).pack(anchor="w")

        def copiar():
            self.clipboard_clear()
            self.clipboard_append(telefono)
            d.destroy()
            ui.avisar(self, "Teléfono copiado")
        if telefono:
            d.botones("Copiar teléfono", copiar, "Cerrar")
        else:
            d.botones("Cerrar", d.destroy, None)
        d.mostrar(ancho=tema.px(380))

    # --- gráficos ---
    @staticmethod
    def _barra(parent, valor, color, minimo=None, alto=6):
        barra = tk.Canvas(parent, height=alto + (6 if minimo else 0), width=80, bg="white", highlightthickness=0)

        def dibujar(e):
            y = 3 if minimo else 0
            barra.delete("all")
            barra.create_rectangle(0, y, e.width, y + alto, fill="#ecf0f1", width=0)
            barra.create_rectangle(0, y, e.width * min(valor or 0, 1), y + alto, fill=color, width=0)
            if minimo:
                barra.create_line(e.width * minimo, 0, e.width * minimo, alto + 6, fill="#2d3436", width=2)
        barra.bind("<Configure>", dibujar)
        return barra

    def _indicador(self, parent, i):
        """Nombre, valor y barra con una marca en el mínimo."""
        f = tk.Frame(parent, bg="white")
        color = COLORES[i["nivel"]]
        cab = tk.Frame(f, bg="white")
        cab.pack(fill="x")
        ui.ayuda(cab, i["nombre"]).pack(side="left")
        if i["minimo"]:
            ui.ayuda(cab, f"mín. {minimos.pct(i['minimo'])}", font=(tema.FUENTE, 8)).pack(side="right")
        tk.Label(f, text=minimos.pct(i["valor"]), bg="white", fg=tema.GRIS if i["nivel"] == "sin_datos" else color,
                 font=(tema.FUENTE, 15, "bold"), anchor="w").pack(fill="x")
        self._barra(f, i["valor"], color, i["minimo"]).pack(fill="x")
        return f

    @staticmethod
    def _grafico(parent, datos, con_minimos):
        """Asistencia de las últimas clases, una barra por clase."""
        f = tk.Frame(parent, bg="white")
        total = len(datos["estudiantes"])
        valores = [sum(v in PRESENTE for v in s["estados"].values()) / (total or 1)
                   for s in datos["sesiones"][-CLASES_GRAFICO:]]
        cab = tk.Frame(f, bg="white")
        cab.pack(fill="x")
        ui.ayuda(cab, "Últimas clases").pack(side="left")
        ui.ayuda(cab, f"última {valores[-1] * 100:.0f} %", font=(tema.FUENTE, 8)).pack(side="right")
        alto = tema.px(40)
        lienzo = tk.Canvas(f, height=alto, width=80, bg="white", highlightthickness=0)
        lienzo.pack(fill="x", pady=(4, 0))

        def dibujar(e):
            lienzo.delete("all")
            paso = e.width / CLASES_GRAFICO
            for k, v in enumerate(valores):
                x = k * paso
                lienzo.create_rectangle(x, 0, x + paso - 3, alto, fill="#f1f3f5", width=0)
                bajo = con_minimos and v < minimos.MINIMOS["asistencia"]
                lienzo.create_rectangle(x, alto * (1 - v), x + paso - 3, alto, width=0,
                                        fill=tema.PELIGRO if bajo else "#7fb3d5")
        lienzo.bind("<Configure>", dibujar)
        return f

    # --- sin grupos: qué falta para empezar ---
    def _primeros_pasos(self):
        t = ui.tarjeta(self, padx=26, pady=20)
        t.pack(fill="x", padx=20)
        pasos = [("Sede", "El lugar donde imparte clases", database.obtener_todos_centros, "config", "centros"),
                 ("Año lectivo", "El año en curso", database.obtener_todos_anios, "config", "anios"),
                 ("Asignatura", "El curso o módulo que imparte", database.obtener_todas_asignaturas, "config", "materias"),
                 ("Turno", "El horario de clases", database.obtener_todos_turnos, "config", "turnos"),
                 ("Grupo", "Une la asignatura, la sede, el año y el turno", database.obtener_todos_grupos, "groups", None),
                 ("Estudiantes", "Regístrelos o impórtelos de Excel al inscribirlos en el grupo",
                  database.obtener_todos_estudiantes, "estudiantes", None)]
        self.pendientes = [nombre for nombre, _, leer, _, _ in pasos if not leer()]
        tk.Label(t, text="Primeros pasos" if self.pendientes else "No tiene grupos activos", bg="white", fg=tema.TINTA,
                 font=(tema.FUENTE, 14, "bold")).pack(anchor="w")
        ui.ayuda(t, "Complete estos datos una sola vez y podrá pasar lista." if self.pendientes else
                 "Active un grupo o cree uno nuevo en Grupos para pasar lista.", font=(tema.FUENTE, 10)).pack(
            anchor="w", pady=(0, 12))
        for i, (nombre, texto, _, seccion, apartado) in enumerate(pasos, 1):
            listo = nombre not in self.pendientes
            f = tk.Frame(t, bg="white")
            f.pack(fill="x", pady=4)
            tk.Label(f, text="✔" if listo else str(i), width=3, pady=4, fg="white" if listo else tema.PRIMARIO,
                     bg=tema.EXITO if listo else tema.ELEGIDO, font=(tema.FUENTE, 11, "bold")).pack(side="left")
            tk.Label(f, text=nombre, bg="white", fg=tema.TINTA, width=12, anchor="w",
                     font=(tema.FUENTE, 11, "bold")).pack(side="left", padx=(12, 0))
            ui.ayuda(f, texto, font=(tema.FUENTE, 10)).pack(side="left")
            siguiente = self.pendientes and nombre == self.pendientes[0]
            ui.Boton(f, "Ver" if listo else "Agregar", lambda s=seccion, a=apartado: self.ir_a(s, a),
                     "primario" if siguiente else "secundario", width=8).pack(side="right")
