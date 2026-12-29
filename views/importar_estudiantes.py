"""Ventana para inscribir en un grupo a los estudiantes de un Excel, con vista previa."""
import os
import tkinter as tk
from tkinter import ttk, messagebox

import database
from cuaderno.lista import limpiar_cedula
from views import tema, ui

SEXOS = {"Femenino": "F", "Masculino": "M", "Sin indicar": None}


class ImportarEstudiantes(ui.Dialogo):
    """lista: resultado de cuaderno.lista.leer. Al terminar llama a al_importar()."""

    def __init__(self, parent, usuario_id, id_grupo, ruta, lista, al_importar):
        self.grupo = next(r for r in database.obtener_todos_grupos() if r[0] == id_grupo)
        super().__init__(parent, "Importar estudiantes de Excel",
                         f"Archivo:  {os.path.basename(ruta)}\nSe inscriben en:  {database.etiqueta_grupo(self.grupo)}")
        self.usuario_id, self.id_grupo, self.al_importar = usuario_id, id_grupo, al_importar
        self.lista = lista
        self.resizable(True, True)
        self._construir()
        self._pintar()
        self.mostrar(ancho=1000)

    def _construir(self):
        codigo = self.lista["codigo"]
        if codigo and self.grupo[18] and codigo.strip().lower() != self.grupo[18].strip().lower():
            tk.Label(self.cuerpo, text=f"⚠  El archivo es del grupo {codigo}, pero este grupo es {self.grupo[18]}. "
                     "Revise que sea el correcto.", bg="#fdebd0", fg="#a04000", font=(tema.FUENTE, 10, "bold"),
                     anchor="w", padx=12).pack(fill="x", ipady=6, pady=(0, 10))
        fila = tk.Frame(self.pie, bg="white")
        fila.pack(side="bottom", fill="x")
        self.btn = ui.Boton(fila, "Importar", self._importar, "exito")
        self.btn.pack(side="right")
        ui.Boton(fila, "Cancelar", self.destroy).pack(side="right", padx=10)

        self.var_asistencia = tk.BooleanVar(value=False)
        existentes = {s[1] for s in database.obtener_historial_grupo(self.id_grupo)}
        self.fechas = [f for f in self.lista["fechas"] if f.isoformat() not in existentes]
        if self.fechas:
            texto = (f"Importar también la asistencia: {len(self.fechas)} clases, del {self.fechas[0]:%d/%m/%Y} "
                     f"al {self.fechas[-1]:%d/%m/%Y}")
            omitidas = len(self.lista["fechas"]) - len(self.fechas)
            if omitidas:
                texto += f"  ({omitidas} ya registradas no se tocan)"
            ui.casilla(self.pie, texto, self.var_asistencia).pack(side="top", anchor="w", pady=(0, 8))

        self.lbl = tk.Label(self.cuerpo, bg="white", font=(tema.FUENTE, 11, "bold"), anchor="w")
        self.lbl.pack(fill="x")
        ui.ayuda(self.cuerpo, "El nombre completo se separó en nombres y apellidos de forma automática. "
                 "Doble clic en una fila para corregirla.").pack(fill="x", pady=(0, 8))
        tabla = tk.Frame(self.cuerpo, bg="white")
        tabla.pack(expand=True, fill="both")
        cols = (("n", "#", 35), ("nombres", "Nombres", 210), ("apellidos", "Apellidos", 210),
                ("cedula", "Cédula", 140), ("sexo", "Sexo", 50), ("estado", "Estado", 80),
                ("resultado", "Qué se hará", 235))
        self.tree = ttk.Treeview(tabla, columns=[c[0] for c in cols], show="headings", height=14,
                                 selectmode="browse")
        for c, t, w in cols:
            self.tree.heading(c, text=t, anchor="w")
            self.tree.column(c, width=tema.px(w), anchor="w", stretch=c in ("nombres", "apellidos", "resultado"))
        self.tree.tag_configure("error", background="#fadbd8")
        self.tree.tag_configure("igual", foreground="#7b8790")
        sb = ttk.Scrollbar(tabla, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", expand=True, fill="both")
        self.tree.bind("<Double-1>", self._editar)

    def _pintar(self):
        registrados = {r[1] for r in database.obtener_todos_estudiantes()}
        en_grupo = {r[2] for r in database.obtener_estudiantes_de_grupo(self.id_grupo)}
        vistas, self.validos = set(), []
        nuevos = 0
        self.tree.delete(*self.tree.get_children())
        for i, e in enumerate(self.lista["estudiantes"]):
            c, tag = e["cedula"], ""
            if not c:
                texto, tag = ("Falta la cédula" if not e["cedula_original"] else "Cédula inválida") + ": no se importa", "error"
            elif not e["apellidos"]:
                texto, tag = "Faltan los apellidos: no se importa", "error"
            elif c in vistas:
                texto, tag = "Cédula repetida en el archivo: no se importa", "error"
            else:
                self.validos.append(e)
                if c in en_grupo:
                    texto, tag = "Ya está en el grupo", "igual"
                else:
                    nuevos += 1
                    texto = "Ya registrado: se inscribe" if c in registrados else "Nuevo: se registra e inscribe"
            vistas.add(c)
            self.tree.insert("", "end", iid=str(i), tags=(tag,), values=(
                i + 1, e["nombres"], e["apellidos"], ui.cedula(c) or e["cedula_original"] or "-",
                e["sexo"] or "-", "Activo" if e["activo"] else "Retirado", texto))
        errores = len(self.lista["estudiantes"]) - len(self.validos)
        self.lbl.config(text=f"{len(self.lista['estudiantes'])} estudiantes en el archivo  ·  {nuevos} por inscribir"
                        + (f"  ·  {errores} con problemas" if errores else ""),
                        fg=tema.PELIGRO if errores else tema.EXITO)
        self.nuevos = nuevos
        self.btn.config(text=f"Inscribir {nuevos}" if nuevos else "Importar")
        self.btn.habilitar(bool(nuevos or (self.validos and self.fechas)))

    def _editar(self, _evento=None):
        sel = self.tree.selection()
        if not sel:
            return
        e = self.lista["estudiantes"][int(sel[0])]
        d = ui.pedir(self, "Corregir estudiante", [
            ("nombres", "Nombres *", "texto", e["nombres"], None),
            ("apellidos", "Apellidos *", "texto", e["apellidos"], None),
            ("cedula", "Cédula o partida *", "texto", ui.cedula(e["cedula"]) or e["cedula_original"], None),
            ("telefono", "Teléfono", "texto", e["telefono"], None),
            ("sexo", "Sexo", "combo", next(k for k, v in SEXOS.items() if v == e["sexo"]), list(SEXOS)),
        ], lambda d: ("Complete los nombres y los apellidos." if not (d["nombres"] and d["apellidos"]) else
                      "La cédula no es válida. Ejemplo: 001-010190-0001A." if not limpiar_cedula(d["cedula"]) else None))
        self.grab_set()
        if d:
            e.update(nombres=d["nombres"].upper(), apellidos=d["apellidos"].upper(), telefono=d["telefono"],
                     cedula=limpiar_cedula(d["cedula"]), sexo=SEXOS[d["sexo"]])
            self._pintar()

    def _importar(self):
        fechas = self.fechas if self.var_asistencia.get() else []
        if not self.nuevos and not fechas:
            messagebox.showinfo("Nada que importar", "Todos los estudiantes ya están en el grupo.", parent=self)
            return
        errores = len(self.lista["estudiantes"]) - len(self.validos)
        if errores and not messagebox.askyesno(
                "Hay filas con problemas", f"{errores} estudiante(s) no se importarán (filas en rojo).\n\n"
                "¿Desea importar los demás?", parent=self):
            return
        try:
            r = database.importar_estudiantes(self.id_grupo, self.validos, fechas, self.usuario_id)
        except database.sqlite3.Error as e:
            messagebox.showerror("Error", f"No se importó ningún estudiante.\n\nDetalle: {e}", parent=self)
            return
        self.destroy()
        lineas = [f"Inscritos: {r['inscritos']}  ({r['nuevos']} registrados por primera vez)"]
        if r["retirados"]:
            lineas.append(f"De ellos, retirados: {r['retirados']}")
        if r["sesiones"]:
            lineas.append(f"Clases con asistencia importada: {r['sesiones']}")
        messagebox.showinfo("Importación terminada", "\n".join(lineas))
        self.al_importar()
