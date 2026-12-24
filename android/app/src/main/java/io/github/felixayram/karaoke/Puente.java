package io.github.felixayram.karaoke;

import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import androidx.core.content.FileProvider;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.Arrays;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Lo que app/movil.py le pide a Android. */
public final class Puente {
    static Principal act;
    static Context ctx;
    private static AudioFocusRequest pedido;

    static AudioManager audio() { return (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE); }

    /** Por dónde sale el sonido: cable, bt o parlante. */
    public static String ruta() {
        boolean bt = false;
        for (AudioDeviceInfo d : audio().getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
            int t = d.getType();
            if (t == AudioDeviceInfo.TYPE_WIRED_HEADSET || t == AudioDeviceInfo.TYPE_WIRED_HEADPHONES || t == AudioDeviceInfo.TYPE_USB_HEADSET || t == AudioDeviceInfo.TYPE_USB_DEVICE) return "cable";
            if (t == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP || t == 26 || t == 27) bt = true;      // 26 y 27: Bluetooth LE
        }
        return bt ? "bt" : "parlante";
    }

    /** Que la música de otras apps se calle mientras cantás. */
    public static synchronized void foco(boolean si) {
        if (Build.VERSION.SDK_INT < 26) {
            if (si) audio().requestAudioFocus(null, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN);
            else audio().abandonAudioFocus(null);
            return;
        }
        if (si && pedido == null) {
            pedido = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
                .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                .setOnAudioFocusChangeListener(c -> { if (c == AudioManager.AUDIOFOCUS_LOSS || c == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) { if (act != null) act.pausar(); } })
                .build();
            audio().requestAudioFocus(pedido);
        } else if (!si && pedido != null) {
            audio().abandonAudioFocusRequest(pedido);
            pedido = null;
        }
    }

    public static void abrir(String url) {
        try { ctx.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }
        catch (ActivityNotFoundException e) { /* sin navegador */ }
    }

    /** Página de Google para entrar a YouTube. Espera a que la persona termine o la cierre; devuelve las cookies o "". */
    public static String entrar(String url) throws InterruptedException {
        Principal a = act;
        if (a == null) return "";
        BlockingQueue<String> r = new ArrayBlockingQueue<>(1);
        a.entrar(url, r);
        return r.take();
    }

    public static void compartir(String ruta) {
        Uri u = FileProvider.getUriForFile(ctx, "io.github.felixayram.karaoke.archivos", new File(ruta));
        Intent i = new Intent(Intent.ACTION_SEND).setType("audio/mp4").putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        i.setClipData(android.content.ClipData.newRawUri("", u));
        ctx.startActivity(Intent.createChooser(i, "Compartir grabación").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION));
    }

    private static SecretKey clave() throws Exception {
        KeyStore k = KeyStore.getInstance("AndroidKeyStore");
        k.load(null);
        if (k.containsAlias("usdb")) return (SecretKey) k.getKey("usdb", null);
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder("usdb", KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return g.generateKey();
    }

    public static String guardar(String t) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, clave());
        byte[] iv = c.getIV(), d = c.doFinal(t.getBytes(StandardCharsets.UTF_8)), r = Arrays.copyOf(iv, iv.length + d.length);
        System.arraycopy(d, 0, r, iv.length, d.length);
        return Base64.encodeToString(r, Base64.NO_WRAP);
    }

    public static String leer(String t) throws Exception {
        byte[] r = Base64.decode(t, Base64.NO_WRAP);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, clave(), new GCMParameterSpec(128, r, 0, 12));
        return new String(c.doFinal(r, 12, r.length - 12), StandardCharsets.UTF_8);
    }
}
