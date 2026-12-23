"""Prepara todo dentro de la carpeta: entorno, ffmpeg, acceso directo con ícono y motor compilado."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WIN = os.name == "nt"
VENV = os.path.join(HERE, ".venv")
PY = os.path.join(VENV, "Scripts" if WIN else "bin", "python.exe" if WIN else "python")
MARCA = os.path.join(VENV, "listo")
REQ = os.path.join(HERE, "requirements.txt")


VERSION = 2          # subirla obliga a repasar la instalación


def requisitos():
    return open(REQ, encoding="utf8").read() + f"# {VERSION}\n"


def al_dia():
    """¿El entorno está completo y corresponde a esta versión?"""
    try:
        return open(MARCA, encoding="utf8").read() == requisitos()
    except OSError:
        return False


def anda():
    try:
        return subprocess.run([PY, "-c", ""], capture_output=True).returncode == 0
    except OSError:
        return False


def instalar():
    uv = shutil.which("uv")
    print("  1/3  Preparando Python…", flush=True)
    if not anda():                                  # no existe, o la carpeta cambió de lugar
        if os.path.isdir(VENV):
            shutil.rmtree(VENV)
        subprocess.check_call([uv, "venv", "-q", "--python", "3.12", VENV] if uv else [sys.executable, "-m", "venv", VENV])
    print("  2/3  Bajando las piezas (sonido, video, ffmpeg)…", flush=True)
    subprocess.check_call([uv, "pip", "install", "--python", PY, "-r", REQ] if uv else [PY, "-m", "pip", "install", "-r", REQ])
    print("  3/3  Preparando el motor de sonido (1 o 2 minutos)…", flush=True)
    subprocess.check_call([PY, os.path.abspath(__file__), "--motor"])
    if WIN:
        acceso()
    with open(MARCA, "w", encoding="utf8") as f:
        f.write(requisitos())
    shutil.rmtree(os.path.join(HERE, ".uv", "cache"), ignore_errors=True)
    print("  Listo.", flush=True)


def motor():
    """Copia ffmpeg al entorno y compila el análisis, para que la primera canción no espere."""
    sys.path.insert(0, HERE)
    import imageio_ffmpeg
    f = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe" if WIN else "ffmpeg")
    if not os.path.exists(f):
        shutil.copy2(imageio_ffmpeg.get_ffmpeg_exe(), f)
    if WIN:                                         # numba la pide y no viene con Windows: llvmlite trae una
        import glob
        import sysconfig
        d = glob.glob(os.path.join(sysconfig.get_paths()["purelib"], "llvmlite.libs", "msvcp140*.dll"))
        shutil.copy2(d[0], os.path.join(os.path.dirname(sys.executable), "msvcp140.dll"))
    import types
    import numpy as np
    from app import analysis, calibrar, engine, servidor
    del calibrar, servidor
    x = np.random.default_rng(0).normal(0, .05, (16000 * 12, 2)).astype(np.float32)
    analysis.melody(x, [(2, 4), (5, 7)])
    analysis.melody(x, None)
    pipe = types.SimpleNamespace(send=lambda m: None)
    engine.Engine(pipe).warm()


def acceso():
    """Un .bat no puede tener ícono: crea un acceso directo que sí, en la carpeta y en el escritorio."""
    ps = r"""
$w = New-Object -ComObject WScript.Shell
foreach ($d in $env:KF_DIR, [Environment]::GetFolderPath('Desktop')) {
  if (-not $d) { continue }
  $s = $w.CreateShortcut((Join-Path $d 'Karaoke Fstars.lnk'))
  $s.TargetPath = Join-Path $env:KF_DIR 'Karaoke.bat'
  $s.WorkingDirectory = $env:KF_DIR
  $s.IconLocation = (Join-Path $env:KF_DIR 'web\icono.ico') + ',0'
  $s.WindowStyle = 7
  $s.Description = 'Karaoke Fstars'
  $s.Save()
}"""
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "KF_DIR": HERE}, timeout=60, check=True)
    except Exception as e:
        print("  (No pude crear el acceso directo:", e, ")")


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        if s:
            s.reconfigure(encoding="utf8", errors="replace")
    if "--motor" in sys.argv:
        motor()
    else:
        try:
            instalar()
        except (subprocess.CalledProcessError, OSError) as e:
            sys.exit(f"  Error: {e}")
