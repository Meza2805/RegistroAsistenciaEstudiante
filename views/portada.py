"""Lo común a las ventanas de antes de entrar: acceso y configuración inicial."""
import os
import sys
import tkinter as tk

from views import tema, ui


class VentanaAcceso(tk.Toplevel):
    """Ventana de dos partes: a la izquierda la portada (.portada) y a la derecha el formulario (.form)."""

    def __init__(self, parent, titulo):
        super().__init__(parent)
        self.withdraw()  # Sin parpadeo mientras se arma
        self.title(titulo)
        self.resizable(False, False)
        self.configure(bg="white")
        self.protocol("WM_DELETE_WINDOW", self.salir_sistema)
        self.portada = tk.Frame(self, bg=tema.TINTA, padx=36, pady=32)
        self.portada.pack(side="left", fill="y")
        fila = tk.Frame(self.portada, bg=tema.TINTA)
        fila.pack(anchor="w")
        try:
            ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "asistencia.png")
            img = tk.PhotoImage(master=self, file=ruta)
            self._logo = img.subsample(max(1, round(img.height() / tema.px(44))))
            tk.Label(fila, image=self._logo, bg=tema.TINTA).pack(side="left", padx=(0, 12))
        except tk.TclError:
            pass  # Sin logo la ventana sigue siendo útil
        tk.Label(fila, text="SPAE", bg=tema.TINTA, fg="white", font=(tema.FUENTE, 24, "bold")).pack(side="left")
        tk.Label(self.portada, text="Sistema Profesional de Asistencia Estudiantil", bg=tema.TINTA, fg="#c8d1d8",
                 font=(tema.FUENTE, 10)).pack(anchor="w", pady=(6, 0))
        self.form = tk.Frame(self, bg="white", padx=44, pady=32)
        self.form.pack(side="left", fill="both", expand=True)

    def encabezado(self, titulo, texto):
        ui.etiqueta(self.form, titulo, font=(tema.FUENTE, 18, "bold")).pack(fill="x")
        ui.ayuda(self.form, texto, font=(tema.FUENTE, 10)).pack(fill="x", pady=(2, 20))

    def mostrar(self, foco):
        """Centrada; el tamaño sale del contenido y de la escala de la pantalla."""
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"{w}x{h}+{max(0, (self.winfo_screenwidth() - w) // 2)}+"
                      f"{max(0, (self.winfo_screenheight() - h) // 2 - 30)}")
        self.deiconify()
        self.focus_force()
        self.grab_set()
        foco.focus()

    def salir_sistema(self):
        """Cierra completamente la aplicación"""
        self.master.destroy()
        sys.exit()


class ListaAnimada(tk.Canvas):
    """Una lista de clase que se marca sola, con pausas largas para no distraer."""
    MARCAS = "PPTPAP"
    COLORES = {"P": "#2e9e5b", "T": "#d9a13b", "A": "#cf5446"}
    NOMBRES = 120, 92, 134, 104, 88, 116  # Ancho del renglón que hace de nombre

    def __init__(self, parent):
        self.alto = tema.px(34)
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, width=tema.px(270),
                         height=self.alto * len(self.MARCAS))
        self._k = 0
        self._paso()

    def _paso(self):
        if not self.winfo_exists():
            return
        self._pintar()
        fin = self._k == len(self.MARCAS)
        self._k = 0 if fin else self._k + 1
        self.after(6000 if fin else 380, self._paso)

    def _pintar(self):
        self.delete("all")
        px, h = tema.px, self.alto
        for i, marca in enumerate(self.MARCAS):
            y = i * h + h // 2
            hecho, ahora = i < self._k, i == self._k
            self.create_rectangle(0, i * h + 2, px(270), (i + 1) * h - 2, width=0, fill="#2f3b44" if ahora else "#26313a")
            self.create_oval(px(10), y - px(8), px(26), y + px(8), width=0, fill="#4d5c67")
            self.create_line(px(38), y, px(38 + self.NOMBRES[i]), y, width=px(6), capstyle="round",
                             fill="#8d9aa4" if hecho else "#56646f")
            self.create_rectangle(px(234), y - px(10), px(258), y + px(10), width=0,
                                  fill=self.COLORES[marca] if hecho else "#3a4751")
            if hecho:
                self.create_text(px(246), y, text=marca, fill="white", font=(tema.FUENTE, 9, "bold"))
