"""Carnets por sede: la lista de estudiantes de una sede, para escribir los números uno tras otro."""
import tkinter as tk
from tkinter import ttk

import database
from views import ficha_estudiante as ficha
from views import tema, ui
from views.permisos import tiene_permiso, verificar_permiso


class CarnetsView(tk.Frame):
    FILTROS = [("todos", "Todos"), ("faltan", "Sin carnet"), ("tienen", "Con carnet")]

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        self._edita = tiene_permiso(usuario_id, "estudiantes", "editar")
        self._datos, self._actual, self._filtro = {}, None, "todos"
        cab = ui.cabecera(self, "Carnets por sede", "El número que cada institución da a sus estudiantes. "
                          "En INATEC es el N° único de persona")
        t = ui.tarjeta(self)
        t.pack(expand=True, fill="both", padx=20, pady=(0, 20))
        barra = tk.Frame(t, bg="white", padx=14, pady=12)
        barra.pack(fill="x")
        ui.etiqueta(barra, "Sede", font=(tema.FUENTE, 10, "bold")).pack(side="left", padx=(0, 8))
        self.var_sede = tk.StringVar()
        self.combo = ttk.Combobox(barra, textvariable=self.var_sede, state="readonly", width=36)
        self.combo.pack(side="left", padx=(0, 14))
        self.combo.bind("<<ComboboxSelected>>", lambda e: self._cambiar_sede())
        ui.buscador(barra, self._buscar, "Nombre, cédula o carnet…")[0].pack(side="left", fill="x", expand=True)
        self.filtros = ui.Filtros(t, self.FILTROS, self.filtrar, ("faltan",))
        self.filtros.pack(fill="x", padx=14, pady=(0, 10))
        self.lbl_error = ui.ayuda(t, "")
        if self._edita:
            ui.Boton(cab, "＋  Asignar a otro estudiante", self.crear).pack(side="right")
            pie = tk.Frame(t, bg="#f7f9fa", padx=14, pady=12)
            pie.pack(side="bottom", fill="x")
            self.lbl_error = ui.ayuda(pie, "")
            self.lbl_error.pack(side="bottom", fill="x", pady=(6, 0))
            self.btn_guardar = ui.Boton(pie, "Guardar y seguir", self.guardar_y_seguir, "exito")
            self.btn_guardar.pack(side="right")
            self.var_carnet = tk.StringVar()
            self.ent = ui.entrada(pie, textvariable=self.var_carnet, width=22)
            self.ent.pack(side="right", padx=10)
            self.ent.bind("<Return>", lambda e: self.guardar_y_seguir())
            self.ent.bind("<Down>", lambda e: self._mover(1))
            self.ent.bind("<Up>", lambda e: self._mover(-1))
            self.ent.bind("<Escape>", lambda e: self._llenar())
            self.lbl_quien = ui.etiqueta(pie, "", font=(tema.FUENTE, 11, "bold"))
            self.lbl_quien.pack(side="left", fill="x", expand=True)
        self.tabla = ui.Tabla(t, [("est", "Estudiante", 230, "w"), ("doc", "Documento", 138, "w"),
                                  ("grupo", "Grupo", 260, "w"), ("carnet", "Carnet", 140, "w")], self._elegido,
                              lambda: self._edita and self.ent.focus_set(),
                              vacio="Aquí aparecen los estudiantes inscritos en grupos de esta sede.", opcionales=("doc",))
        self.tabla.pack(expand=True, fill="both", padx=14, pady=(0, 10))
        self._listo = True
        self._llenar_sedes()

    # --- carga ---
    def _llenar_sedes(self):
        """Propone la sede del grupo que se estaba viendo; si no hay, una que use el Cuaderno Docente."""
        centros = database.obtener_todos_centros()
        con_carnet = {c[8] for c in database.obtener_todos_carnets()}
        centros = [c for c in centros if c[3] or c[0] in con_carnet]
        self._sedes = {ficha.nombre_sede(c[1], c[2]): c[0] for c in centros}
        self.combo["values"] = list(self._sedes)
        del_grupo = next((r[15] for r in database.obtener_todos_grupos() if r[0] == ui.Sesion.grupo), None)
        centros.sort(key=lambda c: (c[0] != del_grupo, not c[8]))
        self._sede = centros[0][0] if centros else None
        self.poner_sede(self._sede)

    def poner_sede(self, id_centro):
        self._sede = id_centro
        self.var_sede.set(next((k for k, v in self._sedes.items() if v == id_centro), ""))
        self._filtro = "todos"
        self.cargar()

    def _cambiar_sede(self):
        self.combo.selection_clear()
        if self._guardar():
            self.poner_sede(self._sedes[self.var_sede.get()])
        else:
            self.var_sede.set(next(k for k, v in self._sedes.items() if v == self._sede))

    def cargar(self):
        carnets = {c[7]: c[5] for c in database.obtener_todos_carnets() if c[8] == self._sede}
        grupos = {}
        for i in database.obtener_inscripciones():
            if i[4] == self._sede and i[3]:
                grupos.setdefault(i[0], []).append((i[6] or i[5]) + ("" if i[2] else " (retirado)"))
        self._datos = {e[0]: {"nombre": f"{e[3]}, {e[2]}", "doc": ui.cedula(e[1]), "grupo": ", ".join(grupos.get(e[0], [])),
                              "carnet": carnets.get(e[0], ""), "activo": e[5]}
                       for e in sorted(database.obtener_todos_estudiantes(), key=lambda e: ui.normalizar(f"{e[3]} {e[2]}"))
                       if e[0] in carnets or (e[0] in grupos and e[5])}
        partes = {"todos": list(self._datos), "faltan": [k for k, d in self._datos.items() if not d["carnet"]],
                  "tienen": [k for k, d in self._datos.items() if d["carnet"]]}
        if not partes[self._filtro]:
            self._filtro = "todos"
        self.filtros.pintar({k: len(v) for k, v in partes.items()}, self._filtro)
        self.tabla.poner((k, (d["nombre"], d["doc"], d["grupo"], d["carnet"] or "⚠ Falta"), "" if d["activo"] else "inactivo")
                         for k, d in ((k, self._datos[k]) for k in partes[self._filtro]))

    def filtrar(self, clave):
        if self._guardar():
            self._filtro = clave
            self.cargar()

    def _buscar(self, texto):
        if self._guardar():
            self.tabla.filtrar(texto)

    # --- escribir el carnet ---
    def _elegido(self, id_est):
        if not hasattr(self, "_listo") or not self._edita:
            return
        if id_est == self._actual and id_est is not None:
            return
        if not self._guardar():  # Lo escrito no se pierde al pasar a otro estudiante
            self.tabla.elegir(self._actual)
            return
        self._actual = id_est
        self._llenar()

    def _llenar(self):
        d = self._datos.get(self._actual)
        self.var_carnet.set(d["carnet"] if d else "")
        self.ent.config(state="normal" if d else "disabled")
        self.btn_guardar.habilitar(d is not None)
        self.lbl_quien.config(text=d["nombre"] if d else "Elija un estudiante para escribir su carnet",
                              fg=tema.TINTA if d else tema.GRIS)
        self._nota()

    def _nota(self, error=""):
        self.lbl_error.config(text=error or "Enter guarda y pasa al siguiente. Con ↑ y ↓ cambia de estudiante, Esc deshace.",
                              fg=tema.PELIGRO if error else tema.GRIS)

    def _guardar(self):
        """Guarda lo escrito si cambió. False si no se pudo; el motivo queda a la vista."""
        d = self._datos.get(self._actual) if self._edita else None
        carnet = self.var_carnet.get().strip().upper() if d else ""
        if not d or carnet == d["carnet"].upper():
            return True
        error = ficha.error_carnet(self._actual, self._sede, carnet)
        if not error and not ficha.guardar_carnet(self._actual, self._sede, carnet):
            error = "No se pudo guardar el carnet."
        if error:
            self._nota(error)
            self.ent.focus_set()
            return False
        d["carnet"] = carnet
        self.var_carnet.set(carnet)
        self.cargar()
        return True

    def _mover(self, paso):
        """Guarda y pasa a otro renglón de los que se ven."""
        visibles = [int(i) for i in self.tabla.tree.get_children()]
        if self._actual not in visibles:
            return False
        k = visibles.index(self._actual) + paso
        destino = visibles[k] if 0 <= k < len(visibles) else self._actual
        if not self._guardar():
            return False
        if self.tabla.tree.exists(str(destino)):  # Al guardar, un renglón puede salir de «Sin carnet»
            self.tabla.elegir(destino)
            self._actual = destino
            self._llenar()
            self.ent.focus_set()
            self.ent.select_range(0, "end")
        return True

    def guardar_y_seguir(self):
        d = self._datos.get(self._actual)
        if not d or not verificar_permiso(self.usuario_id, "estudiantes", "editar"):
            return
        if not self.var_carnet.get().strip():
            self._nota("Escriba el número de carnet.")
        elif self._mover(1):
            faltan = sum(not x["carnet"] for x in self._datos.values())
            ui.avisar(self, f"Guardado. Faltan {faltan}" if faltan else "Guardado. Todos tienen carnet")

    def crear(self):
        """Para quien no está en ningún grupo de la sede."""
        if self._guardar() and verificar_permiso(self.usuario_id, "estudiantes", "editar") and \
                ficha.pedir_carnet(self, None, self._sede):
            self.cargar()
            ui.avisar(self, "Carnet guardado")

    def puede_salir(self):
        return self._guardar()
