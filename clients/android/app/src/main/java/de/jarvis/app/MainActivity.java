package de.jarvis.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.http.SslCertificate;
import android.net.http.SslError;
import android.os.Bundle;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.security.MessageDigest;

/** Jarvis-App: Huelle um https://<jarvis>:8443/app. Vertraut NUR dem selbst signierten Zertifikat von Jarvis (Fingerabdruck fest eingebaut). */
public class MainActivity extends Activity {
    private WebView web;
    private PermissionRequest pending;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0b0f14"));
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {
                if (pinned(e.getCertificate()) && e.getUrl().startsWith(BuildConfig.URL.substring(0, BuildConfig.URL.indexOf("/app")))) h.proceed(); else h.cancel();
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError err) {
                if (r.isForMainFrame()) v.loadData("<html><body style='background:#0b0f14;color:#e6f1ff;font-family:monospace;padding:24px'><h3 style='color:#7fd4ff'>Jarvis nicht erreichbar</h3><p>Bist du im WLAN oder im VPN?</p><p><button onclick='location.href=\"" + start() + "\"' style='padding:12px 18px;background:#111;color:#7fd4ff;border:1px solid #7fd4ff;border-radius:10px'>Nochmal</button></p></body></html>", "text/html", "utf-8");
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest r) {
                if (!r.getOrigin().toString().startsWith("https://")) { r.deny(); return; }
                if (hasPerms()) r.grant(r.getResources()); else { pending = r; ask(); }
            }
        });
        if (!hasPerms()) ask();
        if (b != null) web.restoreState(b); else web.loadUrl(start() + (isAssist(getIntent()) ? "&auto=1" : ""));
    }
    private static boolean isAssist(Intent i) {
        String a = i == null ? null : i.getAction();
        return Intent.ACTION_ASSIST.equals(a) || Intent.ACTION_VOICE_COMMAND.equals(a);
    }
    @Override protected void onNewIntent(Intent i) {          // App war schon offen: sofort zuhoeren
        super.onNewIntent(i); setIntent(i);
        if (isAssist(i) && web != null) web.evaluateJavascript("window.jarvisListen && window.jarvisListen()", null);
    }
    private String start() { return BuildConfig.URL + "?k=" + BuildConfig.DASH_KEY; }
    private boolean hasPerms() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }
    private void ask() { requestPermissions(new String[]{Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO}, 1); }
    @Override public void onRequestPermissionsResult(int c, String[] p, int[] g) {
        if (pending != null) { if (hasPerms()) pending.grant(pending.getResources()); else pending.deny(); pending = null; }
    }
    private static boolean pinned(SslCertificate c) {
        try {
            byte[] der = SslCertificate.saveState(c).getByteArray("x509-certificate");
            if (der == null) return false;
            byte[] d = MessageDigest.getInstance("SHA-256").digest(der);
            StringBuilder sb = new StringBuilder(); for (byte x : d) sb.append(String.format("%02X", x));
            return sb.toString().equals(BuildConfig.CERT_SHA256);
        } catch (Exception e) { return false; }
    }
    @Override protected void onSaveInstanceState(Bundle o) { super.onSaveInstanceState(o); web.saveState(o); }
    @Override public void onBackPressed() { if (web.canGoBack()) web.goBack(); else super.onBackPressed(); }
    @Override protected void onPause() { super.onPause(); web.onPause(); }
    @Override protected void onResume() { super.onResume(); web.onResume(); }
}
