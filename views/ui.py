"""Piezas comunes de la interfaz: botones, campos, tablas, ventanas y avisos."""
import os
import re
import subprocess
import sys
import tkinter as tk
import unicodedata
from datetime import date, datetime
from tkinter import filedialog, messagebox, ttk

import database
from views import tema
from views.permisos import tiene_permiso

SI_NO = {"Sí": 1, "No": 0, "Sin indicar": None}


class Sesion:
    """Lo que se conserva al cambiar de pantalla."""
    grupo = None  # Último grupo elegido


# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------

def normalizar(texto):
    """Sin tildes ni mayúsculas, para buscar y ordenar."""
    t = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def cedula(dni):
    """0010101900001A -> 001-010190-0001A. Otros documentos quedan igual."""
    dni = str(dni or "")
    return f"{dni[:3]}-{dni[3:9]}-{dni[9:]}" if len(dni) == 14 and dni[:13].isdigit() and dni[13].isalpha() else dni


def fecha(texto):
    """date de un texto que empieza con AAAA-MM-DD, o None."""
    try:
        return datetime.strptime(str(texto)[:10].strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def fecha_corta(texto):
    """2026-10-13 18:00:00 -> 13/10/2026"""
    f = fecha(texto)
    return f"{f:%d/%m/%Y}" if f else ""


def saludo(hora):
    return "Buenos días" if hora < 12 else "Buenas tardes" if hora < 18 else "Buenas noches"


def numero(texto):
    texto = (texto or "").strip().replace(",", ".")
    return float(texto) if texto else None


def validar_fecha(texto):
    """Mensaje de error o None. Vacía es válida."""
    if not texto:
        return None
    try:
        datetime.strptime(texto, "%Y-%m-%d")
        return None
    except ValueError:
        return f"Fecha inválida «{texto}». Use el formato AAAA-MM-DD."


# ---------------------------------------------------------------------------
# Controles
# ---------------------------------------------------------------------------

class Boton(tk.Button):
    """tipo: primario (la acción principal), exito (guardar), secundario o peligro."""

    def __init__(self, parent, texto, comando, tipo="secundario", **kw):
        self._colores = tema.BOTONES[tipo]
        fondo, letra, sobre = self._colores
        op = dict(font=(tema.FUENTE, 10, "bold"), padx=14, pady=6)
        op.update(kw)
        super().__init__(parent, text=texto, command=comando, bg=fondo, fg=letra, activebackground=sobre,
                         activeforeground=letra, disabledforeground="#9aa7b2", relief="flat", bd=0, cursor="hand2", **op)
        self.bind("<Enter>", lambda e: self._pintar(sobre))
        self.bind("<Leave>", lambda e: self._pintar(fondo))

    def _pintar(self, fondo):
        if str(self["state"]) != "disabled":
            self.config(bg=fondo)

    def habilitar(self, si=True):
        self.config(state="normal" if si else "disabled", bg=self._colores[0] if si else "#eef1f4",
                    cursor="hand2" if si else "arrow")


def entrada(parent, **kw):
    op = dict(font=(tema.FUENTE, 11), bg=tema.CAMPO, fg=tema.TINTA, relief="flat", bd=6, highlightthickness=1,
              highlightbackground=tema.BORDE, highlightcolor=tema.PRIMARIO, insertbackground=tema.TINTA,
              disabledbackground="#e8edf1", disabledforeground=tema.GRIS)
    op.update(kw)
    return tk.Entry(parent, **op)


def area(parent, **kw):
    op = dict(font=(tema.FUENTE, 10), bg=tema.CAMPO, fg=tema.TINTA, relief="flat", height=3, wrap="word", padx=6, pady=4,
              highlightthickness=1, highlightbackground=tema.BORDE, highlightcolor=tema.PRIMARIO)
    op.update(kw)
    t = tk.Text(parent, **op)
    # Tab pasa al campo siguiente, como en el resto del formulario
    t.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus(), "break")[1])
    return t


def etiqueta(parent, texto, **kw):
    op = dict(bg=parent.cget("bg"), fg=tema.TINTA, font=(tema.FUENTE, 9, "bold"), anchor="w")
    op.update(kw)
    return tk.Label(parent, text=texto, **op)


def ayuda(parent, texto, **kw):
    op = dict(bg=parent.cget("bg"), fg=tema.GRIS, font=(tema.FUENTE, 9), anchor="w", justify="left")
    op.update(kw)
    return tk.Label(parent, text=texto, **op)


def casilla(parent, texto, var, **kw):
    """Casilla de verificación grande y legible. Funciona con clic y con la barra espaciadora."""
    fondo = kw.pop("bg", parent.cget("bg"))
    c = tk.Checkbutton(parent, variable=var, indicatoron=False, relief="flat", offrelief="flat", overrelief="flat", bd=0,
                       bg=fondo, activebackground=fondo, selectcolor=fondo, cursor="hand2", font=(tema.FUENTE, 11),
                       padx=4, **kw)

    def pintar(*_):
        if c.winfo_exists():
            c.config(text=("☑" if var.get() else "☐") + (f"  {texto}" if texto else ""),
                     fg=tema.PRIMARIO if var.get() else tema.GRIS)
    traza = var.trace_add("write", pintar)
    c.bind("<Destroy>", lambda e: var.trace_remove("write", traza))
    pintar()
    return c


def clave(parent, **kw):
    """Campo de contraseña con botón para verla. Devuelve (marco, entrada)."""
    marco = tk.Frame(parent, bg=tema.CAMPO, highlightthickness=1, highlightbackground=tema.BORDE)
    ent = entrada(marco, show="●", highlightthickness=0, **kw)
    ent.pack(side="left", fill="x", expand=True)
    ent.bind("<FocusIn>", lambda e: marco.config(highlightbackground=tema.PRIMARIO))
    ent.bind("<FocusOut>", lambda e: marco.config(highlightbackground=tema.BORDE))
    ver = tk.Button(marco, text="Ver", bg=tema.CAMPO, fg=tema.GRIS, activebackground=tema.CAMPO, relief="flat", bd=0,
                    font=(tema.FUENTE, 9), cursor="hand2", takefocus=False, width=7)

    def alternar():
        oculta = bool(ent["show"])
        ent.config(show="" if oculta else "●")
        ver.config(text="Ocultar" if oculta else "Ver")
    ver.config(command=alternar)
    ver.pack(side="right", padx=4)
    return marco, ent


def buscador(parent, al_cambiar, texto="Buscar…", ancho=32):
    """Campo de búsqueda con texto de ayuda. Devuelve (marco, StringVar)."""
    var = tk.StringVar()
    marco = tk.Frame(parent, bg=tema.CAMPO, highlightthickness=1, highlightbackground=tema.BORDE)
    tk.Label(marco, text="🔍", bg=tema.CAMPO, fg=tema.GRIS).pack(side="left", padx=(8, 0))
    ent = entrada(marco, textvariable=var, width=ancho, highlightthickness=0, font=(tema.FUENTE, 10), bd=5)
    ent.pack(side="left", fill="x", expand=True)
    pista = tk.Label(ent, text=texto, bg=tema.CAMPO, fg="#7b8790", font=(tema.FUENTE, 10), cursor="xterm")
    pista.bind("<Button-1>", lambda e: ent.focus())

    def cambio(*_):
        pista.place_forget() if var.get() else pista.place(x=2, rely=.5, anchor="w")
        al_cambiar(var.get())
    var.trace_add("write", cambio)
    pista.place(x=2, rely=.5, anchor="w")
    ent.bind("<Escape>", lambda e: var.set(""))
    return marco, var


class Filtros(tk.Frame):
    """
    Botones que muestran una parte de la lista, cada uno con su cantidad.
    opciones: [(clave, texto)]; avisos: las que piden atención. Las vacías se ocultan, salvo las primeras `fijas`.
    """

    def __init__(self, parent, opciones, al_cambiar, avisos=(), fijas=1):
        super().__init__(parent, bg=parent.cget("bg"))
        self._opciones, self._avisos, self._fijas = opciones, avisos, fijas
        self.botones = {}
        for clave_f, _ in opciones:
            self.botones[clave_f] = tk.Button(self, relief="flat", bd=0, padx=9, pady=6, cursor="hand2",
                                              font=(tema.FUENTE, 9, "bold"), activebackground=tema.ELEGIDO,
                                              command=lambda c=clave_f: al_cambiar(c))

    def pintar(self, cantidades, elegido):
        for i, (clave_f, texto) in enumerate(self._opciones):
            b, n, si, aviso = self.botones[clave_f], cantidades[clave_f], clave_f == elegido, clave_f in self._avisos
            b.pack_forget()
            if n or i < self._fijas:
                b.pack(side="left", padx=(0, 6))
            b.config(text=f"{texto}  {n}", bg=(tema.AVISO if aviso else tema.PRIMARIO) if si else
                     "#fdf3e1" if aviso else "#e8edf1", fg="white" if si else "#8a5a0b" if aviso else tema.TINTA)


def cabecera(parent, titulo, texto=""):
    """Título de la pantalla. Devuelve el marco, para añadir acciones a la derecha."""
    f = tk.Frame(parent, bg=tema.FONDO)
    f.pack(fill="x", padx=20, pady=(14, 10))
    izq = tk.Frame(f, bg=tema.FONDO)
    izq.pack(side="left")
    tk.Label(izq, text=titulo, bg=tema.FONDO, fg=tema.TINTA, font=(tema.FUENTE, 16, "bold")).pack(anchor="w")
    if texto:
        ayuda(izq, texto, font=(tema.FUENTE, 10)).pack(anchor="w")
    return f


def tarjeta(parent, **kw):
    return tk.Frame(parent, bg="white", highlightbackground=tema.BORDE, highlightthickness=1, **kw)


def desplazable(parent, fondo="white"):
    """Marco con barra vertical que solo aparece si hace falta. Devuelve el interior."""
    canvas = tk.Canvas(parent, bg=fondo, highlightthickness=0)
    sb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
    interior = tk.Frame(canvas, bg=fondo)
    ventana = canvas.create_window((0, 0), window=interior, anchor="nw")
    interior.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(ventana, width=e.width))
    canvas.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    canvas.pack(side="left", expand=True, fill="both")

    def rueda(paso):
        if canvas.yview() != (0.0, 1.0):
            canvas.yview_scroll(paso, "units")

    def activar(_):  # Solo mientras el ratón está encima
        canvas.bind_all("<MouseWheel>", lambda e: rueda(-1 if e.delta > 0 else 1))
        canvas.bind_all("<Button-4>", lambda e: rueda(-1))
        canvas.bind_all("<Button-5>", lambda e: rueda(1))

    def soltar(_):
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.unbind_all(ev)
    for w in (canvas, interior):
        w.bind("<Enter>", activar, add="+")
    canvas.bind("<Leave>", soltar, add="+")
    canvas.bind("<Destroy>", soltar, add="+")
    return interior


def avisar(widget, texto):
    """Aviso breve de que algo salió bien. Desaparece solo: no hay que cerrarlo."""
    raiz = widget._root()
    anterior = getattr(raiz, "_aviso_spae", None)
    if anterior is not None and anterior.winfo_exists():
        anterior.destroy()
    a = raiz._aviso_spae = tk.Label(raiz, text=f"✔  {texto}", bg=tema.EXITO, fg="white", font=(tema.FUENTE, 11, "bold"),
                                    padx=20, pady=12)
    a.place(relx=1, rely=1, x=-24, y=-24, anchor="se")
    a.lift()
    raiz.after(3000, lambda: a.winfo_exists() and a.destroy())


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


def guardar_excel(titulo, identificador, generar):
    """Pregunta dónde guardar «titulo identificador.xlsx», llama a generar(ruta) y ofrece abrirlo."""
    carpeta = next((c for c in (os.path.expanduser("~/Documentos"), os.path.expanduser("~/Documents"))
                    if os.path.isdir(c)), os.path.expanduser("~"))
    # Sin caracteres que Windows no admite en nombres de archivo
    limpio = "".join("-" if c in '\\/:*?"<>|' else c for c in identificador or "")
    ruta = filedialog.asksaveasfilename(title=f"Guardar {titulo}", initialdir=carpeta,
                                        initialfile=f"{titulo} {limpio}".strip() + ".xlsx", defaultextension=".xlsx",
                                        filetypes=[("Libro de Excel", "*.xlsx")])
    if not ruta:
        return False
    try:
        generar(ruta)
    except PermissionError:
        messagebox.showerror("No se pudo guardar", "El archivo está abierto o no tiene permiso para guardar en esa "
                                                   "carpeta.\n\nCiérrelo en Excel o elija otro nombre.")
        return False
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo generar el archivo.\n\nDetalle: {e}")
        return False
    if messagebox.askyesno("Archivo generado", f"Guardado en:\n{ruta}\n\n¿Desea abrirlo ahora?"):
        abrir_archivo(ruta)
    return True


# ---------------------------------------------------------------------------
# Tabla
# ---------------------------------------------------------------------------

class Tabla(tk.Frame):
    """
    Lista con búsqueda, orden por columna y mensaje cuando está vacía.
    columnas: [(clave, título, ancho, 'w' | 'center')].  El Treeview queda en .tree.
    opcionales: columnas que se ocultan, en ese orden, cuando no caben todas.
    """

    def __init__(self, parent, columnas, al_elegir=None, al_abrir=None, vacio="No hay registros.", multiple=False,
                 alto=8, opcionales=("modificado", "creado"), minimo_larga=120):
        super().__init__(parent, bg="white")
        self._titulos = {c[0]: c[1] for c in columnas}
        self._filas, self._filtro, self._orden = [], "", None
        self._vacio, self._opcionales, self._ocultas, self._minimo = vacio, opcionales, (), minimo_larga
        self._al_elegir = al_elegir
        self.tree = ttk.Treeview(self, columns=list(self._titulos), show="headings", height=alto,
                                 selectmode="extended" if multiple else "browse")
        for clave_c, titulo, ancho, lado in columnas:
            self.tree.heading(clave_c, text=titulo, anchor=lado, command=lambda c=clave_c: self._ordenar(c))
            self.tree.column(clave_c, width=tema.px(ancho), minwidth=tema.px(40), anchor=lado, stretch=False)
        self._anchos = {c[0]: c[2] for c in columnas}
        self.tree.bind("<Configure>", lambda e: self._repartir(e.width))
        self.tree.tag_configure("par", background="#f8fafb")
        self.tree.tag_configure("inactivo", foreground="#7b8790", background="#f4f4f4")
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)

        def mover(a, b):  # La barra solo se muestra si no cabe todo
            if float(a) <= 0 and float(b) >= 1:
                sb.grid_remove()
            else:
                sb.grid()
            sb.set(a, b)
        self.tree.configure(yscrollcommand=mover)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        # Tamaño fijo: si la tabla pidiera el ancho de sus columnas, repartirlas volvería a cambiar la ventana sin fin
        self.config(width=self.tree.winfo_reqwidth(), height=self.tree.winfo_reqheight())
        self.grid_propagate(False)
        self.lbl_vacio = tk.Label(self.tree, bg="white", fg=tema.GRIS, font=(tema.FUENTE, 11), justify="center")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._elegido())
        if al_abrir:
            def abrir(e):
                if self.tree.identify_row(e.y):
                    al_abrir()
            self.tree.bind("<Double-1>", abrir)
            self.tree.bind("<Return>", lambda e: al_abrir() if self.id() else None)

    def ocultar(self, *columnas):
        """Columnas que no se muestran por ahora."""
        if columnas != self._ocultas:
            self._ocultas = columnas
            self._repartir(self.tree.winfo_width())

    def _repartir(self, ancho_total):
        """
        Reparte el ancho disponible. Si falta, primero ceden las columnas largas (hasta minimo_larga) y después se ocultan
        las opcionales: el estado y los datos cortos siempre se ven enteros.
        """
        visibles = [c for c in self._anchos if c not in self._ocultas]

        def minimo():
            return sum(tema.px(min(self._anchos[c], self._minimo) if self._anchos[c] > 150 else self._anchos[c]) for c in visibles)
        for opcional in self._opcionales:
            if opcional in visibles and minimo() > ancho_total:
                visibles.remove(opcional)
        if list(self.tree["displaycolumns"]) != visibles:
            self.tree.configure(displaycolumns=visibles)
        anchos = {c: tema.px(self._anchos[c]) for c in visibles}
        largas = [c for c in visibles if self._anchos[c] > 150] or visibles
        sobra = ancho_total - sum(anchos.values())
        total = sum(anchos[c] for c in largas)
        for c in largas:
            anchos[c] = max(tema.px(min(self._anchos[c], self._minimo)), anchos[c] + sobra * anchos[c] // total)
        for c, ancho in anchos.items():
            self.tree.column(c, width=ancho)

    def poner(self, filas):
        """filas: [(id, valores, etiqueta o '')]"""
        self._filas = list(filas)
        self._pintar()

    def filtrar(self, texto):
        self._filtro = normalizar(texto).strip()
        self._pintar()

    def id(self):
        """Id de la fila elegida, o None. Se lee del identificador: los valores de Treeview pierden los ceros."""
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def ids(self):
        return [int(s) for s in self.tree.selection()]

    def elegir(self, id_fila):
        if self.tree.exists(str(id_fila)):
            self.tree.selection_set(str(id_fila))
            self.tree.see(str(id_fila))

    def _elegido(self):
        if self._al_elegir:
            self._al_elegir(self.id())

    def _pintar(self):
        antes = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        filas = self._filas
        if self._filtro:
            palabras = self._filtro.split()
            filas = [f for f in filas if all(p in normalizar(" ".join(map(str, f[1]))) for p in palabras)]
        if self._orden:
            col, al_reves = self._orden
            k = list(self._titulos).index(col)

            def valor(f):
                t = str(f[1][k]).replace("%", "").strip()
                try:
                    return 0, float(t), ""
                except ValueError:
                    f_ = re.search(r"(\d\d)/(\d\d)/(\d{4})", t)
                    if f_:
                        t = f"{f_[3]}-{f_[2]}-{f_[1]}"
                    return 1, 0, normalizar(t)
            filas = sorted(filas, key=valor, reverse=al_reves)
        for i, (id_fila, valores, etiqueta_f) in enumerate(filas):
            self.tree.insert("", "end", iid=str(id_fila), values=valores,
                             tags=(etiqueta_f,) if etiqueta_f else ("par",) if i % 2 else ())
        quedan = [s for s in antes if self.tree.exists(s)]
        if quedan:
            self.tree.selection_set(quedan)
        else:
            self._elegido()
        if filas:
            self.lbl_vacio.place_forget()
        else:
            self.lbl_vacio.config(text="Nada coincide con la búsqueda." if self._filas else self._vacio)
            self.lbl_vacio.place(relx=.5, rely=.5, anchor="center")

    def _ordenar(self, col):
        al_reves = bool(self._orden and self._orden[0] == col and not self._orden[1])
        self._orden = (col, al_reves)
        for c, titulo in self._titulos.items():
            self.tree.heading(c, text=titulo + ((" ▼" if al_reves else " ▲") if c == col else ""))
        self._pintar()


# ---------------------------------------------------------------------------
# Ventanas
# ---------------------------------------------------------------------------

class Dialogo(tk.Toplevel):
    """Ventana modal que se ajusta a su contenido. Añada los campos a .cuerpo y llame a mostrar()."""

    def __init__(self, parent, titulo, texto=""):
        super().__init__(parent)
        self.withdraw()  # Sin parpadeo mientras se arma
        self.title(titulo)
        self.configure(bg="white")
        self.resizable(False, False)
        if parent.winfo_toplevel().winfo_viewable():
            self.transient(parent.winfo_toplevel())
        cab = tk.Frame(self, bg=tema.TINTA, padx=25, pady=12)
        cab.pack(fill="x")
        tk.Label(cab, text=titulo, bg=tema.TINTA, fg="white", font=(tema.FUENTE, 13, "bold")).pack(anchor="w")
        self.lbl_texto = tk.Label(cab, text=texto, bg=tema.TINTA, fg="#c8d1d8", font=(tema.FUENTE, 9), justify="left")
        if texto:
            self.lbl_texto.pack(anchor="w")
        self.pie = tk.Frame(self, bg="white", padx=25, pady=14)
        self.pie.pack(side="bottom", fill="x")
        self.cuerpo = tk.Frame(self, bg="white", padx=25)
        self.cuerpo.pack(fill="both", expand=True, pady=(16, 0))
        self.lbl_error = tk.Label(self.pie, bg="white", fg=tema.PELIGRO, font=(tema.FUENTE, 10), justify="left",
                                  anchor="w")
        self.bind("<Escape>", lambda e: self.destroy())

    def botones(self, texto, comando, cancelar="Cancelar"):
        fila = tk.Frame(self.pie, bg="white")
        fila.pack(side="bottom", fill="x")
        Boton(fila, texto, comando, "exito").pack(side="right")
        if cancelar:
            Boton(fila, cancelar, self.destroy).pack(side="right", padx=10)
        self.bind("<Return>", lambda e: None if isinstance(e.widget, (tk.Text, tk.Button)) else comando())

    def campo(self, texto, widget=None, nota="", en=None):
        """Etiqueta encima del campo. Crea una entrada si no se le da widget (una función que recibe el padre)."""
        f = tk.Frame(en or self.cuerpo, bg="white")
        if en is None:
            f.pack(fill="x", pady=(0, 11))
        else:
            f.pack(side="left", fill="x", expand=True, anchor="n", padx=(12 if len(en.winfo_children()) > 1 else 0, 0))
        etiqueta(f, texto).pack(fill="x", pady=(0, 3))
        w = widget(f) if widget else entrada(f)
        w.pack(fill="x")
        if nota:
            ayuda(f, nota).pack(fill="x", pady=(2, 0))
        return w

    def fila(self):
        f = tk.Frame(self.cuerpo, bg="white")
        f.pack(fill="x", pady=(0, 11))
        return f

    def error(self, texto):
        self.lbl_error.config(text=texto)
        self.lbl_error.pack(side="top", fill="x", pady=(0, 10))
        self.centrar()

    _ancho = 420

    def centrar(self, ancho=None):
        self._ancho = ancho = ancho or self._ancho
        for lbl in (self.lbl_texto, self.lbl_error):
            lbl.config(wraplength=tema.px(ancho) - 50)
        self.update_idletasks()
        w = min(max(tema.px(ancho), self.winfo_reqwidth()), self.winfo_screenwidth() - 40)
        h = min(self.winfo_reqheight(), self.winfo_screenheight() - 80)
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+"
                      f"{max(0, (self.winfo_screenheight() - h) // 2 - 30)}")

    def mostrar(self, foco=None, ancho=None):
        self.centrar(ancho)
        self.deiconify()
        self.grab_set()
        (foco or self).focus_force()


class FormDialogo(Dialogo):
    """
    Formulario modal. campos: [(clave, etiqueta, tipo, valor_inicial, opciones)]; una lista de campos los pone en fila.
    tipos: texto | clave | numero | fecha | combo | buscar | sino | area | casilla | fijo.
    Para los de escribir, opciones es la nota de ayuda (en area, cuántas líneas se ven); 'buscar' es un combo que se filtra al escribir.
    validar(dict) devuelve el error o None.  Tras wait_window, .resultado es el dict o None si se canceló.
    """

    def __init__(self, parent, titulo, campos, validar=None, texto=""):
        super().__init__(parent, titulo, texto)
        self.resultado = None
        self._validar = validar
        self._vars = {}
        self.widgets = {}
        for c in campos:
            if isinstance(c, list):
                fila = self.fila()
                for sub in c:
                    self._agregar(*sub, en=fila)
            else:
                self._agregar(*c)
        self.botones("Guardar", self._aceptar)
        primero = next((w for w in self.widgets.values() if str(w.cget("state")) != "disabled"), None)
        self.mostrar(primero)

    def _agregar(self, clave_c, texto, tipo, inicial, opciones, en=None):
        if tipo == "area":
            w = self.campo(texto, lambda p: area(p, width=48, height=opciones or 3), en=en)
            w.insert("1.0", inicial or "")
            self._vars[clave_c] = (w, tipo)
        elif tipo == "casilla":
            var = tk.BooleanVar(value=bool(inicial))
            w = casilla(self.cuerpo, texto, var)
            w.pack(anchor="w", pady=(0, 10))
            self._vars[clave_c] = (var, tipo)
        elif tipo == "clave":
            var, ent = tk.StringVar(), []

            def crear(p):
                marco, e = clave(p, textvariable=var)
                ent.append(e)
                return marco
            self.campo(texto, crear, opciones or "", en=en)
            w = ent[0]
            self._vars[clave_c] = (var, tipo)
        else:
            var = tk.StringVar()
            if tipo == "buscar":
                w = self.campo(texto, lambda p: ttk.Combobox(p, textvariable=var, values=opciones),
                               "Escriba parte del nombre o de la cédula y pulse ↓", en=en)
                var.set(inicial or "")

                def filtrar(e):
                    if e.keysym not in ("Up", "Down", "Return", "Escape", "Tab"):
                        palabras = normalizar(var.get()).split()
                        w["values"] = [o for o in opciones if all(p in normalizar(o) for p in palabras)]
                w.bind("<KeyRelease>", filtrar)
            elif tipo in ("combo", "sino"):
                w = self.campo(texto, lambda p: ttk.Combobox(p, textvariable=var, state="readonly",
                                                             values=opciones if tipo == "combo" else list(SI_NO)), en=en)
                var.set((inicial or "") if tipo == "combo"
                        else next((k for k, v in SI_NO.items() if v == inicial), "Sin indicar"))
            else:
                w = self.campo(texto, lambda p: entrada(p, textvariable=var, width=20 if en else 40),
                               nota=opciones or "", en=en)
                if tipo == "fijo":
                    w.config(state="disabled")
                if tipo == "numero" and inicial is not None:
                    var.set(f"{inicial:g}")
                elif isinstance(inicial, date):
                    var.set(inicial.isoformat())
                else:
                    var.set(inicial or "")
            self._vars[clave_c] = (var, tipo)
        self.widgets[clave_c] = w

    def _aceptar(self):
        valores = {}
        for clave_c, (var, tipo) in self._vars.items():
            if tipo == "area":
                valores[clave_c] = var.get("1.0", tk.END).strip()
                continue
            if tipo == "casilla":
                valores[clave_c] = var.get()
                continue
            if tipo == "clave":
                valores[clave_c] = var.get()  # Los espacios son válidos en una contraseña
                continue
            texto = var.get().strip()
            if tipo == "buscar":  # Basta con escribir lo suficiente para que quede una sola opción
                opciones = self.widgets[clave_c]["values"]
                texto = opciones[0] if len(opciones) == 1 and texto else texto
            if tipo == "numero":
                try:
                    valores[clave_c] = numero(texto)
                except ValueError:
                    return self.error(f"«{texto}» no es un número.")
            elif tipo == "fecha":
                error = validar_fecha(texto)
                if error:
                    return self.error(error)
                valores[clave_c] = texto or None
            else:
                valores[clave_c] = SI_NO.get(texto) if tipo == "sino" else texto
        error = self._validar(valores) if self._validar else None
        if error:
            return self.error(error)
        self.resultado = valores
        self.destroy()


def pedir(parent, titulo, campos, validar=None, texto=""):
    dlg = FormDialogo(parent, titulo, campos, validar, texto)
    parent.wait_window(dlg)
    return dlg.resultado


# ---------------------------------------------------------------------------
# Grupo y secciones
# ---------------------------------------------------------------------------

class SelectorGrupo(tk.Frame):
    """Selector de grupo. La elección se conserva al pasar a otra pestaña o pantalla."""

    def __init__(self, parent, al_cambiar, inactivos=False, solo_cuaderno=False):
        super().__init__(parent, bg=parent.cget("bg"))
        self._al_cambiar, self._inactivos, self._solo_cuaderno = al_cambiar, inactivos, solo_cuaderno
        self.mapa = {}
        self.var = tk.StringVar()
        etiqueta(self, "Grupo", font=(tema.FUENTE, 10, "bold")).pack(side="left", padx=(0, 8))
        self.combo = ttk.Combobox(self, textvariable=self.var, state="readonly", width=74)
        self.combo.pack(side="left", fill="x", expand=True)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self._elegido())

    def refrescar(self, seleccionar=None):
        """Vuelve a leer los grupos y deja elegido el indicado, el último usado o el primero."""
        self.mapa = {database.etiqueta_grupo(r) + ("" if r[9] else "  (inactivo)"): r[0]
                     for r in database.obtener_todos_grupos()
                     if (r[9] or self._inactivos)
                     and (not self._solo_cuaderno or database.grupo_genera_cuaderno(r[0]))}
        self.combo["values"] = list(self.mapa)
        self.poner(seleccionar or Sesion.grupo)

    def poner(self, id_grupo):
        """False si el grupo no está en la lista; en ese caso queda el primero."""
        texto = next((k for k, v in self.mapa.items() if v == id_grupo), None)
        self.var.set(texto or next(iter(self.mapa), ""))
        return texto is not None

    def id(self):
        return self.mapa.get(self.var.get())

    def _elegido(self):
        self.combo.selection_clear()
        self._al_cambiar()


class SeccionesView(tk.Frame):
    """Menú lateral con las secciones que el rol puede ver y, a la derecha, la sección elegida."""
    titulo = ""
    SECCIONES = []  # texto, clave, vista, módulo de permisos (None = todos)
    APARTADOS = {}  # {clave: título del bloque del menú}. Sin él, un solo bloque con self.titulo

    def __init__(self, parent, usuario_id):
        super().__init__(parent, bg=tema.FONDO)
        self.usuario_id = usuario_id
        self.menu_options = [s for s in self.SECCIONES if s[3] is None or tiene_permiso(usuario_id, s[3], "ver")]

        menu = tk.Frame(self, bg="white", highlightbackground=tema.BORDE, highlightthickness=1)
        menu.pack(side="left", fill="y")
        self.buttons, bloque = {}, None
        for texto, clave_s, _, _ in self.menu_options:
            if self.APARTADOS.get(clave_s, self.titulo) != bloque:
                bloque = self.APARTADOS.get(clave_s, self.titulo)
                etiqueta(menu, bloque, fg=tema.GRIS).pack(fill="x", padx=20, pady=(18, 8))
            b = tk.Button(menu, text=texto, font=(tema.FUENTE, 10), relief="flat", bd=0, anchor="w", padx=20, pady=10,
                          width=20, cursor="hand2", activebackground=tema.ELEGIDO,
                          command=lambda c=clave_s: self.mostrar(c))
            b.pack(fill="x")
            self.buttons[clave_s] = b
        self.area = tk.Frame(self, bg=tema.FONDO)
        self.area.pack(side="left", expand=True, fill="both")
        self.mostrar(self.menu_options[0][1])

    def puede_salir(self):
        return all(v.puede_salir() for v in self.area.winfo_children() if hasattr(v, "puede_salir"))

    def mostrar(self, clave_s):
        """Abre una sección y la devuelve. None si había cambios sin guardar y el usuario decidió quedarse."""
        if not self.puede_salir():
            return None
        for k, b in self.buttons.items():
            b.config(bg=tema.ELEGIDO if k == clave_s else "white", fg=tema.PRIMARIO if k == clave_s else tema.TINTA,
                     font=(tema.FUENTE, 10, "bold" if k == clave_s else "normal"))
        for w in self.area.winfo_children():
            w.destroy()
        vista = next(s[2] for s in self.menu_options if s[1] == clave_s)(self.area, self.usuario_id)
        vista.pack(expand=True, fill="both")
        return vista
