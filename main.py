import ctypes
import os
import sys
import tkinter as tk
from tkinter import messagebox
import database
from database import inicializar_db
from views.home_view import HomeView
from views.login_view import LoginView
from views.setup_view import SetupView
from views.permisos import tiene_permiso
from views.configuracion_view import ConfiguracionView
from views.estudiantes_view import EstudiantesView
from views.grupos_view import GruposView
from views.asistencia_view import AsistenciaView
from views.horario_view import HorarioView
from views import tema, ui

class AppAsistencia:
    def __init__(self, root):
        # Inicialización de base de datos (Sin borrar datos, solo asegura tablas)
        inicializar_db()

        # Fuente según el sistema (Segoe UI en Windows, la del escritorio en Linux)
        tema.configurar(root)
        
        self.root = root
        self.root.title("SPAE - Rafael Teach Edition")
        
        # --- PROTOCOLO DE CIERRE ---
        self.root.protocol("WM_DELETE_WINDOW", self.confirmar_salida)
        
        # --- CONFIGURACIÓN DEL ICONO ---
        ruta_icono = os.path.join(os.path.dirname(__file__), 'assets', 'asistencia.png')
        try:
            self.icono_app = tk.PhotoImage(file=ruta_icono)
            self.root.wm_iconphoto(True, self.icono_app)
        except Exception as e:
            print(f"Aviso: No se cargó el icono: {e}")
        
        # --- CONFIGURACIÓN DE GEOMETRÍA ---
        # En pantallas ampliadas (125 %, 150 %) la letra crece: la ventana mínima también, sin pasarse de la pantalla
        self.root.minsize(min(tema.px(1024), root.winfo_screenwidth()), min(tema.px(720), root.winfo_screenheight() - 80))
        try:
            self.root.state('zoomed')  # Windows / macOS
        except tk.TclError:
            self.root.attributes('-zoomed', True)  # Linux (X11)
        self.root.configure(bg=tema.FONDO)

        # --- Variables de Sesión ---
        self.usuario_id = None
        self.usuario_nombre = None
        self.docente_actual = "" 

        # --- Lanzar el Login ---
        self.root.withdraw()
        self.mostrar_login()

    # =========================================================================
    # MÉTODOS DE LA CLASE
    # =========================================================================

    def confirmar_salida(self):
        valor = messagebox.askquestion("Salir", "¿Está seguro que desea cerrar el sistema SPAE?", icon='warning')
        if valor == 'yes' and self._puede_salir():
            self.root.destroy()

    def mostrar_login(self, usuario_creado=""):
        # Primer arranque: no hay usuarios → crear el administrador antes del login
        if not database.hay_usuarios():
            SetupView(self.root, self.mostrar_login)
            return
        self.login_window = LoginView(self.root, self.login_exitoso, usuario_creado,
                                      "Su cuenta está lista. Entre con ella." if usuario_creado else "")

    def login_exitoso(self, id_u, nombre):
        self.usuario_id = id_u
        self.usuario_nombre = nombre
        self.docente_actual = nombre 
        
        self.root.deiconify()
        self.root.title(f"SPAE - Sesión Activa: {self.usuario_nombre}")
        
        self.buttons = {}
        self.current_tab = None
        self.setup_ui()

    MENU = [  # texto, clave, módulo de permisos. Configuración siempre es visible: contiene "Mi cuenta"
        ("Inicio", "home", None),
        ("Asistencia", "asistencia", "asistencia"),
        ("Grupos", "groups", "grupos"),
        ("Estudiantes", "estudiantes", "estudiantes"),
        ("Horario", "horario", "horario"),  # Opcional: se activa en Configuración
        ("Configuración", "config", None),
    ]

    def setup_ui(self):
        """Barra principal y área de trabajo"""
        self.navbar = tk.Frame(self.root, bg=tema.TINTA)
        self.navbar.pack(fill="x", side="top")
        tk.Label(self.navbar, text="SPAE", bg=tema.TINTA, fg="white",
                 font=(tema.FUENTE, 16, "bold")).pack(side="left", padx=(24, 18), pady=10)

        for texto, clave, modulo in self.MENU:
            if modulo and not tiene_permiso(self.usuario_id, modulo, "ver"):
                continue
            marco = tk.Frame(self.navbar, bg=tema.TINTA)
            marco.pack(side="left", fill="y")
            btn = tk.Button(marco, text=texto, font=(tema.FUENTE, 11), bg=tema.TINTA, fg="#c8d1d8", relief="flat", bd=0,
                            activebackground="#2f3b44", activeforeground="white", cursor="hand2", padx=16,
                            command=lambda k=clave: self.switch_tab(k))
            btn.raya = tk.Frame(marco, bg=tema.TINTA, height=3)  # Se colorea en la sección actual
            btn.raya.pack(side="bottom", fill="x")
            btn.pack(side="top", expand=True, fill="both")
            btn.bind("<Enter>", lambda e, b=btn: b.config(bg="#2f3b44"))
            btn.bind("<Leave>", lambda e, b=btn: b.config(bg=tema.TINTA))
            self.buttons[clave] = btn
        self._mostrar_horario()
        self.root.bind("<<MenuCambio>>", lambda e: self._mostrar_horario())

        cuenta = tk.Menubutton(self.navbar, text=f"👤  {self.usuario_nombre}  ▾", bg=tema.TINTA, fg="white",
                               activebackground="#2f3b44", activeforeground="white", relief="flat", cursor="hand2",
                               font=(tema.FUENTE, 10), padx=16)
        cuenta.pack(side="right", fill="y", padx=(0, 10))
        menu = tk.Menu(cuenta, tearoff=False, font=(tema.FUENTE, 10), bg="white", fg=tema.TINTA,
                       activebackground=tema.ELEGIDO, activeforeground=tema.TINTA)
        menu.add_command(label="Cambiar mi contraseña", command=self.abrir_mi_cuenta)
        menu.add_command(label="Cerrar sesión", command=self.cerrar_sesion)
        cuenta.config(menu=menu)

        self.content_area = tk.Frame(self.root, bg=tema.FONDO)
        self.content_area.pack(expand=True, fill="both")
        self.switch_tab("home")

    def _mostrar_horario(self):
        """Pone o quita «Horario» del menú según lo elegido en Configuración."""
        if "horario" in self.buttons:
            marco = self.buttons["horario"].master
            if database.horario_activo():
                marco.pack(side="left", fill="y", before=self.buttons["config"].master)
            else:
                marco.pack_forget()

    def abrir_mi_cuenta(self):
        if self.switch_tab("config"):
            self.content_area.winfo_children()[0].mostrar("cuenta")

    def cerrar_sesion(self):
        """Vuelve al acceso sin cerrar el programa, para que entre otra persona."""
        if not self._puede_salir():
            return
        self.navbar.destroy()
        self.content_area.destroy()
        ui.Sesion.grupo = None
        self.usuario_id = None
        self.root.withdraw()
        self.mostrar_login()

    def switch_tab(self, key):
        """Cambia de sección. False si había cambios sin guardar y el usuario decidió quedarse."""
        if not self._puede_salir():
            return False
        for k, b in self.buttons.items():
            b.config(fg="white" if k == key else "#c8d1d8")
            b.raya.config(bg="#4aa3df" if k == key else tema.TINTA)
        self.current_tab = key
        for widget in self.content_area.winfo_children():
            widget.destroy()
        if key == "home":
            view = HomeView(self.content_area, self.docente_actual, self.usuario_id, self.abrir_cuaderno,
                            self.pasar_lista, self.ir_a)
        else:
            view = {"config": ConfiguracionView, "estudiantes": EstudiantesView, "groups": GruposView,
                    "asistencia": AsistenciaView, "horario": HorarioView}[key](self.content_area, self.usuario_id)
            if key in ("estudiantes", "config"):
                view.ir_a = self.ir_a  # Para abrir un grupo desde una ficha
            if key == "groups":
                view.tab_cuaderno.ir_a = self.ir_a  # Para corregir lo que falta en otras secciones
        view.pack(fill="both", expand=True)
        return True

    def _puede_salir(self):
        """False si la vista actual tiene cambios sin guardar y el usuario decide quedarse."""
        vistas = self.content_area.winfo_children() if hasattr(self, "content_area") else []
        return all(v.puede_salir() for v in vistas if hasattr(v, "puede_salir"))

    def abrir_cuaderno(self, id_grupo):
        if self.switch_tab("groups"):
            self.content_area.winfo_children()[0].abrir_cuaderno(id_grupo)

    def ir_a(self, key, apartado=None):
        """Abre una sección y, si se indica, uno de los apartados de su menú lateral."""
        if self.switch_tab(key) and apartado:
            self.content_area.winfo_children()[0].mostrar(apartado)

    def pasar_lista(self, id_grupo, fecha=None):
        """Abre la lista de un grupo, hoy o en la fecha indicada."""
        ui.Sesion.grupo = id_grupo
        if self.switch_tab("asistencia") and fecha:
            self.content_area.winfo_children()[0].tab_lista.abrir(id_grupo, fecha.isoformat())


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Letra nítida en pantallas ampliadas
        except (AttributeError, OSError):
            pass  # Windows anterior a 8.1
        # El instalador lo usa para saber que SPAE está abierto; el identificador agrupa la ventana con su acceso directo
        abierto = ctypes.windll.kernel32.CreateMutexW(None, False, "SPAE_Asistencia_Abierto")
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RafaelTeach.SPAE")
    root = tk.Tk()
    app = AppAsistencia(root)
    root.mainloop()