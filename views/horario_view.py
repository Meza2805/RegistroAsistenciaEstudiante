"""Horario de la escuela: cuál está abierto, los cinco pasos y el guardado automático."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import database
from horario import datos as D
from views import tema, ui
from views.horario_generar import Horario
from views.horario_pasos import Asignaturas, Cargas, Docentes, Escuela
from views.permisos import tiene_permiso, verificar_permiso

PASOS = [("escuela", "Escuela y horas", Escuela), ("asignaturas", "Asignaturas", Asignaturas), ("docentes", "Docentes", Docentes),
         ("cargas", "Quién da cada clase", Cargas), ("horario", "Horario", Horario)]


class HorarioView(tk.Frame):
    """Sin permiso de edición solo se ve el paso 5, con el horario ya armado y su Excel."""

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id, self.pagina, self.id, self.d = usuario_id, None, None, None
        self.edita, self.elimina = (tiene_permiso(usuario_id, "horario", a) for a in ("editar", "eliminar"))
        barra = tk.Frame(self, bg=tema.FONDO)
        barra.pack(fill="x", padx=16, pady=(12, 0))
        tk.Label(barra, text="Horario de la escuela", bg=tema.FONDO, fg=tema.TINTA, font=(tema.FUENTE, 16, "bold")).pack(side="left")
        self.b_mas = ui.Boton(barra, "Opciones  ▾", self._menu, padx=12, pady=5)
        if self.edita:
            self.b_mas.pack(side="right")
        self.combo = ttk.Combobox(barra, state="readonly", width=34)
        self.combo.pack(side="right", padx=10)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self._elegido())
        self.lbl_guardado = tk.Label(barra, bg=tema.FONDO, fg=tema.GRIS, font=(tema.FUENTE, 9))
        self.lbl_guardado.pack(side="right", padx=8)
        self.zona = tk.Frame(self, bg=tema.FONDO)
        self.zona.pack(expand=True, fill="both", padx=16, pady=12)
        self._abrir_otro()

    # --- horarios ---
    def _refrescar(self):
        self.lista = database.obtener_horarios()
        self.combo["values"] = [n for _, n in self.lista]
        if self.d:
            self.combo.current([i for i, _ in self.lista].index(self.id))
        else:
            self.combo.set("")

    def _elegido(self):
        self.combo.selection_clear()
        id_horario = self.lista[self.combo.current()][0]
        if id_horario != self.id and self.puede_salir():
            self.abrir(id_horario)
        else:
            self._refrescar()

    def puede_salir(self):
        return self.pagina is None or self.pagina.salir()

    def _abrir_otro(self):
        lista = database.obtener_horarios()
        self.abrir(lista[0][0]) if lista else self.bienvenida()

    def _agregar(self, d, paso=None):
        self.abrir(database.guardar_horario(d, self.usuario_id), paso)

    def abrir(self, id_horario, paso=None):
        self.d, self.id, self.pagina = D.completar(database.obtener_horario(id_horario)), id_horario, None
        self._refrescar()
        self._armar()
        self.ir(paso or ("horario" if not self.edita else "horario" if self.d["horario"] else next((k for k, _ in self._pendientes()), "horario")))

    def _pendientes(self):
        return D.revisar(self.d)[0]

    def _pedir_nombre(self, titulo, inicial=""):
        v = ui.pedir(self, titulo, [("nombre", "Nombre *", "texto", inicial, "Ej. I semestre 2027")],
                     lambda v: None if v["nombre"] else "Escriba un nombre.")
        return v and v["nombre"]

    def nuevo(self):
        nombre = self.puede_salir() and self._pedir_nombre("Nuevo horario")
        if nombre:
            self._agregar(D.nuevo(nombre), "escuela")

    def ejemplo(self):
        if self.puede_salir():
            self._agregar(D.ejemplo(), "horario")

    def copiar(self):
        nombre = self.puede_salir() and self._pedir_nombre("Copiar para otro semestre")
        if nombre:
            self._agregar(D.copiar_semestre(self.d, nombre), "docentes")
            ui.avisar(self, "Copiado: revise los docentes y quién da cada clase")

    def otro_turno(self):
        if not self.puede_salir():
            return
        primeras = [D.minutos(x["filas"][0][0]) for x in self.d["jornadas"]]
        tarde = primeras[0] >= 12 * 60
        campos = [("turno", "Nombre del turno *", "texto", D.TURNOS[not tarde], "Ej. Vespertino, Nocturno"),
                  ("e0", "Hora de entrada *", "texto", D.hora(primeras[0] + (-300 if tarde else 300)), "En formato de 24 horas. Ej. 12:30")]
        if 1 in self.d["dias"]:
            dias = " y ".join(D.DIAS[i].lower() for i, x in enumerate(self.d["dias"]) if x)
            campos.append(("e1", f"Hora de entrada: {dias} *", "texto", D.hora(primeras[1] + (-300 if tarde else 300)), "El día con otro horario"))

        def validar(v):
            if not v["turno"]:
                return "Escriba el nombre del turno."
            if ui.normalizar(v["turno"]) == ui.normalizar(self.d["turno"] or D.TURNOS[tarde]):
                return "Ese es el turno de este horario: escriba otro nombre."
            for k, x in zip(("e0", "e1"), self.d["jornadas"]):
                if k in v and D.minutos(v[k]) is None:
                    return f"«{v[k]}» no es una hora válida (ej. 12:30)."
                if k in v and D.minutos(v[k]) + D.minutos(x["filas"][-1][1]) - D.minutos(x["filas"][0][0]) >= 24 * 60:
                    return "Con esa entrada, las clases pasarían de la medianoche."
            return None
        v = ui.pedir(self, "Crear otro turno", campos, validar, "Es otro horario con las mismas secciones, asignaturas y docentes. "
                                                                "Después puede cambiar cualquiera.")
        if v:
            if not self.d["turno"]:
                self.d["turno"] = D.TURNOS[tarde]
                database.guardar_horario(self.d, self.usuario_id, self.id)
            self._agregar(D.copiar_turno(self.d, v["turno"], [v["e0"], v.get("e1", v["e0"])]), "escuela")
            ui.avisar(self, "Revise las horas y las secciones de este turno")

    def eliminar(self):
        if messagebox.askyesno("Eliminar horario", f"Se eliminará «{D.titulo(self.d)}» con sus docentes y su horario.\nNo se puede deshacer. "
                               "¿Desea continuar?", icon="warning"):
            database.eliminar_horario(self.id)
            self.d = self.id = self.pagina = None
            self._abrir_otro()

    def guardar_copia(self):
        limpio = "".join("-" if c in '\\/:*?"<>|' else c for c in D.titulo(self.d))
        ruta = self.puede_salir() and filedialog.asksaveasfilename(title="Guardar una copia", initialfile=limpio + ".json",
                                                                   defaultextension=".json", filetypes=[("Horario", "*.json")])
        if ruta:
            try:
                D.exportar(self.d, ruta)
                ui.avisar(self, "Copia guardada")
            except OSError as e:
                messagebox.showerror("No se pudo guardar", str(e))

    def abrir_copia(self):
        ruta = self.puede_salir() and filedialog.askopenfilename(title="Abrir una copia", filetypes=[("Horario", "*.json")])
        if ruta:
            try:
                self._agregar(D.leer(ruta))
            except (OSError, ValueError) as e:
                messagebox.showerror("No se pudo abrir", str(e))

    def _menu(self):
        m = tk.Menu(self, tearoff=0, font=(tema.FUENTE, 10), bg="white", fg=tema.TINTA, activebackground=tema.ELEGIDO,
                    activeforeground=tema.TINTA, relief="flat")
        m.add_command(label="Nuevo horario", command=self.nuevo)
        if self.d:
            m.add_command(label="Copiar para otro semestre", command=self.copiar)
            m.add_command(label="Crear otro turno", command=self.otro_turno)
        m.add_command(label="Abrir el ejemplo", command=self.ejemplo)
        m.add_separator()
        if self.d:
            m.add_command(label="Guardar una copia…", command=self.guardar_copia)
        m.add_command(label="Abrir una copia…", command=self.abrir_copia)
        if self.d and self.elimina:
            m.add_separator()
            m.add_command(label="Eliminar este horario", foreground=tema.PELIGRO, command=self.eliminar)
        m.tk_popup(self.b_mas.winfo_rootx(), self.b_mas.winfo_rooty() + self.b_mas.winfo_height())

    # --- pantalla ---
    def _limpiar(self):
        for w in self.zona.winfo_children():
            w.destroy()

    def bienvenida(self):
        self._limpiar()
        self._refrescar()
        f = ui.tarjeta(self.zona)
        f.pack(expand=True, fill="both")
        c = tk.Frame(f, bg="white")
        c.place(relx=.5, rely=.45, anchor="center")
        tk.Label(c, text="Arme el horario de toda la escuela", bg="white", fg=tema.TINTA, font=(tema.FUENTE, 20, "bold")).pack()
        tk.Label(c, text="Indique las secciones, las asignaturas y quién da cada clase.\nEl programa acomoda las horas sin que un docente quede en dos "
                 "aulas a la vez.", bg="white", fg=tema.GRIS, font=(tema.FUENTE, 11), justify="center").pack(pady=(6, 18))
        if not self.edita:
            ui.ayuda(c, "Todavía no hay ninguno. Lo crea quien tiene permiso para editar horarios.", font=(tema.FUENTE, 10)).pack()
            return
        b = tk.Frame(c, bg="white")
        b.pack()
        ui.Boton(b, "Crear un horario", self.nuevo, "primario").pack(side="left", padx=6)
        ui.Boton(b, "Ver un ejemplo", self.ejemplo).pack(side="left", padx=6)

    def _armar(self):
        self._limpiar()
        menu = ui.tarjeta(self.zona)
        if self.edita:
            menu.pack(side="left", fill="y", padx=(0, 12))
        self.pasos = {}
        for i, (clave, texto, _) in enumerate(PASOS, 1):
            f = tk.Frame(menu, bg="white", padx=12, pady=11, cursor="hand2")
            f.pack(fill="x")
            num = tk.Label(f, text=str(i), width=3, font=(tema.FUENTE, 10, "bold"), pady=4)
            num.pack(side="left", padx=(0, 10))
            t = tk.Frame(f, bg="white")
            t.pack(side="left", fill="x")
            l1 = tk.Label(t, text=texto, bg="white", fg=tema.TINTA, font=(tema.FUENTE, 10, "bold"), anchor="w", width=20)
            l2 = tk.Label(t, bg="white", font=(tema.FUENTE, 9), anchor="w")
            l1.pack(fill="x")
            l2.pack(fill="x")
            for w in (f, num, t, l1, l2):
                w.bind("<Button-1>", lambda e, k=clave: self.ir(k))
            self.pasos[clave] = f, num, t, l1, l2
        self.area = ui.tarjeta(self.zona)
        self.area.pack(side="left", expand=True, fill="both")

    def ir(self, clave):
        if not self.puede_salir():
            return
        if self.pagina:
            self.pagina.destroy()
        self.paso = clave
        self.pagina = next(c for k, _, c in PASOS if k == clave)(self.area, self)
        self.pagina.pack(expand=True, fill="both")
        self._marcar()

    def _marcar(self):
        mal, _ = D.revisar(self.d)
        faltan = {k for k, _ in mal}
        n, s = len(self.d["docentes"]), len(self.d["secciones"])
        sin = sum(doc is None for _, _, doc in D.pares(self.d))
        hay = bool(self.d["horario"])
        textos = {"escuela": f"{s} {'sección' if s == 1 else 'secciones'}", "asignaturas": f"{len(self.d['asignaturas'])} asignaturas",
                  "docentes": f"{n} {'docente' if n == 1 else 'docentes'}", "cargas": f"Faltan {sin}" if sin else "Completo",
                  "horario": "Listo" if hay and not mal else "Por generar"}
        for i, (clave, (f, num, t, l1, l2)) in enumerate(self.pasos.items(), 1):
            listo = {"escuela": s, "asignaturas": s, "docentes": n, "cargas": n and s and not sin, "horario": hay and not mal}[clave] and clave not in faltan
            fondo = tema.ELEGIDO if clave == self.paso else "white"
            for w in (f, t, l1, l2):
                w.config(bg=fondo)
            num.config(text="✔" if listo else str(i), bg=tema.EXITO if listo else "#e8edf1", fg="white" if listo else tema.GRIS)
            texto = textos[clave] if clave not in faltan or clave in ("cargas",) else "Falta completar"
            l2.config(text=texto if clave != "cargas" or n and s else "Por asignar", fg=tema.EXITO if listo else tema.AVISO)

    def cambio(self):
        """Guarda en cada cambio: no hay botón de guardar."""
        D.limpiar(self.d)
        try:
            database.guardar_horario(self.d, self.usuario_id, self.id)
            self.lbl_guardado.config(text="✔ Guardado", fg=tema.GRIS)
        except database.sqlite3.Error as e:
            self.lbl_guardado.config(text="⚠ No se pudo guardar", fg=tema.PELIGRO)
            messagebox.showerror("No se pudo guardar", f"Los últimos cambios no quedaron guardados.\n\n{e}")
        i = self.combo.current()
        if i >= 0 and self.lista[i][1] != D.titulo(self.d):
            self._refrescar()
        self._marcar()


class HorarioOpcionView(tk.Frame):
    """En Configuración: el horario es opcional y solo aparece en el menú si se activa."""

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        ui.cabecera(self, "Horario de la escuela", "Opcional: arma el horario de todas las secciones sin que un docente choque")
        t = ui.tarjeta(self, padx=26, pady=22)
        t.pack(fill="x", padx=20)
        self.var = tk.BooleanVar(self, database.horario_activo())
        ui.casilla(t, "Mostrar «Horario» en el menú de arriba", self.var, command=self.cambiar).pack(anchor="w")
        ui.ayuda(t, "Es para quien arma el horario de la escuela, por secciones y bloques de 45 minutos. Al ocultarlo no se borra nada.",
                 font=(tema.FUENTE, 10), wraplength=tema.px(620)).pack(anchor="w", padx=(28, 0), pady=(4, 0))
        if tiene_permiso(usuario_id, "roles", "ver"):
            ui.ayuda(t, "Quién puede verlo o cambiarlo se decide en Roles y permisos.", font=(tema.FUENTE, 10)).pack(anchor="w", padx=(28, 0))

    def cambiar(self):
        if not verificar_permiso(self.usuario_id, "configuracion", "editar"):
            self.var.set(not self.var.get())
            return
        database.activar_horario(self.var.get())
        self.winfo_toplevel().event_generate("<<MenuCambio>>")
        ui.avisar(self, "«Horario» ya está en el menú" if self.var.get() else "«Horario» quedó oculto")
