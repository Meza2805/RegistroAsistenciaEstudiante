"""
Calificar con lista de cotejo o escala estimativa (opcional en cada evaluación).

- pedir_criterios: elige el instrumento y escribe sus criterios.
- Calificar: una fila por estudiante y una columna por criterio; la nota se calcula mientras se marca.
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

import database
from cuaderno import instrumentos
from cuaderno.instrumentos import COTEJO, MAX_CRITERIOS, NIVELES
from views import tema, ui

LINEA, CABECERA = "#e6ebef", "#eef1f4"
SI, NO = ("#e8f5ec", tema.EXITO), ("#fdecea", tema.PELIGRO)
COLOR_NIVEL = [SI, ("#e6f1f8", tema.PRIMARIO), ("#fdf3e1", tema.AVISO), NO]


def emparejar(anteriores, textos):
    """
    [(id_criterio o None, texto)]: conserva el id, y con él lo ya marcado, de los criterios que siguen o que solo se
    corrigieron. Si cambió la cantidad, uno corregido no se distingue de uno nuevo y se toma como nuevo.
    """
    libres = list(anteriores)
    pares = []
    for t in textos:
        igual = next((a for a in libres if a[1] == t), None)
        if igual:
            libres.remove(igual)
        pares.append([igual[0] if igual else None, t])
    if len(anteriores) == len(textos):
        for par, (_, viejo) in zip(pares, anteriores):
            misma = next((a for a in libres if a[1] == viejo), None)
            if par[0] is None and misma:
                libres.remove(misma)
                par[0] = misma[0]
    return [tuple(p) for p in pares]


def pedir_criterios(parent, evaluacion, actual=None):
    """Pide el instrumento y sus criterios y los guarda. True si se guardó. evaluacion: (id, …, nombre, puntos)."""
    actual = actual or {}
    anteriores = actual.get("criterios", [])
    _, otros = database.obtener_proyecto(parent.id_grupo())
    tipo, fecha = otros.get(evaluacion[0], (None, None))

    def lineas(texto):
        return [" ".join(t.split()) for t in texto.split("\n") if t.strip()]

    def validar(d):
        textos = lineas(d["criterios"])
        if not textos:
            return "Escriba al menos un criterio."
        if len(textos) > MAX_CRITERIOS:
            return f"Son {len(textos)} criterios y caben {MAX_CRITERIOS}."
        if len(set(textos)) < len(textos):
            return "Hay dos criterios iguales."
        return None
    d = ui.pedir(parent, "Calificar por criterios", [
        [("tipo", "Instrumento", "combo", tipo if tipo in instrumentos.TIPOS else COTEJO, instrumentos.TIPOS),
         ("fecha", "Fecha de evaluación", "fecha", fecha or "", "AAAA-MM-DD, opcional")],
        ("saberes", "Saber/es que evalúa (opcional)", "texto", actual.get("saberes") or "", None),
        ("criterios", f"Criterios, uno por línea (hasta {MAX_CRITERIOS})", "area", "\n".join(t for _, t in anteriores), 9)],
        validar, f"{evaluacion[3]}, {evaluacion[4]:g} puntos.\nLista de cotejo: cada criterio se marca Sí o No. "
                 "Escala estimativa: cada criterio va de 1 a 10.")
    if not d:
        return False
    criterios = emparejar(anteriores, lineas(d["criterios"]))
    marcados = len({e for _, e in actual.get("marcas", {})})
    if marcados:
        quienes = "1 estudiante" if marcados == 1 else f"{marcados} estudiantes"
        if d["tipo"] != actual["tipo"]:
            aviso = f"Al cambiar de instrumento se borra lo marcado a {quienes}, y su nota queda pendiente."
        elif any(i is None for i, _ in criterios):
            aviso = f"Hay criterios nuevos: la nota de {quienes} queda pendiente hasta que los marque."
        elif len(criterios) < len(anteriores):
            aviso = f"Se quitan criterios con lo marcado en ellos, y la nota de {quienes} cambia."
        else:
            aviso = None
        if aviso and not messagebox.askyesno("Cambiar los criterios", aviso + "\n\n¿Desea continuar?", icon="warning"):
            return False
    database.guardar_criterios(evaluacion[0], d["tipo"], d["fecha"], d["saberes"], criterios)
    return True


class Calificar(ui.Dialogo):
    """estudiantes: [(id, nombre, activo)]; notas: {(id_evaluacion, id_estudiante): nota}. .guardado: si hubo cambios."""

    def __init__(self, parent, evaluacion, datos, estudiantes, notas, edita=True, id_estudiante=None):
        self.ev, self.datos, self.estudiantes, self.notas = evaluacion, datos, estudiantes, notas
        self.cotejo, self.criterios, self.edita = datos["tipo"] == COTEJO, datos["criterios"], edita
        self.marcas, self.guardado = dict(datos["marcas"]), False
        super().__init__(parent, f"{datos['tipo']}: {evaluacion[3]}",
                         "Clic para cambiar entre Sí, No y vacío. Con el teclado: S, N y flechas." if self.cotejo else
                         "Clic para elegir el valor. Con el teclado: 1 a 9, 0 para el 10, y flechas.")
        self._f, self._fb = (tkfont.Font(root=self, font=(tema.FUENTE, 10, p)) for p in ("normal", "bold"))
        self._fp = tkfont.Font(root=self, font=(tema.FUENTE, 9))
        self.alto = self._f.metrics("linespace") + 14
        n = len(self.criterios)
        total = min(self.winfo_screenwidth() - 110, max(tema.px(760), tema.px(330) + n * tema.px(136)))
        self.x0, nota = min(tema.px(250), total // 3), tema.px(84)
        self.w = (total - self.x0 - nota) / n
        self.total = total
        self.celda = 0, 0
        if id_estudiante is not None:
            self.celda = next(i for i, e in enumerate(estudiantes) if e[0] == id_estudiante), 0

        self.lbl_criterio = tk.Label(self.cuerpo, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 10), anchor="nw",
                                     justify="left", height=2, wraplength=total)
        self.lbl_criterio.pack(fill="x", pady=(0, 6))
        self.cab = tk.Canvas(self.cuerpo, bg=CABECERA, highlightthickness=0, width=total,
                             height=self._fp.metrics("linespace") * 4 + 16)
        self.cab.pack(anchor="w")
        marco = tk.Frame(self.cuerpo, bg="white")
        marco.pack(fill="both", expand=True)
        filas = len(estudiantes) * self.alto
        visible = min(filas, max(self.alto * 4, self.winfo_screenheight() - tema.px(430)))
        self.c = tk.Canvas(marco, bg="white", highlightthickness=0, width=total, height=visible, takefocus=1,
                           scrollregion=(0, 0, total, filas))
        self.c.pack(side="left")
        if filas > visible:
            sb = ttk.Scrollbar(marco, orient="vertical", command=self.c.yview)
            self.c.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            for ev, paso in (("<MouseWheel>", None), ("<Button-4>", -1), ("<Button-5>", 1)):
                self.c.bind(ev, lambda e, p=paso: self.c.yview_scroll(p or (-1 if e.delta > 0 else 1), "units"))
        self._pie()
        self.c.bind("<Button-1>", self._clic)
        self.c.bind("<Key>", self._tecla)
        self.bind("<Escape>", lambda e: self.cerrar())
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self._pintar_cabecera()
        for i in range(len(estudiantes)):
            self._pintar_fila(i)
        self._al_mover()
        self.mostrar(self.c, 760)

    def _pie(self):
        fila = tk.Frame(self.pie, bg="white")
        fila.pack(fill="x")
        if self.edita:
            ui.Boton(fila, "Guardar notas", self.guardar, "exito").pack(side="right")
            ui.Boton(fila, "Cancelar", self.cerrar).pack(side="right", padx=10)
            if self.cotejo:
                ui.Boton(fila, "Marcar Sí en lo vacío", self.llenar_si).pack(side="left")
        else:
            ui.Boton(fila, "Cerrar", self.cerrar).pack(side="right")
        self.lbl_estado = tk.Label(fila, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 10))
        self.lbl_estado.pack(side="left", padx=12)

    # --- cálculo ---
    def valores(self, id_est):
        return [self.marcas.get((c, id_est)) for c, _ in self.criterios]

    def nota(self, id_est):
        """(texto, color) de la nota: la calculada, la que ya tenía sin instrumento o lo que falta por marcar."""
        v = self.valores(id_est)
        faltan = v.count(None)
        if not faltan:
            return f"{instrumentos.nota(self.datos['tipo'], v, self.ev[4]):g}", tema.TINTA
        if faltan < len(v):
            return "Falta 1" if faltan == 1 else f"Faltan {faltan}", tema.AVISO
        if any((c, id_est) in self.datos["marcas"] for c, _ in self.criterios):
            return "", tema.GRIS  # Se quitaron todas sus marcas
        previa = self.notas.get((self.ev[0], id_est))
        return ("" if previa is None else f"{previa:g} a mano"), tema.GRIS

    def cambios(self):
        antes = self.datos["marcas"]
        return {k: self.marcas.get(k) for k in set(antes) | set(self.marcas) if antes.get(k) != self.marcas.get(k)}

    # --- dibujo ---
    def _recortar(self, texto, ancho, fuente, lineas=1):
        """El texto en las líneas que haya; lo que no quepa termina en «…»."""
        salida, palabras = [], texto.split()
        while palabras and len(salida) < lineas:
            linea = palabras.pop(0)
            while palabras and fuente.measure(f"{linea} {palabras[0]}") <= ancho:
                linea += " " + palabras.pop(0)
            salida.append(linea)
        if palabras:
            salida[-1] += "…"
        for i, linea in enumerate(salida):
            while len(linea) > 1 and fuente.measure(linea) > ancho:
                linea = linea.rstrip("…")[:-1] + "…"
            salida[i] = linea
        return "\n".join(salida)

    def _pintar_cabecera(self):
        h = int(self.cab["height"])
        self.cab.create_text(12, h - 10, text="Estudiante", anchor="sw", font=self._fb, fill=tema.GRIS)
        self.cab.create_text(self.total - 10, h - 10, text=f"Nota / {self.ev[4]:g}", anchor="se", font=self._fb, fill=tema.GRIS)
        for j, (_, texto) in enumerate(self.criterios):
            x = self.x0 + j * self.w
            self.cab.create_line(x, 6, x, h - 6, fill=tema.BORDE)
            self.cab.create_text(x + 7, 8, anchor="nw", font=self._fp, fill=tema.TINTA,
                                 text=self._recortar(f"{j + 1}. {texto}", self.w - 14, self._fp, 4))

    def _pintar_fila(self, i):
        c, y, (id_est, nombre, activo) = self.c, i * self.alto, self.estudiantes[i]
        tag, m = f"f{i}", y + self.alto / 2
        c.delete(tag)
        foco = self.celda[0] == i
        tinta = tema.TINTA if activo else "#7b8790"
        c.create_rectangle(0, y, self.total, y + self.alto, fill=tema.ELEGIDO if foco else "white" if activo else "#f4f5f6",
                           width=0, tags=tag)
        c.create_line(0, y + self.alto - 1, self.total, y + self.alto - 1, fill=LINEA, tags=tag)
        c.create_text(12, m, anchor="w", font=self._fb if foco else self._f, fill=tinta, tags=tag, text=self._recortar(
            nombre + ("" if activo else " (retirado)"), self.x0 - 20, self._fb))
        for j, valor in enumerate(self.valores(id_est)):
            x = self.x0 + j * self.w
            borde = foco and self.celda[1] == j
            fondo, letra, texto = "white", tema.GRIS, ""
            if valor is not None and self.cotejo:
                (fondo, letra), texto = (SI, "Sí") if valor else (NO, "No")
            elif valor is not None:
                k = instrumentos.nivel(valor)
                (fondo, letra), texto = COLOR_NIVEL[k], f"{valor}  {NIVELES[k][0]}"
            c.create_rectangle(x + 4, y + 4, x + self.w - 4, y + self.alto - 5, fill=fondo, tags=tag,
                               outline=tema.PRIMARIO if borde else fondo if texto else tema.BORDE, width=2 if borde else 1)
            c.create_text(x + self.w / 2, m, text=texto, font=self._fb, fill=letra, tags=tag)
        texto, color = self.nota(id_est)
        c.create_text(self.total - 10, m, text=texto, anchor="e", fill=color, tags=tag,
                      font=self._fb if texto[-1:].isdigit() and "Falta" not in texto else self._fp)

    def _al_mover(self):
        j = self.celda[1]
        self.lbl_criterio.config(text=f"Criterio {j + 1}: " + self.criterios[j][1])
        listos = sum(1 for e in self.estudiantes if None not in self.valores(e[0]))
        self.lbl_estado.config(text=f"{listos} de {len(self.estudiantes)} calificados")

    # --- marcar ---
    def mover(self, i, j):
        """Lleva el foco a una celda; al pasarse de un lado sigue en la fila vecina."""
        n = len(self.criterios)
        i, j = i + (j // n), j % n
        if not 0 <= i < len(self.estudiantes):
            return
        antes, self.celda = self.celda[0], (i, j)
        for k in {antes, i}:
            self._pintar_fila(k)
        self._al_mover()
        total, y, visible = len(self.estudiantes) * self.alto, i * self.alto, int(self.c["height"])
        ini = self.c.canvasy(0)
        if y < ini:
            self.c.yview_moveto(y / total)
        elif y + self.alto > ini + visible:
            self.c.yview_moveto((y + self.alto - visible) / total)

    def marcar(self, valor):
        if not self.edita:
            return
        clave = self.criterios[self.celda[1]][0], self.estudiantes[self.celda[0]][0]
        if valor is None:
            self.marcas.pop(clave, None)
        else:
            self.marcas[clave] = valor
        self._pintar_fila(self.celda[0])
        self._al_mover()

    def llenar_si(self):
        """Lo vacío de los estudiantes activos pasa a Sí: después solo se marcan los No."""
        for i, (id_est, _, activo) in enumerate(self.estudiantes):
            if activo:
                for c, _ in self.criterios:
                    self.marcas.setdefault((c, id_est), 1)
                self._pintar_fila(i)
        self._al_mover()
        self.c.focus_set()

    def _clic(self, e):
        self.c.focus_set()
        i, j = int(self.c.canvasy(e.y) // self.alto), int((e.x - self.x0) // self.w)
        if not (0 <= i < len(self.estudiantes) and 0 <= j < len(self.criterios)):
            return
        self.mover(i, j)
        if not self.edita:
            return
        if self.cotejo:
            self.marcar({None: 1, 1: 0, 0: None}[self.valores(self.estudiantes[i][0])[j]])
            return
        menu = tk.Menu(self, tearoff=0, font=(tema.FUENTE, 10), bg="white", fg=tema.TINTA, activebackground=tema.ELEGIDO,
                       activeforeground=tema.TINTA, relief="flat")
        for sigla, nombre, desde, hasta in NIVELES:
            for v in range(hasta, desde - 1, -1):
                menu.add_command(label=f"{v}   {sigla}, {nombre}", command=lambda v=v: self.marcar(v))
        menu.add_separator()
        menu.add_command(label="Quitar", command=lambda: self.marcar(None))
        menu.tk_popup(e.x_root, e.y_root)

    def _tecla(self, e):
        i, j = self.celda
        pasos = {"Left": (0, -1), "Right": (0, 1), "Up": (-1, 0), "Down": (1, 0), "Return": (1, 0), "Tab": (0, 1)}
        if e.keysym in pasos:
            di, dj = pasos[e.keysym]
            self.mover(i + di, j + dj)
            return "break"
        if e.keysym in ("Delete", "BackSpace"):
            self.marcar(None)
            return "break"
        t = (e.char or "").lower()
        valor = {"s": 1, "n": 0}.get(t) if self.cotejo else (int(t) or 10) if t and t in "0123456789" else None
        if valor is not None and self.edita:
            self.marcar(valor)
            self.mover(i, j + 1)
            return "break"
        return None

    # --- terminar ---
    def guardar(self):
        cambios = self.cambios()
        if cambios:
            tocados = {e for _, e in cambios}
            con_marcas = {e for _, e in self.datos["marcas"]}
            a_mano = [e for e in tocados - con_marcas if self.notas.get((self.ev[0], e)) is not None]
            if a_mano and not messagebox.askyesno(
                    "Reemplazar notas", ("1 estudiante ya tenía una nota escrita a mano." if len(a_mano) == 1 else
                                         f"{len(a_mano)} estudiantes ya tenían una nota escrita a mano.")
                    + " Se cambia por la que sale de los criterios.\n\n¿Desea continuar?", parent=self):
                return
            if not database.guardar_marcas(self.ev[0], cambios):
                messagebox.showerror("No se guardó", "No se guardó ninguna nota. Cierre la ventana e intente de nuevo.",
                                     parent=self)
                return
            self.guardado = True
        self.destroy()

    def cerrar(self):
        if self.edita and self.cambios():
            r = messagebox.askyesnocancel("Notas sin guardar", "Hay cambios sin guardar.\n\n¿Desea guardarlos?", parent=self)
            if r is None:
                return
            if r:
                self.guardar()
                return
        self.destroy()
