"""Gráficos pequeños que comparten Inicio y el Cuaderno Docente."""
import tkinter as tk

from cuaderno import minimos
from views import tema, ui

COLORES = {"ok": tema.EXITO, "riesgo": tema.AVISO, "bajo": tema.PELIGRO, "sin_datos": "#b2bec3", "neutro": tema.PRIMARIO}


def barra(parent, valor, color, minimo=None, alto=6):
    """Barra de avance, con una marca en el mínimo si lo hay."""
    b = tk.Canvas(parent, height=alto + (6 if minimo else 0), width=80, bg="white", highlightthickness=0)

    def dibujar(e):
        y = 3 if minimo else 0
        b.delete("all")
        b.create_rectangle(0, y, e.width, y + alto, fill="#ecf0f1", width=0)
        b.create_rectangle(0, y, e.width * min(valor or 0, 1), y + alto, fill=color, width=0)
        if minimo:
            b.create_line(e.width * minimo, 0, e.width * minimo, alto + 6, fill="#2d3436", width=2)
    b.bind("<Configure>", dibujar)
    return b


def indicador(parent, i):
    """Nombre, valor y barra de un mínimo de minimos.evaluar()."""
    f = tk.Frame(parent, bg="white")
    color = COLORES[i["nivel"]]
    cab = tk.Frame(f, bg="white")
    cab.pack(fill="x")
    ui.ayuda(cab, i["nombre"]).pack(side="left")
    if i["minimo"]:
        ui.ayuda(cab, f"mín. {minimos.pct(i['minimo'])}", font=(tema.FUENTE, 8)).pack(side="right")
    tk.Label(f, text=minimos.pct(i["valor"]), bg="white", fg=tema.GRIS if i["nivel"] == "sin_datos" else color,
             font=(tema.FUENTE, 15, "bold"), anchor="w").pack(fill="x")
    barra(f, i["valor"], color, i["minimo"]).pack(fill="x")
    return f
