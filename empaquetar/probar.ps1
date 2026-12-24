# Instala, abre, cierra y desinstala como lo haría una persona, sin Python ni ffmpeg a la vista.
$ErrorActionPreference = 'Stop'
$sal = 'dist\prueba'; New-Item -ItemType Directory -Force $sal | Out-Null
$app = "$env:LOCALAPPDATA\Programs\Karaoke Fstars"
function Falla($t) { Copy-Item "$app\datos\registro.txt" $sal -EA 0; Write-Host "FALLA: $t"; exit 1 }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices;
public class Ven {
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string a, string b);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
}
'@
function Foto($n) { $r = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $b = New-Object Drawing.Bitmap $r.Width, $r.Height; [Drawing.Graphics]::FromImage($b).CopyFromScreen(0, 0, 0, 0, $r.Size); $b.Save((Join-Path (Resolve-Path $sal) "$n.png")) }
$p = Start-Process dist\Karaoke-Fstars-Instalador.exe '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS="escritorio"' -PassThru -Wait
if ($p.ExitCode -or -not (Test-Path "$app\Karaoke Fstars.exe")) { Falla "instalador $($p.ExitCode)" }
if (-not (Test-Path "$([Environment]::GetFolderPath('Desktop'))\Karaoke Fstars.lnk")) { Falla 'sin acceso directo' }
$pyc = (Get-Command python).Source
$env:PATH = "$env:WINDIR\System32;$env:WINDIR"
$antes = @(Get-ChildItem "$app\app\__pycache__\*.nbc").Count
$t = [Diagnostics.Stopwatch]::StartNew(); $p = Start-Process "$app\Karaoke Fstars.exe" -PassThru
do { Start-Sleep -Milliseconds 200; $h = [Ven]::FindWindow([NullString]::Value, 'Karaoke Fstars') } while ($h -eq 0 -and $t.Elapsed.TotalSeconds -lt 120 -and -not $p.HasExited)
if ($h -eq 0) { Foto 'falla'; Falla 'no aparecio la ventana' }
"Ventana en {0:n1} s" -f $t.Elapsed.TotalSeconds
Start-Sleep 12; Foto 'abierta'
$u = (Select-String -Path "$app\datos\registro.txt" -Pattern 'http://127\S+').Matches[0].Value
if ((Invoke-WebRequest $u -UseBasicParsing).StatusCode -ne 200) { Falla 'no responde' }
Get-Content "$app\datos\registro.txt"
$dll = Get-Process pythonw | ForEach-Object Modules | Where-Object ModuleName -eq 'msvcp140.dll' | ForEach-Object FileName | Sort-Object -Unique
if ("$dll" -notlike "$app*") { Falla "msvcp140 no es la incluida: $dll" }
$despues = @(Get-ChildItem "$app\app\__pycache__\*.nbc").Count
"Motor compilado: $antes archivos, despues $despues"; if ($antes -lt 10 -or $despues -ne $antes) { Falla 'el motor se volvio a compilar' }
[void][Ven]::PostMessage($h, 16, 0, 0); if (-not $p.WaitForExit(20000)) { Falla 'no cerro' }
Start-Sleep 2; if (Get-Process pythonw -EA 0) { Falla 'quedaron procesos' }

# --- se actualiza sola: una "versión 9.9.9" servida desde esta máquina (es el mismo instalador)
function Ventana($seg) { $t = [Diagnostics.Stopwatch]::StartNew(); do { Start-Sleep -Milliseconds 300; $h = [Ven]::FindWindow([NullString]::Value, 'Karaoke Fstars') } while ($h -eq 0 -and $t.Elapsed.TotalSeconds -lt $seg); $h }
function Hasta($seg, $que, $si) { $t = [Diagnostics.Stopwatch]::StartNew(); while (-not (& $si)) { if ($t.Elapsed.TotalSeconds -gt $seg) { Foto 'falla'; Falla $que }; Start-Sleep -Milliseconds 400 }; "$que en {0:n0} s" -f $t.Elapsed.TotalSeconds | Out-Host }
$ins = Get-Item dist\Karaoke-Fstars-Instalador.exe
@{tag_name = 'v9.9.9'; assets = @(@{name = 'Karaoke-Fstars-Instalador.exe'; size = $ins.Length; digest = 'sha256:' + (Get-FileHash $ins).Hash.ToLower(); browser_download_url = 'http://127.0.0.1:8123/Karaoke-Fstars-Instalador.exe'})} | ConvertTo-Json -Depth 5 | Set-Content dist\nueva.json -Encoding ascii
$srv = Start-Process $pyc '-m http.server 8123 --bind 127.0.0.1 --directory dist' -PassThru -WindowStyle Hidden
Start-Sleep 2
$env:KARAOKE_NUEVA = 'http://127.0.0.1:8123/nueva.json'
$reg = "$app\datos\registro.txt"
$lista = { (Test-Path $reg) -and (Select-String -Path $reg -Pattern 'actualizaci.n lista' -Quiet) }
$libre = { -not (Get-Process pythonw, 'Karaoke Fstars', '9.9.9', '9.9.9.tmp' -EA 0) }
Set-Content "$app\app\viejo.txt" x; Set-Content "$app\datos\mio.txt" x; Remove-Item $reg
$p = Start-Process "$app\Karaoke Fstars.exe" -PassThru; $h = Ventana 60; Hasta 90 'bajada' $lista
if (-not (Test-Path "$app\app\viejo.txt")) { Falla 'instalo con la app abierta' }
Start-Sleep 2; Foto 'actualizacion'
[void][Ven]::PostMessage($h, 16, 0, 0); Hasta 180 'instalada al cerrar' { -not (Test-Path "$app\app\viejo.txt") }; Start-Sleep 3; Hasta 180 'instalador terminado' $libre
if (-not (Test-Path "$app\datos\mio.txt") -or -not (Test-Path "$app\python\pythonw.exe")) { Falla 'la actualizacion dejo algo mal' }
# el botón «Actualizar»: instala ya y vuelve a abrir
Set-Content "$app\app\viejo.txt" x; Remove-Item $reg
$p = Start-Process "$app\Karaoke Fstars.exe" -PassThru; $h = Ventana 60; Hasta 90 'bajada otra vez' $lista
$u = (Select-String -Path $reg -Pattern 'http://127\S+').Matches[0].Value
Set-Content dist\boton.py -Encoding ascii @"
import asyncio, re, sys, aiohttp
async def f():
    async with aiohttp.ClientSession() as s:
        u = sys.argv[1]
        k = re.search(r'data-k="([^"]+)"', await (await s.get(u)).text())[1]
        async with s.ws_connect(u + 'ws?k=' + k) as w:
            await w.receive()
            await w.send_json(dict(c='nueva'))
            await asyncio.sleep(1)
asyncio.run(f())
"@
& "$app\python\python.exe" dist\boton.py $u
Hasta 180 'instalada con el boton' { -not (Test-Path "$app\app\viejo.txt") }
$h = Ventana 180; if ($h -eq 0) { Foto 'falla'; Falla 'no se volvio a abrir' }
Hasta 60 'instalador cerrado' { -not (Get-Process '9.9.9', '9.9.9.tmp' -EA 0) }
Start-Sleep 8; Foto 'reabierta'; Get-Content $reg
[void][Ven]::PostMessage($h, 16, 0, 0); Start-Sleep 5; Hasta 60 'cerrada' $libre
if (@(Get-ChildItem "$app\unins*.exe").Count -ne 1) { Falla 'desinstalador duplicado' }
# versión portable: se actualiza en su carpeta y no se anota en Windows
$por = "$env:TEMP\prueba portable"; New-Item -ItemType Directory -Force $por | Out-Null; tar -xf dist\Karaoke-Fstars-Portable.zip -C $por
$por = "$por\Karaoke Fstars"; Set-Content "$por\app\viejo.txt" x; $reg = "$por\datos\registro.txt"
$p = Start-Process "$por\Karaoke Fstars.exe" -PassThru; $h = Ventana 60; Hasta 90 'bajada portable' $lista
[void][Ven]::PostMessage($h, 16, 0, 0); Hasta 180 'portable actualizada' { -not (Test-Path "$por\app\viejo.txt") }; Start-Sleep 3; Hasta 180 'instalador terminado' $libre
if ((Test-Path "$por\unins*.exe") -or -not (Test-Path "$por\python\pythonw.exe")) { Falla 'portable mal actualizada' }
Remove-Item Env:KARAOKE_NUEVA; Stop-Process $srv

& "$app\python\ffmpeg.exe" -hide_banner -filters | Select-String rubberband | Out-Host
& "$app\python\deno.exe" --version | Select-Object -First 1
$p = Start-Process (Get-ChildItem "$app\unins*.exe").FullName '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -PassThru -Wait; Start-Sleep 5
if ((Test-Path "$app\python") -or -not (Test-Path "$app\datos\ajustes.json")) { Falla 'la desinstalacion no respeto los datos' }
'Todo bien'
exit 0
