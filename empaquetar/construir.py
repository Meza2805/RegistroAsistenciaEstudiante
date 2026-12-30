"""
Crea dist/SPAE-Instalador.exe: un solo archivo que instala SPAE en Windows sin pedir Python.

Lleva dentro el Python oficial con el que se ejecuta este script (solo lo que SPAE usa) y el código de la app.
Necesita Windows, Python 3.10+ de python.org e Inno Setup 6 (winget install JRSoftware.InnoSetup).
Uso:  py empaquetar/construir.py            arma el paquete y el instalador
      py empaquetar/construir.py --carpeta  solo arma dist/SPAE, para probarlo sin instalar
"""
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
import py_compile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from version import VERSION  # noqa: E402

DIST = os.path.join(RAIZ, "dist")
APP = os.path.join(DIST, "SPAE")
PY = sys.base_prefix
SIN_USO = {"test", "idlelib", "lib2to3", "ensurepip", "site-packages", "turtledemo", "distutils", "pydoc_data", "unittest",
           "asyncio", "multiprocessing", "concurrent", "venv", "msilib", "wsgiref", "xmlrpc", "curses", "dbm", "tomllib",
           "__pycache__", "tests", "tkinter/test"}
DLLS = ["_bz2.pyd", "_ctypes.pyd", "_decimal.pyd", "_elementtree.pyd", "_hashlib.pyd", "_lzma.pyd", "_socket.pyd",
        "_sqlite3.pyd", "_tkinter.pyd", "pyexpat.pyd", "select.pyd", "unicodedata.pyd", "libcrypto-3.dll", "libffi-8.dll",
        "sqlite3.dll", "tcl86t.dll", "tk86t.dll", "zlib1.dll"]


def biblioteca(destino):
    """La biblioteca estándar, compilada y en un solo .zip."""
    lib, tmp = os.path.join(PY, "Lib"), os.path.join(DIST, "tmp.pyc")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for carpeta, subs, archivos in os.walk(lib):
            rel = os.path.relpath(carpeta, lib).replace("\\", "/")
            subs[:] = [s for s in subs if s not in SIN_USO and (s if rel == "." else f"{rel}/{s}") not in SIN_USO]
            for a in archivos:
                if a.endswith(".py"):
                    nombre = a if rel == "." else f"{rel}/{a}"
                    py_compile.compile(os.path.join(carpeta, a), tmp, dfile=nombre, doraise=True, optimize=0,
                                       invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                    z.write(tmp, nombre + "c")
    os.remove(tmp)


def carpeta():
    if os.path.isdir(APP):
        shutil.rmtree(APP)
    os.makedirs(os.path.join(APP, "DLLs"))
    dll = f"python{sys.version_info[0]}{sys.version_info[1]}"
    for a in ("pythonw.exe", "python3.dll", dll + ".dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        shutil.copy2(os.path.join(PY, a), APP)
    shutil.copy2(os.path.join(PY, "LICENSE.txt"), os.path.join(APP, "LICENCIA-Python.txt"))
    for a in DLLS:
        if os.path.exists(os.path.join(PY, "DLLs", a)):
            shutil.copy2(os.path.join(PY, "DLLs", a), os.path.join(APP, "DLLs"))
    biblioteca(os.path.join(APP, dll + ".zip"))
    # Con este archivo usa solo lo que trae, aunque la computadora tenga otro Python
    with open(os.path.join(APP, dll + "._pth"), "w", encoding="ascii") as f:
        f.write(f"{dll}.zip\nDLLs\napp\n")
    for d in ("tcl8.6", "tk8.6"):
        shutil.copytree(os.path.join(PY, "tcl", d), os.path.join(APP, "tcl", d),
                        ignore=shutil.ignore_patterns("tzdata", "demos", "images", "*.lib", "*.sh"))
    app = os.path.join(APP, "app")
    os.makedirs(os.path.join(app, "assets"))
    for a in ("main.py", "database.py", "version.py"):
        shutil.copy2(os.path.join(RAIZ, a), app)
    for d in ("views", "cuaderno", "horario", "plantillas"):
        shutil.copytree(os.path.join(RAIZ, d), os.path.join(app, d), ignore=shutil.ignore_patterns("__pycache__", "~$*"))
    for a in ("asistencia.png", "asistencia.ico"):
        shutil.copy2(os.path.join(RAIZ, "assets", a), os.path.join(app, "assets"))
    # Nada de esto debe viajar en el instalador
    malos = [f for f in glob.glob(os.path.join(APP, "**", "*"), recursive=True)
             if f.lower().endswith((".db", ".db-journal", ".csv", ".xls", ".ods")) or
             (f.lower().endswith(".xlsx") and os.path.basename(f) != "cuaderno_docente_inatec.xlsx")]
    if malos:
        sys.exit("Hay archivos con posibles datos personales: " + ", ".join(malos))
    print("Carpeta lista:", round(sum(os.path.getsize(f) for f in glob.glob(os.path.join(APP, "**", "*"), recursive=True)
                                      if os.path.isfile(f)) / 1e6, 1), "MB")


def instalador():
    lugares = [os.path.join(os.environ.get(v, ""), *p) for v, p in (
        ("LOCALAPPDATA", ("Programs", "Inno Setup 6")), ("ProgramFiles(x86)", ("Inno Setup 6",)), ("ProgramFiles", ("Inno Setup 6",)))]
    iscc = next((os.path.join(x, "ISCC.exe") for x in lugares if os.path.exists(os.path.join(x, "ISCC.exe"))), None)
    if not iscc:
        sys.exit("Falta Inno Setup 6: winget install JRSoftware.InnoSetup")
    subprocess.run([iscc, "/Qp", f"/DVersion={VERSION}", os.path.join(RAIZ, "empaquetar", "spae.iss")], check=True)
    exe = os.path.join(DIST, "SPAE-Instalador.exe")
    with open(exe, "rb") as f:
        print("Instalador:", exe, round(os.path.getsize(exe) / 1e6, 1), "MB\nSHA-256:", hashlib.sha256(f.read()).hexdigest())


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("El instalador se construye en Windows.")
    carpeta()
    if "--carpeta" not in sys.argv:
        instalador()
