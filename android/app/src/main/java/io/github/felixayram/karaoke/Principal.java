package io.github.felixayram.karaoke;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Insets;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.system.Os;
import android.util.Log;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.util.concurrent.BlockingQueue;

/** Una ventana con la interfaz web; el resto corre en Python (app/) y en C++ (cpp/). */
public class Principal extends Activity {
    private static final String TAG = "Karaoke";
    private static PyObject movil;                           // null hasta que el motor está listo
    private static boolean arrancando;
    private static String url;
    private final Handler h = new Handler(Looper.getMainLooper());
    private WebView web;
    private TextView aviso;
    private boolean visible;
    private Dialog entrando;
    private String antes = "";
    private final Runnable reabrir = () -> { String r = Puente.ruta(); if (!r.equals(antes)) { antes = r; motor("cambio"); } };
    private final AudioDeviceCallback cambios = new AudioDeviceCallback() {
        @Override public void onAudioDevicesAdded(AudioDeviceInfo[] d) { h.removeCallbacks(reabrir); h.postDelayed(reabrir, 700); }
        @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] d) { onAudioDevicesAdded(d); }
    };

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        Puente.act = this;
        Puente.ctx = getApplicationContext();
        antes = Puente.ruta();
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);
        FrameLayout f = new FrameLayout(this);
        aviso = new TextView(this);
        aviso.setText("Preparando el karaoke…\n\nLa primera vez tarda un poco más.");
        aviso.setTextColor(Color.parseColor("#f3efe4"));
        aviso.setTextSize(18);
        aviso.setGravity(Gravity.CENTER);
        aviso.setPadding(60, 60, 60, 60);
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.fondo));
        web.setVisibility(View.INVISIBLE);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setTextZoom(100);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView v, String u) { web.setVisibility(View.VISIBLE); aviso.setVisibility(View.GONE); }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if ("127.0.0.1".equals(r.getUrl().getHost())) return false;
                Puente.abrir(r.getUrl().toString());
                return true;
            }
        });
        WebView.setWebContentsDebuggingEnabled("1".equals(prop("debug.karaoke")));
        f.addView(aviso, new FrameLayout.LayoutParams(-1, -1));
        f.addView(web, new FrameLayout.LayoutParams(-1, -1));
        f.setOnApplyWindowInsetsListener((v, i) -> {        // el teclado achica la pantalla; en pantalla completa Android ya no lo hace solo
            v.setPadding(0, 0, 0, Build.VERSION.SDK_INT >= 30 ? i.getInsets(WindowInsets.Type.ime()).bottom : 0);
            return i;
        });
        setContentView(f);
        completa();
        Puente.audio().registerAudioDeviceCallback(cambios, h);
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) arrancar();
        else requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, 1);
    }

    @Override public void onRequestPermissionsResult(int c, String[] p, int[] r) {
        super.onRequestPermissionsResult(c, p, r);
        if (r.length == 0 || r[0] == PackageManager.PERMISSION_GRANTED) { arrancar(); return; }
        new AlertDialog.Builder(this).setTitle("Falta el micrófono")
            .setMessage("Sin permiso para usar el micrófono podés ver las letras, pero no hay puntaje. Lo activás en Ajustes de Android > Apps > Karaoke Fstars > Permisos.")
            .setPositiveButton("Entendido", null).setOnDismissListener(d -> arrancar()).show();
    }

    private void arrancar() {
        if (url != null) { web.loadUrl(url); return; }
        PackageInfo w = Build.VERSION.SDK_INT >= 26 ? WebView.getCurrentWebViewPackage() : null;
        if (w != null) {
            Log.i(TAG, "WebView " + w.versionName);
            try {
                if (Integer.parseInt(w.versionName.split("\\.")[0]) < 105)
                    new AlertDialog.Builder(this).setTitle("Actualizá el visor web").setMessage("Este celular tiene una versión vieja de «Android System WebView» y la pantalla puede verse mal. Actualizalo gratis desde Play Store.")
                        .setPositiveButton("Entendido", null).show();
            } catch (NumberFormatException e) { /* versión rara: se intenta igual */ }
        }
        if (arrancando) return;
        arrancando = true;
        new Thread(() -> {
            try {
                File d = new File(getFilesDir(), "karaoke");
                copiar("web", new File(d, "web"));
                Os.setenv("KARAOKE_DIR", d.getPath(), true);
                Os.setenv("KARAOKE_QJS", getApplicationInfo().nativeLibraryDir + "/libqjs.so", true);
                if ("1".equals(prop("debug.karaoke"))) {
                    Os.setenv("KARAOKE_DEMO", "1", true);
                    if (!prop("debug.karaoke.nueva").isEmpty()) Os.setenv("KARAOKE_NUEVA", prop("debug.karaoke.nueva"), true);
                }
                System.loadLibrary("motor");
                if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
                PyObject m = Python.getInstance().getModule("app.movil");
                url = m.callAttr("iniciar").toString();
                movil = m;
                Log.i(TAG, "LISTO");
                h.post(() -> { if (Puente.act != null) Puente.act.web.loadUrl(url); });
                if (!visible) motor("atras");
            } catch (Throwable e) {
                arrancando = false;
                StringWriter t = new StringWriter();
                e.printStackTrace(new PrintWriter(t));
                Log.e(TAG, "NO ARRANCO " + t);
                h.post(() -> { aviso.setTextSize(13); aviso.setTextIsSelectable(true); aviso.setText("No se pudo abrir el karaoke.\n\n" + e); });
            }
        }, "arranque").start();
    }

    private void copiar(String de, File a) throws IOException {
        String[] l = getAssets().list(de);
        if (l != null && l.length > 0) {
            a.mkdirs();
            for (String x : l) copiar(de + "/" + x, new File(a, x));
            return;
        }
        try (InputStream i = getAssets().open(de); OutputStream o = new FileOutputStream(a)) {
            byte[] b = new byte[65536];
            for (int n; (n = i.read(b)) > 0; ) o.write(b, 0, n);
        }
    }

    private static String prop(String k) {
        try (BufferedReader r = new BufferedReader(new InputStreamReader(Runtime.getRuntime().exec(new String[] {"getprop", k}).getInputStream()))) {
            String l = r.readLine();
            return l == null ? "" : l.trim();
        } catch (IOException e) { return ""; }
    }

    private void motor(String que) {
        PyObject m = movil;
        if (m != null) new Thread(() -> m.callAttr(que)).start();
    }

    /** Ventana con la página de Google. La app solo lee las cookies de youtube.com cuando la sesión ya está iniciada. */
    void entrar(String pagina, BlockingQueue<String> listo) {
        h.post(() -> {
            if (isFinishing() || isDestroyed()) { listo.offer(""); return; }
            CookieManager ck = CookieManager.getInstance();
            Dialog d = new Dialog(this, android.R.style.Theme_Material_NoActionBar);
            LinearLayout l = new LinearLayout(this);
            l.setOrientation(LinearLayout.VERTICAL);
            l.setBackgroundColor(getColor(R.color.fondo));
            Button x = new Button(this);
            x.setText("Cancelar");
            x.setAllCaps(false);
            x.setOnClickListener(v -> d.dismiss());
            WebView w = new WebView(this);
            WebSettings s = w.getSettings();
            s.setJavaScriptEnabled(true);
            s.setDomStorageEnabled(true);
            s.setAllowFileAccess(false);
            w.setWebChromeClient(new WebChromeClient());
            w.setWebViewClient(new WebViewClient() {
                private void ver(String u) {
                    String m = u == null ? null : Uri.parse(u).getHost();
                    if (m == null || !m.endsWith(".youtube.com") || m.startsWith("accounts.")) return;
                    String c = ck.getCookie("https://www.youtube.com/");
                    if (c != null && c.contains("LOGIN_INFO=") && c.contains("SAPISID=") && listo.offer(c)) d.dismiss();
                }
                @Override public void onPageFinished(WebView v, String u) { ver(u); }
                @Override public void doUpdateVisitedHistory(WebView v, String u, boolean r) { ver(u); }
                @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !"https".equals(r.getUrl().getScheme()); }
            });
            l.addView(x, new LinearLayout.LayoutParams(-2, -2));
            l.addView(w, new LinearLayout.LayoutParams(-1, 0, 1));
            if (Build.VERSION.SDK_INT >= 30) l.setOnApplyWindowInsetsListener((v, i) -> {
                Insets b = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
                return WindowInsets.CONSUMED;
            });
            d.setContentView(l);
            d.getWindow().setLayout(-1, -1);
            d.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            if (Build.VERSION.SDK_INT >= 30) d.getWindow().setDecorFitsSystemWindows(false);
            d.setOnKeyListener((q, k, e) -> {               // Atrás: primero dentro de la página
                if (k != KeyEvent.KEYCODE_BACK || !w.canGoBack()) return false;
                if (e.getAction() == KeyEvent.ACTION_UP) w.goBack();
                return true;
            });
            d.setOnDismissListener(q -> {                   // la sesión queda solo en la app, cifrada
                listo.offer("");
                w.destroy();
                ck.removeAllCookies(null);
                ck.flush();
                entrando = null;
            });
            entrando = d;
            ck.removeAllCookies(b -> { if (d.isShowing()) w.loadUrl(pagina); });
            d.show();
        });
    }

    void decir(String t) { h.post(() -> web.evaluateJavascript("window.toast2&&toast2(" + org.json.JSONObject.quote(t) + ")", null)); }

    void pausar() { h.post(() -> web.evaluateJavascript("window.pausar&&pausar()", null)); }

    @Override protected void onStart() {
        super.onStart();
        if (!visible) motor("cambio");
        visible = true;
        web.onResume();
    }

    @Override protected void onStop() {
        super.onStop();
        visible = false;
        web.evaluateJavascript("window.pausar&&pausar()", v -> { if (!visible) web.onPause(); });
        motor("atras");
    }

    @Override protected void onDestroy() {
        Puente.audio().unregisterAudioDeviceCallback(cambios);
        if (Puente.act == this) Puente.act = null;
        if (entrando != null) entrando.dismiss();
        web.destroy();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("window.atras?atras():false", v -> { if (!"true".equals(v)) moveTaskToBack(true); });
    }

    @Override public void onWindowFocusChanged(boolean si) { super.onWindowFocusChanged(si); if (si) completa(); }

    private void completa() {
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController c = getWindow().getDecorView().getWindowInsetsController();
            if (c != null) { c.hide(WindowInsets.Type.systemBars()); c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE); }
        } else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }
}
