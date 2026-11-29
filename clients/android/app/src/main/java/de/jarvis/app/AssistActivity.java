package de.jarvis.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.http.SslError;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/** Power-Taste lang: durchsichtiges Panel unten (Mini-Modus der Jarvis-Seite), hoert sofort zu, schliesst sich nach der Antwort. */
public class AssistActivity extends Activity {
    private WebView web;
    private PermissionRequest pending;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(0x1F000000);       // Statusleiste genauso leicht abdunkeln wie den Rest
        getWindow().setNavigationBarColor(0x1F000000);
        // Liquid Glass: App dahinter weichzeichnen (Android 12+, Blur hinter dem Fenster)
        if (android.os.Build.VERSION.SDK_INT >= 31) {
            try {
                getWindow().addFlags(0x00000004);                              // FLAG_BLUR_BEHIND
                android.view.WindowManager.LayoutParams lp = getWindow().getAttributes();
                lp.getClass().getMethod("setBlurBehindRadius", int.class).invoke(lp, 30);
                getWindow().setAttributes(lp);
            } catch (Exception ignored) { }
        }
        web = new WebView(this);
        web.setBackgroundColor(Color.TRANSPARENT);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true); s.setMediaPlaybackRequiresUserGesture(false); s.setAllowFileAccess(true);   // nur fuer die eingebaute Offline-Seite (assets)
        web.addJavascriptInterface(new Object() {
            @JavascriptInterface public void close() { runOnUiThread(() -> finish()); }
            @JavascriptInterface public void retry() { runOnUiThread(() -> load()); }
        }, "JarvisNative");
        web.setWebViewClient(new WebViewClient() {
            @Override public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {
                if (MainActivity.pinned(e.getCertificate()) && e.getUrl().startsWith(BuildConfig.URL.substring(0, BuildConfig.URL.indexOf("/app")))) h.proceed(); else h.cancel();
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError err) {
                if (r.isForMainFrame()) v.loadUrl("file:///android_asset/offline.html");     // eigene Meldung, nie Adresse/Schluessel zeigen
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest r) {
                if (!r.getOrigin().toString().startsWith("https://")) { r.deny(); return; }
                if (hasPerms()) r.grant(r.getResources()); else { pending = r; requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO, Manifest.permission.CAMERA}, 2); }
            }
        });
        load();
    }
    private void load() { web.loadUrl(BuildConfig.URL + "?k=" + BuildConfig.DASH_KEY + "&mini=1&auto=1"); }
    private boolean hasPerms() { return checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED; }
    @Override public void onRequestPermissionsResult(int c, String[] p, int[] g) {
        if (pending != null) { if (hasPerms()) pending.grant(pending.getResources()); else pending.deny(); pending = null; }
    }
    @Override protected void onNewIntent(Intent i) {      // erneut Power-Taste: nochmal zuhoeren
        super.onNewIntent(i);
        if (web != null) web.evaluateJavascript("window.jarvisListen && window.jarvisListen()", null);
    }
    @Override protected void onPause() { super.onPause(); if (isFinishing() && web != null) web.destroy(); }
    @Override protected void onStop() { super.onStop(); finish(); }     // weggewischt/App gewechselt -> Panel zu, Mikro aus
}
