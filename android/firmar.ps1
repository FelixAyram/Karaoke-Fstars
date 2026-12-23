# Firma en esta PC el APK que armó GitHub y sube el resultado. La llave nunca sale de la PC.
# Todas las versiones tienen que llevar la misma firma: guardá una copia de la carpeta Karaoke-Fstars-firma.
$dir = Join-Path $env:USERPROFILE 'Karaoke-Fstars-firma'
$p12 = Join-Path $dir 'llave.p12'; $txt = Join-Path $dir 'clave.txt'
$java = Get-ChildItem "$env:ProgramFiles\Java\*\bin\java.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if (-not $java) { $java = (Get-Command java -ErrorAction Stop).Source }
$raiz = Split-Path $PSScriptRoot -Parent; $firma = Join-Path $PSScriptRoot 'firma.txt'
function Falla($t) { Write-Host "FALLA: $t"; exit 1 }
if (-not (Test-Path $p12)) {
    if (Test-Path $firma) { Falla "falta la llave en $dir. Recuperá la copia: con otra, las actualizaciones no se instalan" }
    New-Item -ItemType Directory -Force $dir | Out-Null
    $b = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    [IO.File]::WriteAllText($txt, (-join ($b | ForEach-Object { $_.ToString('x2') })))
    & (Join-Path (Split-Path $java) 'keytool.exe') -genkeypair -keystore $p12 -storetype PKCS12 -storepass:file $txt -alias karaoke -keyalg RSA -keysize 3072 -validity 20000 -dname 'CN=Karaoke Fstars'
    if ($LASTEXITCODE) { Falla 'keytool' }
}
$t = Join-Path $env:TEMP ('firma-' + [guid]::NewGuid().ToString('n')); git init -q $t
$url = git -C $raiz remote get-url origin
git -C $t fetch -q --depth 1 $url apk-sin-firmar; if ($LASTEXITCODE) { Falla 'no hay APK para firmar' }
git -C $t checkout -q -b apk-firmado FETCH_HEAD
& $java -jar "$t\apksigner.jar" sign --ks $p12 --ks-pass "file:$txt" --ks-key-alias karaoke "$t\karaoke.apk"; if ($LASTEXITCODE) { Falla 'apksigner' }
$c = & $java -jar "$t\apksigner.jar" verify --print-certs "$t\karaoke.apk"; if ($LASTEXITCODE) { Falla 'verificar' }
$h = ([regex]'certificate SHA-256 digest: ([0-9a-f]{64})').Match("$c").Groups[1].Value
if ((Test-Path $firma) -and [IO.File]::ReadAllText($firma).Trim() -ne $h) { Falla 'la llave no es la de siempre' }
[IO.File]::WriteAllText($firma, "$h`n")
git -C $t rm -q --cached apksigner.jar; git -C $t add karaoke.apk commit.txt
git -C $t -c "user.name=$(git -C $raiz config user.name)" -c "user.email=$(git -C $raiz log -1 --format=%ae)" commit -q --amend --reset-author -m 'APK firmado'
if ($args -contains '-NoSubir') { Write-Host "Firmado: $t"; exit 0 }
git -C $t push -q -f $url apk-firmado; if ($LASTEXITCODE) { Falla 'subir' }
Write-Host "Listo, firma $h, código $([IO.File]::ReadAllText("$t\commit.txt"))"
