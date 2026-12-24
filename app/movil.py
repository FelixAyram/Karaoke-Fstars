"""Puente con Android: lo poco que Python no puede hacer solo. En la PC (pruebas) no hace nada."""
import os
import queue
import sys


def _j():
    from java import jclass
    return jclass("io.github.felixayram.karaoke.Puente")


ANDROID = hasattr(sys, "getandroidapilevel")
ruta = lambda: str(_j().ruta()) if ANDROID else os.environ.get("KARAOKE_RUTA", "parlante")
foco = lambda si: ANDROID and _j().foco(si)
abrir = lambda url: ANDROID and _j().abrir(url)
compartir = lambda f: ANDROID and _j().compartir(f)
guardar = lambda t: str(_j().guardar(t)) if ANDROID else ""
entrar = lambda url: str(_j().entrar(url) or "") if ANDROID else ""      # espera hasta que cierren la ventana
datos_moviles = lambda: ANDROID and bool(_j().datosMoviles())       # conexión que se paga por MB
callada = lambda: ANDROID and bool(_j().callada())                  # ¿Android deja actualizar sin preguntar?
instalar = lambda f, callado: ANDROID and _j().instalar(f, callado)
leer = lambda t: str(_j().leer(t)) if ANDROID else ""
app = None


class Cable:
    """Como multiprocessing.Pipe, pero entre hilos."""
    def __init__(self, a, b):
        self.a, self.b = a, b

    def send(self, m):
        self.a.put(m)

    def recv(self):
        return self.b.get()


def cables():
    a, b = queue.SimpleQueue(), queue.SimpleQueue()
    return Cable(a, b), Cable(b, a)


def iniciar(motor=""):
    """La llama la app al abrirse. Devuelve la dirección de la interfaz."""
    global app
    import asyncio
    import threading
    if app:
        return f"http://127.0.0.1:{app.port}/?k={app.token}"
    from . import HERE, actualizar
    actualizar.usar()
    os.makedirs(os.path.join(HERE, "datos"), exist_ok=True)
    if ANDROID:
        sys.stdout = sys.stderr = open(os.path.join(HERE, "datos", "registro.txt"), "w", encoding="utf8", buffering=1)
    from .servidor import App
    a, loop, listo, mal = App(), asyncio.new_event_loop(), threading.Event(), []

    def run():
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(a.boot(int(os.environ.get("KARAOKE_PUERTO", 0))))
        except BaseException as e:
            mal.append(e)
            listo.set()
            raise
        listo.set()
        loop.run_forever()
    threading.Thread(target=run, daemon=True).start()
    listo.wait()
    if mal:
        raise mal[0]
    app = a
    return iniciar()


def cambio():
    """Enchufaron o sacaron auriculares, o la app volvió a la pantalla: reabre el audio."""
    if app:
        app.fondo = False
        app.eng("reabrir")


def atras():
    """La app dejó de verse: pausa y suelta el micrófono."""
    if app:
        app.fondo = True
        app.eng("dormir")
        app.loop.call_soon_threadsafe(app.loop.call_later, 3, app.actualizar_callada)
