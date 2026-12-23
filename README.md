<p align="center"><img src="web/icono.png" width="128" alt=""></p>

# Karaoke Fstars

Karaoke para Windows con cualquier canción de YouTube: letra sincronizada, video de fondo, puntaje según tu afinación y dos micrófonos.

![Dos personas cantando a la vez, con las notas y la letra](fotos/cantando.jpg)

## Descargar

### [⬇ Descargar el instalador para Windows](https://github.com/FelixAyram/Karaoke-Fstars/releases/latest/download/Karaoke-Fstars-Instalador.exe)

Doble clic y listo: trae todo incluido, no pide permisos de administrador y deja un acceso directo en el escritorio.

¿Preferís no instalar? Bajá la [versión portátil](https://github.com/FelixAyram/Karaoke-Fstars/releases/latest/download/Karaoke-Fstars-Portable.zip), hacé clic derecho en el ZIP, **Extraer todo**, y abrí **Karaoke Fstars.exe**.

Si Windows muestra "Windows protegió su PC", es porque el archivo no está firmado: **Más información** y después **Ejecutar de todas formas**.

Necesita Windows 10 u 11 de 64 bits, internet, un micrófono y unos 2 GB libres.

## Fotos

| Resultados | Efectos mientras cantás |
|---|---|
| ![Puntajes de los dos cantantes](fotos/resultados.jpg) | ![Panel con volumen, autotune, reverb y efectos](fotos/controles.jpg) |
| **Ajustes del micrófono** | **Perfiles** |
| ![Calibración, efectos y tono](fotos/ajustes.jpg) | ![Perfiles con nivel, color e ícono](fotos/perfiles.jpg) |
| **Tus grabaciones** | **Inicio** |
| ![Lista de grabaciones para escuchar o borrar](fotos/grabaciones.jpg) | ![Buscador y canciones recientes](fotos/inicio.jpg) |

## Cómo se usa

1. Tocá **Calibrar ahora**. En 17 segundos ajusta el micrófono, el eco y el retardo para tu voz.
2. Escribí un tema y hacé clic. En unos segundos suena con la letra.
3. Para cantar de a dos, encendé el segundo micrófono abajo. Un celular con WO Mic sirve.

Mientras cantás: `Esc` pausa, `C` controles, `F` pantalla completa.

## Qué hace

- **Letra** de unas 10 fuentes a la vez, palabra por palabra cuando existe: Better Lyrics, YouLy+, LRC.RED, QQ Music, YouTube Music, LRCLIB, Unison, NetEase, KuGou y subtítulos de YouTube.
- **Notas** de partituras UltraStar públicas si las hay. Si no, las mide de la voz del cantante en la grabación, y ahí puede haber errores.
- **Micrófono**: anti-eco para usar parlantes, reducción de ruido, ecualizador, compresor, autotune, reverb y más.
- **Puntaje**, niveles, perfiles, ranking y grabación de tu actuación con la voz mezclada.
- **Títulos desordenados:** reconoce artista y tema con el catálogo de Deezer, así encuentra la letra aunque el video esté mal nombrado.
- **Saltos** de partes sin música con los datos de SponsorBlock.
- Sin inteligencia artificial y sin usar la placa de video para el audio: todo es procesamiento de señal.

## Si algo falla

- **YouTube dejó de andar:** cerrá y volvé a abrir la app. Cada día busca sola la última versión de yt-dlp y la usa en la apertura siguiente.
- **No abre:** el detalle queda en `datos\registro.txt`, en la carpeta de la app.
- **Se escucha eco:** usá auriculares o repetí la calibración.

Tus perfiles y puntajes quedan en `datos` y tus grabaciones en `grabaciones`, solo en tu computadora. Con el instalador, la carpeta es `%LOCALAPPDATA%\Programs\Karaoke Fstars`. Al desinstalar, esas dos carpetas quedan por si las querés guardar.

## Desde el código

`Karaoke.bat` prepara Python y lo demás dentro de la carpeta y abre la app. Para armar el `.exe`: `uv run --no-project empaquetar/armar.py 1.0.0`. Al subir una etiqueta `v1.2.3`, GitHub arma, prueba y publica la versión.

Los programas de terceros que incluye el `.exe` están en [LICENCIAS.txt](LICENCIAS.txt).

## Aviso

Es un proyecto personal, sin relación con YouTube ni con los servicios de letras. No incluye canciones ni letras: las busca cada persona al usarlo. Respetá los derechos de autor y las condiciones de cada servicio.
