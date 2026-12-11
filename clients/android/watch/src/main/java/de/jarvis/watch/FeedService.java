package de.jarvis.watch;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.IBinder;
import android.os.VibrationEffect;
import android.os.Vibrator;

import androidx.wear.tiles.TileService;

import org.json.JSONArray;
import org.json.JSONObject;

/** Haelt eine Long-Poll-Verbindung zu Jarvis (eine Anfrage je ~55 s) und zeigt neue Meldungen auf der Uhr.
 *  Dringende Meldungen (Red Alert) vibrieren lang und dreifach, normale kurz. Nichts Altes wird nachgeliefert. */
public class FeedService extends Service {
    private static final String CH_RUN = "lauf", CH_MSG = "meldung", CH_RED = "redalert";
    private volatile boolean run = false;
    private Thread worker;

    static void start(Context c) {
        try { c.startForegroundService(new Intent(c, FeedService.class)); } catch (Exception ignored) { }
    }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel(CH_RUN, "Verbindung", NotificationManager.IMPORTANCE_MIN));
        NotificationChannel msg = new NotificationChannel(CH_MSG, "Meldungen", NotificationManager.IMPORTANCE_HIGH);
        msg.enableVibration(false);                         // Vibration macht die App selbst (kurz bzw. Red-Alert-Muster)
        nm.createNotificationChannel(msg);
        NotificationChannel red = new NotificationChannel(CH_RED, "Red Alert", NotificationManager.IMPORTANCE_HIGH);
        red.enableVibration(false);
        nm.createNotificationChannel(red);
    }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        Notification n = new Notification.Builder(this, CH_RUN)
                .setSmallIcon(R.mipmap.ic_launcher).setContentTitle("Jarvis verbunden").setOngoing(true)
                .setContentIntent(openApp()).build();
        startForeground(1, n);
        if (!run) {
            run = true;
            worker = new Thread(this::loop, "jarvis-feed");
            worker.start();
        }
        return START_STICKY;
    }

    private PendingIntent openApp() {
        return PendingIntent.getActivity(this, 0, new Intent(this, WatchActivity.class), PendingIntent.FLAG_IMMUTABLE);
    }

    private void loop() {
        int after = -1;
        while (run) {
            try {
                JSONObject r = Api.get("/api/watch/feed?after=" + after + "&wait=" + (after < 0 ? 0 : 50));
                JSONArray items = r.optJSONArray("items");
                if (after >= 0 && items != null && items.length() > 0) {
                    boolean red = false;
                    for (int k = 0; k < items.length(); k++) { JSONObject it = items.getJSONObject(k); show(it); red |= it.optBoolean("urgent"); }
                    buzz(red);                               // pro Abruf hoechstens einmal vibrieren
                }
                after = r.optInt("last", after < 0 ? 0 : after);
            } catch (Exception e) {
                sleep(30000);                                 // Server/WLAN weg: in Ruhe erneut versuchen
            }
        }
    }

    private void show(JSONObject it) {
        boolean urgent = it.optBoolean("urgent");
        String text = it.optString("text");
        Notification n = new Notification.Builder(this, urgent ? CH_RED : CH_MSG)
                .setSmallIcon(R.mipmap.ic_launcher)
                .setContentTitle(urgent ? "🚨 Red Alert" : "Jarvis")
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setCategory(urgent ? Notification.CATEGORY_ALARM : Notification.CATEGORY_MESSAGE)
                .setAutoCancel(true).setContentIntent(openApp()).build();
        getSystemService(NotificationManager.class).notify(100 + it.optInt("id") % 50, n);
        try { TileService.getUpdater(this).requestUpdate(JarvisTile.class); } catch (Exception ignored) { }
    }

    private long lastBuzz = 0;

    /** Red Alert: 3x lang, immer. Normale Meldung: kurz, hoechstens alle 30 s (sonst stoeren Serien). */
    private void buzz(boolean red) {
        long now = System.currentTimeMillis();
        if (!red && now - lastBuzz < 30000) return;
        lastBuzz = now;
        try {
            Vibrator v = getSystemService(Vibrator.class);
            if (red) v.vibrate(VibrationEffect.createWaveform(new long[]{0, 700, 250, 700, 250, 700}, -1));
            else v.vibrate(VibrationEffect.createOneShot(120, VibrationEffect.DEFAULT_AMPLITUDE));
        } catch (Exception ignored) { }
    }

    private static void sleep(long ms) { try { Thread.sleep(ms); } catch (InterruptedException ignored) { } }

    @Override public void onDestroy() { run = false; if (worker != null) worker.interrupt(); super.onDestroy(); }
    @Override public IBinder onBind(Intent i) { return null; }
}
