"""
Fuentes de la interfaz según el sistema operativo.
Segoe UI solo existe en Windows; en Linux se usa la fuente del escritorio (Ubuntu en Mint).
Las vistas usan tema.FUENTE / tema.FUENTE_MONO, que se resuelven al llamar configurar(root).
"""
import tkinter.font as tkfont

FUENTE = "Segoe UI"
FUENTE_MONO = "Courier New"

_PREFERIDAS = ["Segoe UI", "Ubuntu", "Noto Sans", "DejaVu Sans", "Liberation Sans"]
_PREFERIDAS_MONO = ["Courier New", "Liberation Mono", "Ubuntu Mono", "DejaVu Sans Mono"]


def configurar(root):
    """Elige la primera fuente disponible. Llamar una vez, antes de crear cualquier vista."""
    global FUENTE, FUENTE_MONO
    familias = set(tkfont.families(root))
    FUENTE = next((f for f in _PREFERIDAS if f in familias), "Helvetica")
    FUENTE_MONO = next((f for f in _PREFERIDAS_MONO if f in familias), "Courier")
