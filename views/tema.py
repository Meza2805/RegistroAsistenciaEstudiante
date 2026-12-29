"""
Colores, fuentes y estilo ttk de toda la interfaz. Se aplica una vez, en configurar(root).

Segoe UI solo existe en Windows; en Linux se usa la fuente del escritorio (Ubuntu en Mint).
Las vistas usan tema.FUENTE / tema.FUENTE_MONO, que se resuelven al llamar configurar(root).
"""
import tkinter.font as tkfont
from tkinter import ttk

FUENTE = "Segoe UI"
FUENTE_MONO = "Courier New"

_PREFERIDAS = ["Segoe UI", "Ubuntu", "Noto Sans", "DejaVu Sans", "Liberation Sans"]
_PREFERIDAS_MONO = ["Courier New", "Liberation Mono", "Ubuntu Mono", "DejaVu Sans Mono"]

TINTA = "#1e272e"      # Barra principal y títulos
GRIS = "#57636c"       # Texto secundario
FONDO = "#f1f2f6"      # Fondo de las pantallas
CAMPO = "#f4f6f8"      # Fondo de los campos de texto
BORDE = "#d5dbe1"
PRIMARIO = "#1f6fa8"
EXITO = "#1e8449"
AVISO = "#b9770e"
PELIGRO = "#c0392b"
ELEGIDO = "#d6e9f8"    # Fila seleccionada

BOTONES = {  # tipo: (fondo, letra, fondo al pasar el ratón)
    "primario": (PRIMARIO, "white", "#185a89"),
    "exito": (EXITO, "white", "#176739"),
    "secundario": ("#e8edf1", "#2d3436", "#d8e0e6"),
    "peligro": ("#fdecea", PELIGRO, "#f9d5d1"),
}


_escala = 1.0


def px(n):
    """Ancho en píxeles a la escala de la pantalla: la letra crece con ella, pero los anchos de Tk no."""
    return round(n * _escala)


def configurar(root):
    """Elige la primera fuente disponible y da estilo a los widgets ttk. Llamar antes de crear cualquier vista."""
    global FUENTE, FUENTE_MONO, _escala
    familias = set(tkfont.families(root))
    FUENTE = next((f for f in _PREFERIDAS if f in familias), "Helvetica")
    FUENTE_MONO = next((f for f in _PREFERIDAS_MONO if f in familias), "Courier")

    st = ttk.Style(root)
    st.theme_use("clam")  # Igual en Windows y Linux, y permite cambiar todos los colores
    st.configure(".", font=(FUENTE, 10), background="white", foreground=TINTA)
    letra = tkfont.Font(root=root, family=FUENTE, size=10)
    linea = letra.metrics("linespace")
    _escala = max(1.0, letra.measure("0" * 10) / 70)  # 70: Segoe UI con la pantalla al 100 %

    st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # Sin borde
    st.configure("Treeview", rowheight=linea + 14, background="white", fieldbackground="white", borderwidth=0)
    st.map("Treeview", background=[("selected", ELEGIDO)], foreground=[("selected", TINTA)])
    st.configure("Treeview.Cell", padding=(8, 0))
    st.configure("Treeview.Heading", font=(FUENTE, 9, "bold"), background="#eef1f4", foreground=GRIS, relief="flat",
                 borderwidth=0, padding=(8, 7))
    st.map("Treeview.Heading", background=[("active", "#e0e6eb")])

    st.configure("TCombobox", fieldbackground=CAMPO, background=CAMPO, bordercolor=BORDE, lightcolor=CAMPO,
                 darkcolor=CAMPO, arrowcolor=GRIS, padding=(8, 7), arrowsize=linea)
    st.map("TCombobox", fieldbackground=[("disabled", "#e8edf1"), ("readonly", CAMPO)],
           foreground=[("disabled", GRIS), ("readonly", TINTA)], selectbackground=[("readonly", CAMPO)],
           selectforeground=[("readonly", TINTA)], background=[("active", "#e8edf1")],
           bordercolor=[("focus", PRIMARIO)], lightcolor=[("focus", CAMPO)])
    root.option_add("*TCombobox.font", (FUENTE, 10))
    for opcion, valor in (("font", (FUENTE, 10)), ("background", "white"), ("foreground", TINTA),
                          ("selectBackground", ELEGIDO), ("selectForeground", TINTA), ("relief", "flat")):
        root.option_add(f"*TCombobox*Listbox.{opcion}", valor)

    st.configure("TNotebook", background=FONDO, borderwidth=0, bordercolor=BORDE, lightcolor="white",
                 darkcolor="white", tabmargins=(0, 0, 0, 0))
    st.configure("TNotebook.Tab", font=(FUENTE, 10, "bold"), padding=(18, 9), background="#e3e8ed", foreground=GRIS,
                 bordercolor=BORDE, lightcolor="#e3e8ed", focuscolor="white")
    st.map("TNotebook.Tab", background=[("selected", "white"), ("active", "#eef1f4")],
           foreground=[("selected", PRIMARIO)], lightcolor=[("selected", "white")], padding=[("selected", (18, 9))],
           expand=[("selected", (0, 0, 0, 0))])

    for eje, lados in (("Vertical", "ns"), ("Horizontal", "we")):  # Barra delgada, sin flechas
        st.layout(f"{eje}.TScrollbar", [(f"{eje}.Scrollbar.trough", {"sticky": lados, "children": [
            (f"{eje}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        st.configure(f"{eje}.TScrollbar", background="#c3ccd4", troughcolor="#f4f6f8", bordercolor="#f4f6f8",
                     lightcolor="#c3ccd4", darkcolor="#c3ccd4", gripcount=0, arrowsize=11, borderwidth=0)
        st.map(f"{eje}.TScrollbar", background=[("active", "#9aa7b2"), ("disabled", "#f4f6f8")],
               lightcolor=[("active", "#9aa7b2"), ("disabled", "#f4f6f8")],
               darkcolor=[("active", "#9aa7b2"), ("disabled", "#f4f6f8")])
