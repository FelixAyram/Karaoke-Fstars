"""Arma la carpeta lista para usar, el ZIP y el instalador en dist/.   uv run --no-project empaquetar/armar.py [versión]

Necesita uv, y para el instalador Inno Setup 6 (sin él, arma solo la carpeta y el ZIP)."""
import glob
import os
import shutil
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(RAIZ, "dist")
APP = os.path.join(DIST, "Karaoke Fstars")
PYDIR = os.path.join(APP, "python")
PY = os.path.join(PYDIR, "python.exe")
VERSION = (sys.argv[1] if len(sys.argv) > 1 else "0.0.0").lstrip("v")
if VERSION != "0.0.0" and f'VERSION = "{VERSION}"' not in open(os.path.join(RAIZ, "app", "__init__.py"), encoding="utf8").read():
    sys.exit(f"app/__init__.py no dice VERSION = {VERSION}")
FECHA = 1700000000                      # la misma que app/__init__.py


def correr(*c, **k):
    print(">", *c, flush=True)
    subprocess.check_call(c, **k)


shutil.rmtree(APP, ignore_errors=True)
base = os.path.join(DIST, "base")
correr("uv", "python", "install", "3.12", "--install-dir", base, "--no-bin")
origen = os.path.dirname(max(glob.glob(os.path.join(base, "cpython-3.12.*", "python.exe"))))
shutil.copytree(origen, PYDIR, ignore=shutil.ignore_patterns("include", "libs", "tcl", "test", "idlelib", "tkinter", "turtledemo",
                                                          "ensurepip", "pip", "pip-*", "__pycache__", "_tkinter.pyd", "tcl86t.dll", "tk86t.dll", "Scripts"))
correr("uv", "pip", "install", "--python", PY, "--break-system-packages", "--link-mode", "copy", "-r", os.path.join(RAIZ, "requirements.txt"))
shutil.move(os.path.join(PYDIR, "Scripts", "deno.exe"), os.path.join(PYDIR, "deno.exe"))
shutil.rmtree(os.path.join(PYDIR, "Scripts"))

for d in ("app", "web"):
    shutil.copytree(os.path.join(RAIZ, d), os.path.join(APP, d), ignore=shutil.ignore_patterns("__pycache__"))
for f in ("karaoke.py", "instalar.py", "requirements.txt", "LICENCIAS.txt"):
    shutil.copy2(os.path.join(RAIZ, f), APP)
shutil.copy2(os.path.join(RAIZ, "empaquetar", "LEEME.txt"), APP)
for f in glob.glob(os.path.join(APP, "app", "*.py")):
    os.utime(f, (FECHA, FECHA))

correr(os.path.join(os.environ["WINDIR"], "Microsoft.NET", "Framework64", "v4.0.30319", "csc.exe"), "/nologo", "/target:winexe", "/platform:x64",
       "/codepage:65001", "/win32icon:" + os.path.join(RAIZ, "web", "icono.ico"), "/out:" + os.path.join(APP, "Karaoke Fstars.exe"),
       "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", os.path.join(RAIZ, "empaquetar", "lanzador.cs"))

correr(PY, os.path.join(APP, "instalar.py"), "--motor", cwd=APP)      # copia ffmpeg y deja el motor compilado
for f in glob.glob(os.path.join(PYDIR, "Lib", "site-packages", "imageio_ffmpeg", "binaries", "ffmpeg*")):
    os.remove(f)
shutil.rmtree(os.path.join(APP, "datos"), ignore_errors=True)
shutil.rmtree(os.path.join(APP, "grabaciones"), ignore_errors=True)

z = os.path.join(DIST, "Karaoke-Fstars-Portable.zip")
if os.path.exists(z):
    os.remove(z)
correr(os.path.join(os.environ["WINDIR"], "System32", "tar.exe"), "-a", "-cf", z, "-C", DIST, "Karaoke Fstars")
iscc = shutil.which("iscc") or next((f for f in glob.glob(r"C:\Program Files*\Inno Setup 6\ISCC.exe")), None)
if iscc:
    correr(iscc, "/Qp", "/DVersion=" + VERSION, os.path.join(RAIZ, "empaquetar", "instalador.iss"))
elif "CI" in os.environ:
    sys.exit("Falta Inno Setup")
