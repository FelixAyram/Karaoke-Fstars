"""Preparación previa a cargar el motor: vale para el proceso principal y para el de audio."""
import ctypes
import glob
import os
import sys

VERSION = "1.3.0"
MOVIL = hasattr(sys, "getandroidapilevel") or bool(os.environ.get("KARAOKE_MOVIL"))     # Android
HERE = os.environ["KARAOKE_DIR"] if MOVIL else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMPAQUETADO = os.path.normcase(os.path.dirname(os.path.abspath(sys.executable))) == os.path.normcase(os.path.join(HERE, "python"))
FECHA = 1700000000              # fecha fija de los .py: con otra, el motor ya compilado no se reconoce

if MOVIL:                       # numba no existe en Android: lo pesado está en C++ (nativo.py)
    import types
    _n = types.ModuleType("numba")
    _n.njit = lambda *a, **k: (lambda f: f)
    sys.modules["numba"] = _n
elif sys.platform == "win32":
    # numba necesita msvcp140.dll y Windows no la trae de fábrica: va una copia junto a Python
    _dll = os.path.join(os.path.dirname(sys.executable), "msvcp140.dll")
    if os.path.exists(_dll):
        ctypes.WinDLL(_dll)
    if EMPAQUETADO:
        if ctypes.windll.kernel32.IsProcessorFeaturePresent(40):        # AVX2: sirve el motor ya compilado
            os.environ["NUMBA_CPU_NAME"] = "x86-64-v3"
            os.environ["NUMBA_CPU_FEATURES"] = "+avx,+avx2,+bmi,+bmi2,+f16c,+fma,+lzcnt,+movbe,+popcnt"
        for _f in glob.glob(os.path.join(HERE, "app", "*.py")):
            if os.stat(_f).st_mtime != FECHA:
                os.utime(_f, (FECHA, FECHA))
