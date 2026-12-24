#!/bin/bash
# Instala el APK en el emulador, canta una canción con la voz sintética y saca fotos. $1 = completa | actualiza | arranque
PK=io.github.felixayram.karaoke; D=/data/data/$PK/files/karaoke; mkdir -p salida
adb root; sleep 3; adb wait-for-device
adb install -r -g karaoke.apk || exit 1
adb shell settings put global hide_error_dialogs 1; adb shell settings put secure immersive_mode_confirmations confirmed; adb shell setprop debug.karaoke 1; adb logcat -c
abrir() { adb shell am start -W -n $PK/.Principal; for i in $(seq 90); do adb logcat -d -s Karaoke | grep -E "LISTO|NO ARRANCO" && break; sleep 1; done; }
time abrir
adb logcat -d -s Karaoke | grep -q LISTO; OK=$?
if [ "$1" = completa ] && [ $OK = 0 ]; then
  adb shell am force-stop $PK; adb shell mkdir -p $D/datos/ultrastar/arroz; adb push android/pruebas/cancion/. $D/datos/ultrastar/arroz/
  U=$(adb shell stat -c %u /data/data/$PK | tr -d '\r'); adb shell chown -R $U:$U $D/datos; adb shell restorecon -R /data/data/$PK
  adb logcat -c; time abrir; sleep 4
  adb forward tcp:9222 localabstract:webview_devtools_remote_$(adb shell pidof $PK | tr -d '\r')
  timeout 420 python android/pruebas/conducir.py 9222 salida 2>&1 | tee salida/conducir.txt
  grep -q "^resultado:.*Afinaci" salida/conducir.txt && ! grep -q "NO HAY GRABACION" salida/conducir.txt && grep -q "^perfil: True" salida/conducir.txt && grep -q "^google: ABRE | al cancelar: No se inici" salida/conducir.txt; OK=$?
  python android/pruebas/seve.py salida/real_cantando.png salida/real_cantando_h.png || OK=1
  echo "--- volver del fondo"; adb shell input keyevent HOME; sleep 2; adb shell am start -n $PK/.Principal; sleep 3
  adb exec-out screencap -p > salida/vuelta.png; adb shell dumpsys meminfo $PK | grep -E "TOTAL|Native Heap" | head -3
fi
[ "$1" != arranque ] && [ $OK = 0 ] && { python android/pruebas/actualizar.py salida > salida/actualizar.txt 2>&1 || OK=1; cat salida/actualizar.txt; }
adb shell cat $D/datos/registro.txt > salida/registro.txt; echo "--- registro"; tail -60 salida/registro.txt
adb logcat -d > salida/logcat.txt; grep -E "ANR in $PK|Process: $PK|>>> $PK" salida/logcat.txt && { echo "LA APP SE COLGO O SE CERRO"; OK=1; }
grep -E "AndroidRuntime|DEBUG   :|Karaoke " salida/logcat.txt | tail -50
echo "$1: $([ $OK = 0 ] && echo TODO BIEN || echo FALLA)"; exit $OK
