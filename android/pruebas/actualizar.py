"""La app se actualiza sola en el emulador: una «versión 9.9.9» servida desde la PC (es el mismo APK)."""
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import aiohttp

PK, OUT = "io.github.felixayram.karaoke", sys.argv[1]
APK = open("karaoke.apk", "rb").read()


class Srv(SimpleHTTPRequestHandler):
    def do_GET(self):
        b = APK if self.path == "/karaoke.apk" else json.dumps(dict(tag_name="v9.9.9", assets=[dict(
            name="Karaoke-Fstars.apk", size=len(APK), digest="sha256:" + hashlib.sha256(APK).hexdigest(), browser_download_url="http://10.0.2.2:8123/karaoke.apk")])).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


def sh(c):
    return subprocess.run(["adb", "shell", c], capture_output=True, text=True).stdout


def instalada():
    d = sh(f"dumpsys package {PK}")
    return (re.search(r"lastUpdateTime=(.*)", d) or [0, ""])[1].strip(), (re.search(r"installerPackageName=(\S+)", d) or [0, "nadie"])[1]


def otra(x):
    return instalada()[0] not in ("", x[0])


def hasta(f, t, que):
    t0 = time.time()
    while time.time() - t0 < t:
        x = f()
        if x:
            print(que, "en %.0f s" % (time.time() - t0), flush=True)
            return x
        time.sleep(1)
    os.system(f"adb exec-out screencap -p > {OUT}/real_falla_act.png")
    print(sh("logcat -d -s Karaoke PackageInstaller PackageManager | tail -30"))
    sys.exit("NO LLEGO: " + que)


def abrir():
    sh(f"am force-stop {PK}; logcat -c")
    sh(f"am start -W -n {PK}/.Principal")
    hasta(lambda: "LISTO" in sh("logcat -d -s Karaoke"), 90, "abierta")
    hasta(lambda: "lista: 9.9.9" in sh(f"cat /data/data/{PK}/files/karaoke/datos/registro.txt"), 90, "actualización bajada")
    time.sleep(2)


async def tocar():
    pid = sh(f"pidof {PK}").strip()
    os.system(f"adb forward tcp:9223 localabstract:webview_devtools_remote_{pid}")
    async with aiohttp.ClientSession() as s:
        async with s.get("http://127.0.0.1:9223/json") as r:
            pg = [t for t in json.loads(await r.text()) if t["type"] == "page"][0]
        async with s.ws_connect(pg["webSocketDebuggerUrl"], max_msg_size=0) as w:
            await w.send_json(dict(id=1, method="Runtime.evaluate", params=dict(expression="var b=$('#cal .go'),x=$('#cal h2')&&$('#cal h2').textContent;/nueva/.test(x)?b.click():$('#nueva').click();x", returnByValue=True)))
            print("aviso:", json.loads((await w.receive()).data)["result"]["result"].get("value"), flush=True)


def confirmar():
    x = sh("uiautomator dump /sdcard/u.xml >/dev/null; cat /sdcard/u.xml")
    m = re.search(r'text="(?i:Update|Install|Actualizar|Instalar)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', x)
    if m:
        a, b, c, d = map(int, m.groups())
        os.system(f"adb exec-out screencap -p > {OUT}/real_confirmar.png")
        sh(f"input tap {(a + c) // 2} {(b + d) // 2}")
    return bool(m)


threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 8123), Srv).serve_forever, daemon=True).start()
API = int(sh("getprop ro.build.version.sdk"))
sh("svc data disable; setprop debug.karaoke.nueva http://10.0.2.2:8123/nueva.json")
sh(f"appops set {PK} REQUEST_INSTALL_PACKAGES allow")
a = instalada()
print("antes", a, flush=True)
abrir()
os.system(f"adb exec-out screencap -p > {OUT}/real_actualizar.png")
asyncio.run(tocar())
# Desde Android 12 una app se puede actualizar a sí misma sin confirmar; antes, el sistema siempre pregunta
pidio = hasta(lambda: "directo" if otra(a) else confirmar() and "confirmando", 60, "respuesta de Android")
print("primera vez:", pidio, flush=True)
if API < 31 and pidio == "directo":
    sys.exit("Android viejo no pidió confirmar")
hasta(lambda: otra(a), 90, "actualizada con el botón")
b = instalada()
print("ahora", b, flush=True)
if b[1] != PK:
    sys.exit("la app no quedó como su propia instaladora")
time.sleep(35)                                   # Android no deja dos actualizaciones calladas seguidas
abrir()
sh("input keyevent HOME")
if API >= 31:
    hasta(lambda: otra(b), 60, "actualizada sola, sin preguntar")
else:
    time.sleep(20)
    if otra(b) or confirmar():
        sys.exit("intentó instalar sin que nadie lo pida")
    print("espera a que toquen el botón", flush=True)
sh("setprop debug.karaoke.nueva ''")
print("ACTUALIZACION: TODO BIEN", flush=True)
