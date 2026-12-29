"""Inicio: grupos en curso con sus mínimos de INATEC, o la presentación del sistema si no hay grupos."""
import tkinter as tk
from datetime import date
from tkinter import ttk

import database
from cuaderno import minimos
from views import tema
from views.permisos import tiene_permiso

COLORES = {"ok": "#27ae60", "riesgo": "#e67e22", "bajo": "#c0392b", "sin_datos": "#b2bec3"}
SIMBOLOS = {"ok": "✔", "riesgo": "⚠", "bajo": "✖", "sin_datos": "·"}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


class HomeView(tk.Frame):
    def __init__(self, parent, docente_nombre, usuario_id=None, abrir_cuaderno=None):
        super().__init__(parent, bg="#f1f2f6")
        self.docente = docente_nombre
        self.abrir_cuaderno = abrir_cuaderno
        self.tarjetas = {}  # id_grupo -> indicadores mostrados
        grupos = [r for r in database.obtener_todos_grupos() if r[9] and database.grupo_genera_cuaderno(r[0])] \
            if usuario_id and tiene_permiso(usuario_id, "grupos", "ver") else []
        if grupos:
            self._tablero(grupos)
        else:
            self._presentacion()

    # --- grupos en curso ---
    def _tablero(self, grupos):
        cab = tk.Frame(self, bg="#f1f2f6")
        cab.pack(fill="x", padx=40, pady=(24, 8))
        tk.Label(cab, text=f"¡Bienvenido, Prof. {self.docente}!", font=(tema.FUENTE, 18, "bold"), bg="#f1f2f6",
                 fg="#1e272e").pack(anchor="w")
        tk.Label(cab, text="Cómo van sus grupos frente a los mínimos de INATEC", font=(tema.FUENTE, 11),
                 bg="#f1f2f6", fg="#636e72").pack(anchor="w")

        marco = tk.Frame(self, bg="#f1f2f6")
        marco.pack(expand=True, fill="both", padx=(40, 20), pady=(0, 16))
        canvas = tk.Canvas(marco, bg="#f1f2f6", highlightthickness=0)
        sb = ttk.Scrollbar(marco, orient="vertical", command=canvas.yview)
        lista = tk.Frame(canvas, bg="#f1f2f6")
        ventana = canvas.create_window((0, 0), window=lista, anchor="nw")
        lista.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(ventana, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", expand=True, fill="both")

        orden = {"en_curso": 0, "sin_empezar": 1, "terminado": 2}
        filas = []
        for g in grupos:
            datos = database.obtener_datos_cuaderno(g[0])
            filas.append((g, datos, minimos.etapa(datos)))
        for g, datos, etapa in sorted(filas, key=lambda f: orden[f[2]["estado"]]):
            self._tarjeta(lista, g, datos, etapa)
        self._rueda(self, canvas)

    def _rueda(self, w, canvas):
        """La rueda del ratón desplaza la lista (Windows: MouseWheel; Linux: botones 4 y 5)."""
        def mover(paso):
            if canvas.yview() != (0.0, 1.0):
                canvas.yview_scroll(paso, "units")
        w.bind("<MouseWheel>", lambda e: mover(-1 if e.delta > 0 else 1))
        w.bind("<Button-4>", lambda e: mover(-1))
        w.bind("<Button-5>", lambda e: mover(1))
        for hijo in w.winfo_children():
            self._rueda(hijo, canvas)

    def _tarjeta(self, lista, g, datos, etapa):
        indicadores = self.tarjetas[g[0]] = minimos.evaluar(datos)
        orden = ["sin_datos", "ok", "riesgo", "bajo"]
        peor = max((i["nivel"] for i in indicadores), key=orden.index)
        t = tk.Frame(lista, bg="white", highlightbackground="#dcdde1", highlightthickness=1)
        t.pack(fill="x", pady=(0, 14), padx=(0, 12))
        tk.Frame(t, bg=COLORES[peor], width=6).pack(side="left", fill="y")
        c = tk.Frame(t, bg="white", padx=20, pady=14)
        c.pack(side="left", expand=True, fill="both")

        cab = tk.Frame(c, bg="white")
        cab.pack(fill="x")
        tk.Button(cab, text="Abrir cuaderno", bg="#2980b9", fg="white", font=(tema.FUENTE, 9, "bold"), relief="flat",
                  cursor="hand2", padx=12, pady=4, command=lambda: self.abrir_cuaderno(g[0])).pack(side="right")
        tk.Label(cab, text=" · ".join(p for p in (database.nombre_temporada(g[19]), g[1]) if p), bg="white",
                 fg="#1e272e", font=(tema.FUENTE, 13, "bold")).pack(side="left")
        tk.Label(cab, text="   ".join(p for p in (g[18], self._avance(datos, etapa)) if p), bg="white", fg="#636e72",
                 font=(tema.FUENTE, 10)).pack(side="left", padx=12)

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
        tk.Label(cab, text=i["nombre"], bg="white", fg="#636e72", font=(tema.FUENTE, 9)).pack(side="left")
        tk.Label(cab, text=f"mín. {minimos.pct(i['minimo'])}", bg="white", fg="#7f8c8d",
                 font=(tema.FUENTE, 8)).pack(side="right")
        tk.Label(f, text=minimos.pct(i["valor"]), bg="white", fg="#7f8c8d" if i["nivel"] == "sin_datos" else color,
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

    # --- sin grupos: presentación del sistema ---
    def _presentacion(self):
        # --- CARD DE BIENVENIDA ---
        card_welcome = tk.Frame(self, bg="white", highlightbackground="#dcdde1", highlightthickness=1)
        card_welcome.pack(padx=50, pady=(50, 20), fill="x")

        # Texto de Bienvenida
        tk.Label(card_welcome, text=f"¡Bienvenido, Prof. {self.docente}!", 
                 font=(tema.FUENTE, 20, "bold"), bg="white", fg="#1e272e").pack(pady=(30, 10), padx=40, anchor="w")
        
        tk.Label(card_welcome, text="Sistema Profesional de Asistencia Estudiantil (SPAE)", 
                 font=(tema.FUENTE, 12), bg="white", fg="#3498db").pack(padx=40, anchor="w")
        
        line = tk.Frame(card_welcome, bg="#f1f2f6", height=2)
        line.pack(fill="x", padx=40, pady=20)

        # --- DESCRIPCIÓN Y FUNCIONALIDAD ---
        info_frame = tk.Frame(card_welcome, bg="white")
        info_frame.pack(fill="x", padx=40, pady=(0, 30))

        desc_text = (
            "SPAE es una herramienta integral diseñada para optimizar el control de asistencia "
            "en entornos académicos diversos. Permite gestionar múltiples centros educativos, "
            "asignaturas y grupos con una estructura organizada y profesional."
        )
        
        tk.Label(info_frame, text="Descripción del Sistema:", font=(tema.FUENTE, 11, "bold"), 
                 bg="white", fg="#2f3640").pack(anchor="w", pady=(10, 5))
        
        lbl_desc = tk.Label(info_frame, text=desc_text, font=(tema.FUENTE, 10), 
                            bg="white", fg="#7f8c8d", wraplength=800, justify="left")
        lbl_desc.pack(anchor="w")

        # --- GRID DE FUNCIONALIDADES (Iconos simulados) ---
        func_container = tk.Frame(self, bg="#f1f2f6")
        func_container.pack(fill="x", padx=50, pady=20)

        # Definimos las funcionalidades clave
        features = [
            ("🏛️ Multicentro", "Gestión de carnés únicos por institución."),
            ("📊 Historial", "Resumen de asistencia por sesión y por estado."),
            ("🏫 Control Total", "Manejo de turnos, asignaturas y grupos."),
            ("👥 Estudiantes", "Ficha técnica completa y seguimiento.")
        ]

        for i, (titulo, desc) in enumerate(features):
            f_card = tk.Frame(func_container, bg="white", highlightbackground="#dcdde1", highlightthickness=1)
            f_card.grid(row=0, column=i, padx=10, sticky="nsew")
            func_container.grid_columnconfigure(i, weight=1)

            tk.Label(f_card, text=titulo, font=(tema.FUENTE, 11, "bold"), bg="white", fg="#1e272e").pack(pady=(15, 5))
            tk.Label(f_card, text=desc, font=(tema.FUENTE, 9), bg="white", fg="#7f8c8d", wraplength=150).pack(pady=(0, 15))
