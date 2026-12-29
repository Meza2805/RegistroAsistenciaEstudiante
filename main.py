import tkinter as tk
from tkinter import ttk, messagebox
import os 
import database
from database import inicializar_db
from views.home_view import HomeView
from views.login_view import LoginView
from views.setup_view import SetupView
from views.permisos import tiene_permiso
from views.configuracion_view import ConfiguracionView
# 1. Importamos la nueva vista de Estudiantes
from views.estudiantes_view import EstudiantesView
from views.grupos_view import GruposView
from views.asistencia_view import AsistenciaView
from views import tema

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
        self.root.minsize(1024, 720) 
        try:
            self.root.state('zoomed')  # Windows / macOS
        except tk.TclError:
            self.root.attributes('-zoomed', True)  # Linux (X11)
        self.root.configure(bg="#f1f2f6") 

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

    def mostrar_login(self):
        # Primer arranque: no hay usuarios → crear el administrador antes del login
        if not database.hay_usuarios():
            SetupView(self.root, self.mostrar_login)
            return
        self.login_window = LoginView(self.root, self.login_exitoso)

    def login_exitoso(self, id_u, nombre):
        self.usuario_id = id_u
        self.usuario_nombre = nombre
        self.docente_actual = nombre 
        
        self.root.deiconify()
        self.root.title(f"SPAE - Sesión Activa: {self.usuario_nombre}")
        
        self.buttons = {}
        self.current_tab = None
        self.setup_ui()

    def setup_ui(self):
        """Configura la interfaz principal"""
        self.navbar = tk.Frame(self.root, bg="#1e272e", height=70)
        self.navbar.pack(fill="x", side="top")
        self.navbar.pack_propagate(False)

        btn_logo = tk.Button(self.navbar, text="SPAE | Rafael Teach", 
                            fg="#dcdde1", bg="#1e272e", 
                            font=(tema.FUENTE, 14, "bold"), padx=30,
                            relief="flat", activebackground="#1e272e", 
                            activeforeground="white", cursor="hand2",
                            command=lambda: self.switch_tab("home"))
        btn_logo.pack(side="left")

        nav_container = tk.Frame(self.navbar, bg="#1e272e")
        nav_container.pack(pady=(20, 0), padx=20, side="left")

        # (texto, clave, módulo de permisos). Configuración siempre es visible
        # porque contiene "Mi Cuenta"; sus secciones se filtran por dentro.
        menu_items = [
            ("CONFIGURACIÓN", "config",      None),
            ("ESTUDIANTES",   "estudiantes", "estudiantes"),
            ("GRUPOS",        "groups",      "grupos"),
            ("ASISTENCIA",    "asistencia",  "asistencia")
        ]

        for text, key, modulo in menu_items:
            if modulo and not tiene_permiso(self.usuario_id, modulo, "ver"):
                continue
            btn = tk.Button(nav_container, text=text, font=(tema.FUENTE, 9, "bold"),
                            bg="#1e272e", fg="#95a5a6", relief="flat",
                            activebackground="#1e272e", activeforeground="white",
                            cursor="hand2", padx=15, pady=10,
                            command=lambda k=key: self.switch_tab(k))
            btn.pack(side="left")
            self.buttons[key] = btn
            
            btn.bind("<Enter>", lambda e, b=btn: self.on_hover(b))
            btn.bind("<Leave>", lambda e, b=btn: self.on_leave(b))

        user_info = tk.Frame(self.navbar, bg="#1e272e")
        user_info.pack(side="right", padx=30, pady=15)
        tk.Label(user_info, text=f"👤 {self.usuario_nombre}", 
                 bg="#1e272e", fg="#ecf0f1", font=(tema.FUENTE, 10, "bold")).pack()

        self.content_area = tk.Frame(self.root, bg="#f1f2f6")
        self.content_area.pack(expand=True, fill="both")

        self.switch_tab("home")

    def switch_tab(self, key):
        """Manejador de cambio de pestañas"""
        if not self._puede_salir():
            return
        if self.current_tab in self.buttons:
            self.buttons[self.current_tab].configure(fg="#95a5a6", bg="#1e272e")

        # Limpiar el área de contenido
        for widget in self.content_area.winfo_children():
            widget.destroy()

        self.current_tab = key
        if key in self.buttons:
            self.buttons[key].configure(fg="white", bg="#2f3640")

        # --- LÓGICA DE CARGA DE VISTAS ---
        if key != "home" and key not in self.buttons:
            key = "home"  # Módulo no permitido para este rol

        if key == "home":
            view = HomeView(self.content_area, self.docente_actual, self.usuario_id, self.abrir_cuaderno)
            view.pack(expand=True, fill="both")
        
        elif key == "config":
            view = ConfiguracionView(self.content_area, self.usuario_id)
            view.pack(expand=True, fill="both")
        
        # 2. Renderizamos la nueva vista de Estudiantes
        elif key == "estudiantes":
            view = EstudiantesView(self.content_area, self.usuario_id)
            view.pack(expand=True, fill="both")

        elif key == "groups":
            view = GruposView(self.content_area, self.usuario_id)
            view.pack(expand=True, fill="both")

        elif key == "asistencia":
            view = AsistenciaView(self.content_area, self.usuario_id)
            view.pack(expand=True, fill="both")
            
        else:
            msg_frame = tk.Frame(self.content_area, bg="#f1f2f6")
            msg_frame.pack(expand=True)
            tk.Label(msg_frame, text=f"Módulo de {key.capitalize()} en desarrollo", 
                     bg="#f1f2f6", fg="#7f8c8d", font=(tema.FUENTE, 16)).pack()

    def _puede_salir(self):
        """False si la vista actual tiene cambios sin guardar y el usuario decide quedarse."""
        vistas = self.content_area.winfo_children() if hasattr(self, "content_area") else []
        return all(v.puede_salir() for v in vistas if hasattr(v, "puede_salir"))

    def abrir_cuaderno(self, id_grupo):
        self.switch_tab("groups")
        self.content_area.winfo_children()[0].abrir_cuaderno(id_grupo)

    def on_hover(self, btn):
        if btn["fg"] != "white": 
            btn.configure(bg="#2c3e50", fg="#ecf0f1")

    def on_leave(self, btn):
        if btn["fg"] != "white":
            btn.configure(bg="#1e272e", fg="#95a5a6")

if __name__ == "__main__":
    root = tk.Tk()
    app = AppAsistencia(root)
    root.mainloop()