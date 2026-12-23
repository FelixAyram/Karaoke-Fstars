"""Karaoke: abrí este archivo (o Karaoke.bat). Opciones: --navegador, --puerto N"""
import asyncio
import multiprocessing
import os
import shutil
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))


def ensure_env():
    """Si se abre con otro Python, o cambió la versión, prepara el entorno propio y se relanza con él."""
    import instalar
    propio = os.path.normcase(os.path.abspath(sys.executable)) == os.path.normcase(instalar.PY)
    if instalar.al_dia() and (propio or instalar.anda()):
        if propio:
            return
    elif propio:
        if not shutil.which("uv"):
            subprocess.check_call([instalar.PY, "-m", "ensurepip"])
        instalar.instalar()
        return
    else:
        instalar.instalar()
    sys.exit(subprocess.call([instalar.PY, os.path.abspath(__file__), *sys.argv[1:]]))


def main():
    sys.path.insert(0, HERE)
    for s in (sys.stdout, sys.stderr):
        if s:
            s.reconfigure(encoding="utf8", errors="replace")
    from app.servidor import App
    app = App()
    port = int(sys.argv[sys.argv.index("--puerto") + 1]) if "--puerto" in sys.argv else 0
    loop = asyncio.new_event_loop()
    ready = threading.Event()
    fail = []

    def run():
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(app.boot(port))
        except Exception as e:
            fail.append(e)
            ready.set()
            return
        ready.set()
        loop.run_forever()
    threading.Thread(target=run, daemon=True).start()
    ready.wait()
    if fail:
        raise fail[0]
    url = f"http://127.0.0.1:{app.port}/"
    print("Karaoke en", url, flush=True)
    try:
        if "--navegador" in sys.argv:
            threading.Event().wait()
        try:
            import webview
        except ImportError:
            import webbrowser
            webbrowser.open(url)
            threading.Event().wait()

        class Api:
            def full(self):
                win.toggle_fullscreen()
        if os.name == "nt":                         # ícono propio en la barra de tareas
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("fstars.karaoke")
        win = webview.create_window("Karaoke Fstars", url, js_api=Api(), width=1360, height=820, min_size=(960, 640), background_color="#0b1014")
        webview.start(icon=os.path.join(HERE, "web", "icono.ico"))
    except KeyboardInterrupt:
        pass
    finally:
        app.close()
        os._exit(0)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    ensure_env()
    main()
