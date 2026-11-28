package de.jarvis.echo;
import android.app.Activity;
import android.content.Intent;
import android.os.*;
import android.view.*;
import android.webkit.*;
public class MainActivity extends Activity {
    WebView web; Handler ui = new Handler(Looper.getMainLooper());
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        web = new WebView(this); setContentView(web);
        WebSettings s = web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true); s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(true); s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        web.setBackgroundColor(0xFF000000); web.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        web.addJavascriptInterface(new Bridge(), "Android");
        web.loadUrl("file:///android_asset/launcher.html");
        startForegroundService(new Intent(this, JarvisService.class));
    }
    @Override protected void onResume() {
        super.onResume(); hideBars();
        JarvisService.uiPush = js -> ui.post(() -> web.evaluateJavascript(js, null));
        if (JarvisService.lastState != null) JarvisService.uiPush.run("window.onState && window.onState(" + JarvisService.lastState + ")");
    }
    @Override protected void onPause() { super.onPause(); JarvisService.uiPush = null; }
    @Override public void onWindowFocusChanged(boolean f) { super.onWindowFocusChanged(f); if (f) hideBars(); }
    void hideBars() { getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE); }
    @Override public void onBackPressed() { /* Launcher: nichts */ }
    class Bridge {
        @JavascriptInterface public void cmd(String c) { JarvisService s = JarvisService.inst; if (s != null) s.uiCommand(c); }
    }
}
