"""Inicio: los grupos activos con acceso directo a su lista, o los primeros pasos si todavía no hay grupos."""
import tkinter as tk
from datetime import date

import database
from cuaderno import minimos
from views import tema, ui
from views.permisos import tiene_permiso

COLORES = {"ok": tema.EXITO, "riesgo": tema.AVISO, "bajo": tema.PELIGRO, "sin_datos": "#b2bec3"}
SIMBOLOS = {"ok": "✔", "riesgo": "⚠", "bajo": "✖", "sin_datos": "·"}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


class HomeView(tk.Frame):
    def __init__(self, parent, docente_nombre, usuario_id, abrir_cuaderno, pasar_lista, ir_a):
        super().__init__(parent, bg=tema.FONDO)
        self.abrir_cuaderno, self.pasar_lista, self.ir_a = abrir_cuaderno, pasar_lista, ir_a
        self.con_lista = tiene_permiso(usuario_id, "asistencia", "ver")
        self.tarjetas = {}  # id_grupo -> indicadores mostrados
        grupos = [r for r in database.obtener_todos_grupos() if r[9]] \
            if tiene_permiso(usuario_id, "grupos", "ver") or self.con_lista else []
        ui.cabecera(self, f"¡Bienvenido, Prof. {docente_nombre}!",
                    "Sus grupos activos" if grupos else "Sistema Profesional de Asistencia Estudiantil")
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
        orden = {"en_curso": 0, "sin_empezar": 1, "terminado": 3}
        filas = []
        for g in grupos:
            if con_cuaderno and database.grupo_genera_cuaderno(g[0]):
                datos = database.obtener_datos_cuaderno(g[0])
                etapa = minimos.etapa(datos)
                filas.append((orden[etapa["estado"]], g, datos, etapa))
            else:
                filas.append((2, g, None, None))
        for _, g, datos, etapa in sorted(filas, key=lambda f: f[0]):
            if datos:
                self._tarjeta(lista, g, datos, etapa)
            else:
                self._tarjeta_simple(lista, g)

    def _cabecera_grupo(self, c, g, detalle, terminado=False):
        cab = tk.Frame(c, bg="white")
        cab.pack(fill="x")
        if self.con_lista:
            ui.Boton(cab, "Pasar lista", lambda: self.pasar_lista(g[0]),
                     "secundario" if terminado else "primario").pack(side="right")
        tk.Label(cab, text=" · ".join(p for p in (database.nombre_temporada(g[19]), g[1]) if p), bg="white",
                 fg=tema.TINTA, font=(tema.FUENTE, 13, "bold")).pack(side="left")
        tk.Label(cab, text="   ".join(p for p in detalle if p), bg="white", fg=tema.GRIS,
                 font=(tema.FUENTE, 10)).pack(side="left", padx=12)
        return cab

    def _tarjeta_simple(self, lista, g):
        t = ui.tarjeta(lista, padx=20, pady=12)
        t.pack(fill="x", pady=(0, 12), padx=(0, 12))
        n = database.contar_estudiantes_grupo(g[0])
        self._cabecera_grupo(t, g, (g[18], g[3], g[6], f"{n} {'estudiante' if n == 1 else 'estudiantes'}"))

    def _tarjeta(self, lista, g, datos, etapa):
        indicadores = self.tarjetas[g[0]] = minimos.evaluar(datos)
        orden = ["sin_datos", "ok", "riesgo", "bajo"]
        peor = max((i["nivel"] for i in indicadores), key=orden.index)
        t = ui.tarjeta(lista)
        t.pack(fill="x", pady=(0, 12), padx=(0, 12))
        tk.Frame(t, bg=COLORES[peor], width=6).pack(side="left", fill="y")
        c = tk.Frame(t, bg="white", padx=20, pady=14)
        c.pack(side="left", expand=True, fill="both")
        cab = self._cabecera_grupo(c, g, (g[18], self._avance(datos, etapa)), etapa["estado"] == "terminado")
        ui.Boton(cab, "Cuaderno", lambda: self.abrir_cuaderno(g[0])).pack(side="right", padx=8)

        fila = tk.Frame(c, bg="white")
        fila.pack(fill="x", pady=(10, 2))
        for k, i in enumerate(indicadores):
            fila.columnconfigure(k, weight=1, uniform="i")
            self._indicador(fila, i).grid(row=0, column=k, sticky="ew", padx=(0, 24))
        for i in indicadores:
            if i["nivel"] in ("bajo", "riesgo"):
                self._aviso(c, f"{SIMBOLOS[i['nivel']]}  {i['nombre']}: {i['detalle']}", COLORES[i["nivel"]])
        faltas = minimos.faltas_seguidas(datos) if etapa["estado"] == "en_curso" else []
        if faltas:
            nombres = ", ".join(f"{n} ({k})" for n, k in faltas[:6])
            if len(faltas) > 6:
                nombres += f" y {len(faltas) - 6} más"
            self._aviso(c, f"☎  Contactar, con {minimos.FALTAS_SEGUIDAS} o más faltas seguidas: {nombres}", "#2d3436")

    @staticmethod
    def _avance(datos, etapa):
        if etapa["estado"] == "terminado":
            return "Terminado"
        if etapa["estado"] == "sin_empezar":
            ini = datos["fecha_inicio"]
            dias = (ini - date.today()).days
            return f"Empieza el {ini.day} de {MESES[ini.month - 1]}. (en {dias} {'día' if dias == 1 else 'días'})"
        return f"Clase {etapa['dadas']}" + (f" de {etapa['total']}" if etapa["total"] else "")

    @staticmethod
    def _aviso(parent, texto, color):
        lbl = tk.Label(parent, text=texto, bg="white", fg=color, font=(tema.FUENTE, 10), anchor="w", justify="left")
        lbl.pack(fill="x", pady=(5, 0))
        lbl.bind("<Configure>", lambda e: lbl.configure(wraplength=max(200, e.width - 4)))

    @staticmethod
    def _indicador(parent, i):
        """Nombre, valor y barra con una marca en el mínimo."""
        f = tk.Frame(parent, bg="white")
        color = COLORES[i["nivel"]]
        cab = tk.Frame(f, bg="white")
        cab.pack(fill="x")
        tk.Label(cab, text=i["nombre"], bg="white", fg="#57636c", font=(tema.FUENTE, 9)).pack(side="left")
        tk.Label(cab, text=f"mín. {minimos.pct(i['minimo'])}", bg="white", fg="#57636c",
                 font=(tema.FUENTE, 8)).pack(side="right")
        tk.Label(f, text=minimos.pct(i["valor"]), bg="white", fg="#57636c" if i["nivel"] == "sin_datos" else color,
                 font=(tema.FUENTE, 15, "bold"), anchor="w").pack(fill="x")
        barra = tk.Canvas(f, height=12, width=80, bg="white", highlightthickness=0)
        barra.pack(fill="x")

        def dibujar(e):
            barra.delete("all")
            barra.create_rectangle(0, 3, e.width, 9, fill="#ecf0f1", width=0)
            barra.create_rectangle(0, 3, e.width * min(i["valor"] or 0, 1), 9, fill=color, width=0)
            x = e.width * i["minimo"]
            barra.create_line(x, 0, x, 12, fill="#2d3436", width=2)
        barra.bind("<Configure>", dibujar)
        return f

    # --- sin grupos: qué falta para empezar ---
    def _primeros_pasos(self):
        t = ui.tarjeta(self, padx=26, pady=20)
        t.pack(fill="x", padx=20)
        tk.Label(t, text="Primeros pasos", bg="white", fg=tema.TINTA,
                 font=(tema.FUENTE, 14, "bold")).pack(anchor="w")
        ui.ayuda(t, "Complete estos datos una sola vez y podrá pasar lista.", font=(tema.FUENTE, 10)).pack(
            anchor="w", pady=(0, 12))
        pasos = [("Sede", "El lugar donde imparte clases", database.obtener_todos_centros, "config", "centros"),
                 ("Año lectivo", "El año en curso", database.obtener_todos_anios, "config", "anios"),
                 ("Asignatura", "El curso o módulo que imparte", database.obtener_todas_asignaturas, "config", "materias"),
                 ("Turno", "El horario de clases", database.obtener_todos_turnos, "config", "turnos"),
                 ("Grupo", "Une la asignatura, la sede, el año y el turno", database.obtener_todos_grupos, "groups", None),
                 ("Estudiantes", "Regístrelos o impórtelos de Excel al inscribirlos en el grupo",
                  database.obtener_todos_estudiantes, "estudiantes", None)]
        self.pendientes = [nombre for nombre, _, leer, _, _ in pasos if not leer()]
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
