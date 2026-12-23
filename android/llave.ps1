# Crea la firma del APK (una sola vez) y la deja copiada para pegarla en GitHub.
# Todas las versiones tienen que llevar la misma firma: si se pierde, hay que desinstalar la app para actualizar.
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:USERPROFILE 'Karaoke-Fstars-firma'
$p12 = Join-Path $dir 'llave.p12'; $txt = Join-Path $dir 'clave.txt'
if (-not (Test-Path $p12)) {
    $kt = Get-ChildItem "$env:ProgramFiles\Java\*\bin\keytool.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
    if (-not $kt) { $kt = (Get-Command keytool).Source }
    New-Item -ItemType Directory -Force $dir | Out-Null
    $b = New-Object byte[] 24; $r = [Security.Cryptography.RandomNumberGenerator]::Create(); $r.GetBytes($b)
    $env:KCLAVE = -join ($b | ForEach-Object { $_.ToString('x2') })
    [IO.File]::WriteAllText($txt, $env:KCLAVE)
    $ErrorActionPreference = 'Continue'
    & $kt -genkeypair -keystore $p12 -storetype PKCS12 -storepass:env KCLAVE -alias karaoke -keyalg RSA -keysize 3072 -validity 20000 -dname 'CN=Karaoke Fstars'
    $env:KCLAVE = $null
    if ($LASTEXITCODE -or -not (Test-Path $p12)) { throw 'keytool no pudo crear la llave' }
}
$s = [IO.File]::ReadAllText($txt).Trim() + ':' + [Convert]::ToBase64String([IO.File]::ReadAllBytes($p12))
if ($args -contains '-NoCopiar') { Write-Host "Llave lista ($($s.Length) caracteres)"; exit }
Set-Clipboard $s
Start-Process 'https://github.com/FelixAyram/Karaoke-Fstars/settings/secrets/actions/new'
Write-Host "Copiado. En la pagina que se abrio: Name = LLAVE_ANDROID, Secret = Ctrl+V, y Add secret."
Write-Host "Guarda una copia de la carpeta $dir y no la compartas."
