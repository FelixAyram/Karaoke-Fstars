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


def aviso(texto, tipo=0x10):
    import ctypes
    return ctypes.windll.user32.MessageBoxW(None, texto, "Karaoke Fstars", tipo | 0x40000)


def webview2():
    """La ventana usa WebView2: viene con Windows 11 y casi todos los Windows 10. Si falta, ofrece bajarlo."""
    import winreg
    k = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for raiz, ruta in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + k), (winreg.HKEY_CURRENT_USER, "Software\\" + k)):
        try:
            with winreg.OpenKey(raiz, ruta) as h:
                if winreg.QueryValueEx(h, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    if aviso("Falta un componente gratuito de Microsoft (WebView2) para mostrar la ventana.\n\n¿Lo bajamos? Instalalo y volvé a abrir el karaoke.", 0x34) == 6:
        import webbrowser
        webbrowser.open("https://go.microsoft.com/fwlink/p/?LinkId=2124703")
    return False


def main():
    sys.path.insert(0, HERE)
    if sys.stdout is None:                          # sin consola (.exe): lo que pase queda anotado
        os.makedirs(os.path.join(HERE, "datos"), exist_ok=True)
        sys.stdout = sys.stderr = open(os.path.join(HERE, "datos", "registro.txt"), "w", encoding="utf8", buffering=1)
    if os.name == "nt" and "--navegador" not in sys.argv and not webview2():
        return
    from app import actualizar
    actualizar.usar()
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

        def entrar(pagina):
            """Página de Google en su propia ventana. Devuelve las cookies de YouTube, o "" si la cerraron."""
            import time
            from email.utils import parsedate_to_datetime
            from urllib.parse import urlparse
            from app import cuenta
            w = webview.create_window("Iniciar sesión en YouTube", pagina, width=520, height=760, on_top=False)
            cerrada = threading.Event()
            w.events.closed += cerrada.set
            while not cerrada.wait(1):
                try:
                    if urlparse(w.get_current_url() or "").hostname != "www.youtube.com":
                        continue
                    cs = []
                    for c in w.get_cookies() or []:
                        for n, x in c.items():
                            try:
                                t = parsedate_to_datetime(x["expires"]).timestamp()
                            except (TypeError, ValueError):
                                t = 0
                            cs.append((n, x.value, x["domain"], x["path"], bool(x["secure"]), t if t > time.time() else 0))
                    txt = cuenta.netscape(cs)
                    if cuenta.sirve(txt):
                        w.clear_cookies()                # quedan solo en la app: YouTube no las renueva por otro lado
                        w.destroy()
                        return txt
                except Exception:
                    if not cerrada.is_set():
                        import traceback
                        traceback.print_exc()
            return ""
        app.entrar = entrar
        app.salir = win.destroy
        webview.start(icon=os.path.join(HERE, "web", "icono.ico"))
    except KeyboardInterrupt:
        pass
    finally:
        app.close()
        app.al_cerrar()
        os._exit(0)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        if not os.path.exists(os.path.join(HERE, "python", "python.exe")):      # el paquete .exe ya viene completo
            ensure_env()
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        if os.name == "nt" and os.path.basename(sys.executable).lower() == "pythonw.exe":
            aviso("No se pudo abrir el karaoke.\n\n" + traceback.format_exc()[-700:])
        sys.exit(1)
