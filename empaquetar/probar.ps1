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
& "$app\python\ffmpeg.exe" -hide_banner -filters | Select-String rubberband | Out-Host
& "$app\python\deno.exe" --version | Select-Object -First 1
$p = Start-Process (Get-ChildItem "$app\unins*.exe").FullName '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -PassThru -Wait; Start-Sleep 5
if ((Test-Path "$app\python") -or -not (Test-Path "$app\datos\ajustes.json")) { Falla 'la desinstalacion no respeto los datos' }
'Todo bien'
exit 0
