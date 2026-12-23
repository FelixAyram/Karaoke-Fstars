<p align="center"><img src="web/icono.png" width="128" alt=""></p>

# Karaoke Fstars

Karaoke para Windows con cualquier canción de YouTube: letra sincronizada, video de fondo, puntaje según tu afinación y dos micrófonos.

## Descargar y abrir

1. **[Descargar el ZIP](https://github.com/FelixAyram/Karaoke-Fstars/archive/refs/heads/main.zip)**
2. Clic derecho en el ZIP, **Extraer todo**.
3. Doble clic en **Karaoke.bat**.

No hace falta tener Python ni nada instalado. La primera vez descarga lo que necesita dentro de la misma carpeta y tarda unos minutos. También deja en el escritorio un acceso directo con ícono, **Karaoke Fstars**, para las próximas veces.

Si Windows muestra "Windows protegió su PC", es porque el archivo viene de internet y no está firmado: **Más información** y después **Ejecutar de todas formas**.

Necesita Windows 10 u 11 de 64 bits, internet, un micrófono y unos 2 GB libres.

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
- **Saltos** de partes sin música con los datos de SponsorBlock.
- Sin inteligencia artificial y sin usar la placa de video para el audio: todo es procesamiento de señal.

## Si algo falla

- **YouTube dejó de andar:** abrí una consola en la carpeta y ejecutá `Karaoke.bat --actualizar`.
- **Moviste la carpeta:** abrí `Karaoke.bat` una vez y se acomoda solo.
- **Se escucha eco:** usá auriculares o repetí la calibración.

Tus perfiles y puntajes quedan en `datos` y tus grabaciones en `grabaciones`, solo en tu computadora. Para desinstalar, borrá la carpeta y el acceso directo.

## Aviso

Es un proyecto personal, sin relación con YouTube ni con los servicios de letras. No incluye canciones ni letras: las busca cada persona al usarlo. Respetá los derechos de autor y las condiciones de cada servicio.
