"""Motor en C++ del celular (android/app/src/main/cpp): reemplaza a numba, a sounddevice y a ffmpeg."""
import ctypes as C
import os

import numpy as np

L = C.CDLL(os.environ.get("KARAOKE_MOTOR", "libmotor.so"))
D, F, I = C.POINTER(C.c_double), C.POINTER(C.c_float), C.POINTER(C.c_int64)
d = lambda a: a.ctypes.data_as(D)
f = lambda a: a.ctypes.data_as(F)
for n, *a in (("k_abrir", C.c_int, C.c_char_p), ("k_cerrar",), ("k_voz", D), ("k_mezcla", D), ("k_retardos", C.c_double, C.c_double),
              ("k_cancion", F, F, C.c_int64, C.c_double, C.c_int), ("k_notas", D, C.c_int64), ("k_play", C.c_int), ("k_ir", C.c_double),
              ("k_demo", C.c_int), ("k_aec0",), ("k_grabar", C.c_char_p), ("k_mezclar", C.c_char_p, C.c_char_p, D, C.c_char_p),
              ("k_prueba", D, C.c_int64, F), ("k_probando",), ("k_estado", D, D, C.c_int), ("k_yin", D, C.c_double, D, D),
              ("k_saliencia", D, C.c_int, C.c_int, C.c_double, D), ("k_viterbi", D, C.c_int, C.c_int, C.c_double, I),
              ("k_tono", F, C.c_int64, C.c_double, F), ("k_decodificar", C.c_char_p, C.c_char_p, C.c_char_p, C.c_char_p)):
    getattr(L, n).argtypes = a


def yin(h, thr):
    a, b = C.c_double(), C.c_double()
    h = np.ascontiguousarray(h, np.float64)
    L.k_yin(d(h), thr, C.byref(a), C.byref(b))
    return a.value, b.value


def saliencia(mag, out, hz):
    mag = np.ascontiguousarray(mag, np.float64)
    L.k_saliencia(d(mag), *mag.shape, hz, d(out))


def viterbi(S, jump):
    S = np.ascontiguousarray(S, np.float64)
    p = np.zeros(len(S), np.int64)
    L.k_viterbi(d(S), *S.shape, jump, p.ctypes.data_as(I))
    return p


def tono(x, semis):
    x = np.ascontiguousarray(x, np.float32)
    y = np.zeros_like(x)
    L.k_tono(f(x), len(x), semis, f(y))
    return y


def decodificar(src, dst48, dst16):
    m = C.create_string_buffer(200)
    if not L.k_decodificar(os.fsencode(src), os.fsencode(dst48), os.fsencode(dst16) if dst16 else None, m):
        for x in (dst48, dst16):
            if x and os.path.exists(x):
                os.remove(x)
        raise RuntimeError("No pude leer el audio: " + m.value.decode("utf8", "replace"))
