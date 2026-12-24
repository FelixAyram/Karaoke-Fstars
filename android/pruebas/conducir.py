"""Maneja la interfaz por el protocolo de Chrome. Sirve para la PC y para el emulador (WebView). conducir.py <puerto cdp> <carpeta> [url]"""
import asyncio
import base64
import json
import os
import sys
import time

import aiohttp

PU, OUT = sys.argv[1], sys.argv[2]
URL = sys.argv[3] if len(sys.argv) > 3 else None
YT = os.environ.get("YT", "1") == "1"


async def main():
    async with aiohttp.ClientSession() as s:
        pg = []
        for _ in range(60):
            try:
                async with s.get(f"http://127.0.0.1:{PU}/json") as r:
                    pg = [t for t in json.loads(await r.text()) if t["type"] == "page"]
                if pg:
                    break
            except aiohttp.ClientError:
                pass
            await asyncio.sleep(1)
        async with s.ws_connect(pg[0]["webSocketDebuggerUrl"], max_msg_size=0) as w:
            n = 0

            async def c(m, **p):
                nonlocal n
                n += 1
                k = n
                await w.send_json(dict(id=k, method=m, params=p))
                while True:
                    r = json.loads((await w.receive()).data)
                    if r.get("id") == k:
                        return r.get("result") or r

            async def js(e):
                r = await c("Runtime.evaluate", expression=e, awaitPromise=True, returnByValue=True)
                if "exceptionDetails" in r:
                    print("JS", e[:70], r["exceptionDetails"].get("exception", {}).get("description"), flush=True)
                    return None
                return r["result"].get("value")

            async def foto(f):
                r = await c("Page.captureScreenshot", format="jpeg", quality=80)
                open(os.path.join(OUT, f + ".jpg"), "wb").write(base64.b64decode(r["data"]))
                if not URL:                                     # lo que de verdad se ve en la pantalla
                    os.system(f"adb exec-out screencap -p > {OUT}/real_{f}.png")

            async def hasta(e, t=40):
                t0 = time.time()
                while time.time() - t0 < t:
                    if await js(e):
                        return round(time.time() - t0, 1)
                    await asyncio.sleep(.25)
                print("NO LLEGO", e, "|", await js("$('#prep ul').innerText + ' / ' + $('#toast').innerText"), flush=True)

            async def tam(a, b):
                if not URL:
                    os.system(f"adb shell settings put system accelerometer_rotation 0; adb shell settings put system user_rotation {int(a > b)}")
                    await asyncio.sleep(2)
                if URL:
                    await c("Emulation.setDeviceMetricsOverride", width=a, height=b, deviceScaleFactor=2, mobile=True)
                await asyncio.sleep(.4)

            def di(*a):
                print(*a, flush=True)
            await js("window.ERR=[];addEventListener('error',e=>ERR.push(e.message+' '+e.lineno));1")
            await tam(393, 830)
            if URL:
                await c("Page.navigate", url=URL); await asyncio.sleep(1.5)
            if not await js("new Promise(r=>{const t=Date.now(),f=()=>{let k=false;try{k=!!S&&!!dev}catch(e){}k||Date.now()-t>60000?r(k):setTimeout(f,200)};f()})"):
                await foto('error')
                sys.exit('LA INTERFAZ NO CARGO: ' + str(await js('location.href+document.body.innerText.slice(0,300)')))
            await asyncio.sleep(1)
            await foto("bienvenida")
            await js("$('#cal')?.remove();1")
            await foto("inicio")
            di("ruta:", await js("dev.ruta+' | '+dev.suena+' | '+S.mode+' | mic '+dev.used[0]"))
            it = await js("api('search',{q:'arroz con leche'}).then(d=>JSON.stringify([d.charts.filter(c=>c.src==='local'),d.videos.length]))")
            di("busqueda:", it)
            if it and json.loads(it)[0]:
                await js("startChart(%s[0][0]);1" % it)
                di("local lista en", await hasta("view==='sing'", 90))
                await hasta("now()>15.6", 40)
                await foto("cantando")
                di("carga, cortes, retardo, puntos:", await js("new Promise(r=>{const o=H.t;H.t=m=>{H.t=o;o(m);r(JSON.stringify([m.load,m.xr,m.lat,m.sc]))}})"))
                await tam(830, 393)
                await foto("cantando_h")
                for k in range(3):
                    os.system(f"adb exec-out screencap -p > {OUT}/real_serie{k}.png") if not URL else None
                    await asyncio.sleep(.5)
                di("lienzo:", await js("""(()=>{const d=g.getImageData(0,0,cv.width,cv.height).data;let n=0;for(let i=3;i<d.length;i+=4)n+=d[i]>0;
                    const r=cv.getBoundingClientRect(),v=$('#vid');return [cv.width,cv.height,r.width,r.height,Math.round(n/d.length*400)+'% pintado',devicePixelRatio,innerWidth,innerHeight,'video '+v.readyState+' '+v.className,'errores '+JSON.stringify(window.ERR)]})()"""))
                await tam(393, 830)
                await js("$('#bMix').click();1")
                await asyncio.sleep(.5)
                await foto("controles")
                await js("atras();1")
                await js("pausar();1")
                await asyncio.sleep(.6)
                await foto("pausa")
                a = await js("now()")
                await asyncio.sleep(1)
                di("pausa quieta:", abs((await js("now()")) - a) < .01, a, await js("[now(),on,P]"))
                await js("$('#pause .go').click();1")
                await js("send({c:'key',k:2});1")
                di("tono cambiado en", await hasta("song.key===2", 40))
                if await hasta("!$('#res').hidden", 70) is not None:
                    await asyncio.sleep(2.5)
                    await foto("resultados")
                    di("resultado:", (await js("$('#res').innerText"))[:330].replace("\n", " | "))
                    di("escucha:", await js("(async()=>{const a=$('#res audio');if(!a)return 'NO HAY GRABACION';a.muted=true;await a.play();await new Promise(r=>setTimeout(r,1500));const x=a.duration+' '+a.currentTime;a.pause();return x})()"))
                await js("quit();1")
                await asyncio.sleep(.5)
                await js("startChart(%s[0][0]);1" % it)             # con todo ya precargado
                di("segunda vez lista en", await hasta("view==='sing'", 90))
                await js("quit();1")
                await asyncio.sleep(.5)
            for t in ("ranking", "grabaciones", "perfiles", "ajustes"):
                await js(f"document.querySelector('[data-t={t}]').click();1")
                await asyncio.sleep(.9)
                await foto(t)
                di(t, "sobra a lo ancho:", await js("Math.round(Math.max(...$$('#home section.on *').map(e=>e.getBoundingClientRect().right))-innerWidth)"))
            for t in ("son", "jue", "fue", "yt"):
                await js(f"stab='{t}';settings();1")
                await asyncio.sleep(.3)
                await foto("aj_" + t)
            await js("while(atras());1")
            di("calibración:", await js("new Promise(r=>{const o=H.cal;H.cal=m=>{H.cal=o;r(JSON.stringify([m.ok,m.msg,m.nota,m.avisos]))};send({c:'cal',m:0,full:true});setTimeout(()=>r('NO RESPONDE'),25000)})"))
            if YT:
                q = os.environ.get("TEMA", "soda stereo de musica ligera")
                await js(f"$('#q').value='{q}';search();1")
                await hasta("$$('#results .card').length>3", 30)
                await foto("busqueda")
                await js("$$('#results .wrap .card')[0].click();1")
                await asyncio.sleep(3)
                await foto("preparando")
                t = await hasta("view==='sing'||$('#prep').hidden", 150)
                di("youtube:", t, await js("view+' | '+$('#toast').innerText+' | '+($('#cal h2')||{}).textContent+' | '+(song&&song.src)"))
                await foto("aviso")
                await js("$('#cal')?.remove();1")
                if await js("view==='sing'"):
                    await js("seek(song.lines[2].s-1);1")
                    await asyncio.sleep(5)
                    await foto("youtube")
                    di("video:", await js("$('#vid').readyState+' '+$('#vid').currentTime+' vs '+now()"))
                    await js("quit();1")
                await js("$('#q').value='fito paez';search();1")
                await hasta("$$('#results .card').length>5", 30)
                k = await js("$$('#results .card').length")
                await js("$('#home').scrollTop=1e9;1")
                di("más al bajar:", await hasta(f"$$('#results .card').length>{k}", 20), k, await js("$$('#results .card').length"))
            await js("while(atras());1")
            await js("[...document.querySelectorAll('.cant button')].pop()?.click();document.querySelector('[data-t=perfiles]').click();1")
            await hasta("!!$('#pnom')", 10)
            for ic in "🦊🌵":
                await js("[...$$('.icos button')].find(b=>b.textContent=='%s').click();1" % ic)
                await asyncio.sleep(.6)
            di("perfil:", await js("S.profiles[0].icon==='🌵'"))
            if not URL:                                          # la página de Google abre en su ventana y se puede cancelar
                await js("send({c:'yt'});1")
                u = ""
                for _ in range(30):
                    await asyncio.sleep(1)
                    async with s.get(f"http://127.0.0.1:{PU}/json") as r:
                        u = next((t["url"] for t in json.loads(await r.text()) if "accounts.google.com" in t["url"]), "")
                    if u:
                        break
                await asyncio.sleep(5)
                os.system(f"adb exec-out screencap -p > {OUT}/real_google.png")
                os.system("adb shell input keyevent BACK")
                await asyncio.sleep(2)
                di("google:", "ABRE" if u else "NO ABRE", "| al cancelar:", await js("$('#toast').innerText"))


asyncio.run(main())
