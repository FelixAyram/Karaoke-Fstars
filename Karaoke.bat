@echo off
setlocal
chcp 65001 >nul
title Karaoke Fstars
cd /d "%~dp0"
if not exist "karaoke.py" goto zip
set "PY=.venv\Scripts\python.exe"
set "UV_PYTHON_INSTALL_DIR=%CD%\.python"
set "UV_CACHE_DIR=%CD%\.uv\cache"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_LINK_MODE=copy"
set "PATH=%CD%\.uv;%PATH%"

if /i "%~1"=="--actualizar" goto actualizar
if not exist ".venv\listo" goto instalar
"%PY%" -c "" >nul 2>nul
if errorlevel 1 goto instalar
"%PY%" karaoke.py %*
goto fin

:instalar
echo.
echo   KARAOKE FSTARS - primera vez
echo   Se descarga lo necesario dentro de esta carpeta (unos 300 MB).
echo   Tarda unos minutos. Las proximas veces abre directo.
echo.
call :uv
if errorlevel 1 goto error
uv run --no-project --python 3.12 instalar.py
if errorlevel 1 goto error
"%PY%" karaoke.py %*
goto fin

:actualizar
call :uv
if errorlevel 1 goto error
uv pip install --python "%PY%" -U "yt-dlp[default]" deno
pause
exit /b

:uv
where uv >nul 2>nul && exit /b 0
set "UVV=0.14.0"
set "UVH=4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
if not exist ".uv" mkdir ".uv"
echo   Bajando el instalador de Python...
curl.exe -fL --retry 3 --progress-bar -o ".uv\uv.zip" "https://github.com/astral-sh/uv/releases/download/%UVV%/uv-x86_64-pc-windows-msvc.zip"
if errorlevel 1 exit /b 1
certutil -hashfile ".uv\uv.zip" SHA256 | findstr /i "%UVH%" >nul
if errorlevel 1 (echo   La descarga llego danada. Proba de nuevo. & del ".uv\uv.zip" & exit /b 1)
tar.exe -xf ".uv\uv.zip" -C ".uv"
if errorlevel 1 exit /b 1
del ".uv\uv.zip"
where uv >nul 2>nul
exit /b %errorlevel%

:zip
echo.
echo   Primero descomprimi el ZIP: clic derecho, "Extraer todo".
echo   Despues abri Karaoke.bat desde la carpeta nueva.
echo.
pause
exit /b 1

:error
echo.
echo   No se pudo terminar la instalacion. Revisa internet y volve a abrir Karaoke.bat:
echo   sigue desde donde quedo.
echo.
pause
exit /b 1

:fin
if errorlevel 1 pause
