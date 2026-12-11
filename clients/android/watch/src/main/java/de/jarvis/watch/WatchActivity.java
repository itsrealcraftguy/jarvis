package de.jarvis.watch;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaPlayer;
import android.media.MediaRecorder;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.util.Base64;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;

/** Jarvis auf der Uhr. Kern antippen = ausgewaehlte Aktion; Luenette/Krone drehen = Aktion waehlen;
 *  "Sprechen" nimmt auf, bis Sie eine Pause machen (oder erneut tippen). Antwort mit Konrad-Stimme und kurzem Vibrieren. */
public class WatchActivity extends Activity {
    private static final String[][] ACTIONS = {
            {"Sprechen", null},
            {"PC an", "Mach meinen PC an"},
            {"PC aus", "Fahr meinen PC herunter"},
            {"Sperren", "Sperr meinen PC"},
            {"Status", "Wie ist der Status von Server und PC?"},
            {"Licht an", "Mach das Licht in meinem Zimmer an"},
            {"Licht aus", "Mach das Licht in meinem Zimmer aus"},
            {"Web-Code", "#web"},
            {"Web aus", "#webaus"},
    };
    private static final int RATE = 16000, MAX_S = 12;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private CoreView core;
    private TextView heard, reply;
    private ScrollView scroll;
    private int sel = 0;
    private float rotAcc = 0f;
    private volatile boolean recording = false, busy = false;
    private MediaPlayer player;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xFF000000);

        scroll = new ScrollView(this);
        scroll.setVerticalScrollBarEnabled(false);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(0, 0, 0, dp(40));

        core = new CoreView(this);
        int size = getResources().getDisplayMetrics().widthPixels;
        col.addView(core, new LinearLayout.LayoutParams(size, size));
        core.setOnClickListener(v -> runSelected());
        core.setOnLongClickListener(v -> { sel = 0; showSel(); runSelected(); return true; });

        heard = text(0xFF7FA8C9, 13);
        reply = text(0xFFE6F1FF, 15);
        col.addView(heard);
        col.addView(reply);
        scroll.addView(col);
        root.addView(scroll, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
        scroll.requestFocus();

        showSel();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO, "android.permission.POST_NOTIFICATIONS"}, 1);
        FeedService.start(this);
        ui.postDelayed(() -> fromTile(getIntent()), 400);
    }

    @Override protected void onNewIntent(android.content.Intent i) { super.onNewIntent(i); fromTile(i); }

    /** Kachel-Tasten: "listen" = sofort zuhoeren, "status" = Status abfragen. */
    private void fromTile(android.content.Intent i) {
        String a = i == null ? null : i.getStringExtra("action");
        if (a == null || busy || recording) return;
        i.removeExtra("action");
        for (int k = 0; k < ACTIONS.length; k++)
            if (("listen".equals(a) && ACTIONS[k][1] == null) || ("status".equals(a) && "Status".equals(ACTIONS[k][0]))) { sel = k; showSel(); runSelected(); return; }
    }

    private TextView text(int color, int sp) {
        TextView t = new TextView(this);
        t.setTextColor(color);
        t.setTextSize(sp);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(30), dp(4), dp(30), 0);
        return t;
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private void showSel() { core.setLabel(busy || recording ? "" : ACTIONS[sel][0]); }

    /** Luenette (Galaxy Watch) bzw. Krone: Aktion weiterschalten. */
    @Override public boolean dispatchGenericMotionEvent(MotionEvent e) {   // vor der ScrollView abfangen
        if (e.getAction() == MotionEvent.ACTION_SCROLL && e.isFromSource(InputDevice.SOURCE_ROTARY_ENCODER)) {
            if (scroll.getScrollY() > 0) {                       // Antwort gerade gescrollt -> Luenette scrollt den Text
                scroll.smoothScrollBy(0, Math.round(-e.getAxisValue(MotionEvent.AXIS_SCROLL) * dp(48)));
                return true;
            }
            rotAcc += -e.getAxisValue(MotionEvent.AXIS_SCROLL);
            if (Math.abs(rotAcc) >= 1f) {
                int step = rotAcc > 0 ? 1 : -1;
                rotAcc = 0f;
                if (!busy && !recording) {
                    sel = (sel + step + ACTIONS.length) % ACTIONS.length;
                    showSel();
                    buzz(12);
                }
            }
            return true;
        }
        return super.dispatchGenericMotionEvent(e);
    }

    private void runSelected() {
        if (recording) { recording = false; return; }        // erneut tippen = Aufnahme beenden
        if (busy) return;
        stopPlayer();
        String cmd = ACTIONS[sel][1];
        if (cmd == null) listen();
        else if (cmd.startsWith("#web")) web("#webaus".equals(cmd));
        else send(null, cmd);
    }

    private void listen() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1);
            return;
        }
        recording = true;
        core.setMode(CoreView.LISTEN); showSel();
        heard.setText(""); reply.setText("Ich höre, Chef …");
        buzz(30);
        new Thread(() -> {
            byte[] pcm = record();
            ui.post(() -> {
                if (pcm == null || pcm.length < RATE / 2) { idle("Nichts gehört."); return; }
                send(pcm, null);
            });
        }).start();
    }

    /** Aufnahme bis ~1,2 s Stille nach dem Sprechen, hoechstens MAX_S Sekunden. */
    private byte[] record() {
        int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        AudioRecord ar;
        try {
            ar = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, Math.max(min, RATE));
            ar.startRecording();
        } catch (Exception e) { recording = false; return null; }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        short[] buf = new short[RATE / 20];                    // 50 ms
        boolean spoke = false; int quiet = 0, total = 0;
        try {
            while (recording && total < RATE * MAX_S) {
                int n = ar.read(buf, 0, buf.length);
                if (n <= 0) break;
                long sum = 0;
                for (int i = 0; i < n; i++) {
                    sum += (long) buf[i] * buf[i];
                    out.write(buf[i] & 0xFF); out.write((buf[i] >> 8) & 0xFF);
                }
                total += n;
                double rms = Math.sqrt(sum / (double) n);
                final float lvl = (float) Math.min(1.0, rms / 3000.0);
                ui.post(() -> core.setLevel(lvl));
                if (rms > 700) { spoke = true; quiet = 0; } else if (spoke && ++quiet >= 24) break;
                if (!spoke && total > RATE * 5) break;         // 5 s gar nichts gesagt
            }
        } finally {
            recording = false;
            try { ar.stop(); } catch (Exception ignored) { }
            ar.release();
            ui.post(() -> core.setLevel(0));
        }
        return spoke ? out.toByteArray() : null;
    }

    private void send(byte[] pcm, String text) {
        busy = true;
        core.setMode(CoreView.THINK); showSel();
        heard.setText(text != null ? "„" + text + "“" : "");
        reply.setText("…");
        new Thread(() -> {
            try {
                JSONObject r = Api.talk(pcm, text);
                ui.post(() -> answer(r));
            } catch (Exception e) {
                ui.post(() -> { busy = false; core.setMode(CoreView.ERROR); showSel();
                    reply.setText("Jarvis nicht erreichbar. Im WLAN oder VPN?"); buzz(200); });
            }
        }).start();
    }

    /** Web-Zugang: Code gross auf der Uhr zeigen (fuer einen fremden Computer) bzw. alle Sitzungen beenden. */
    private void web(boolean revoke) {
        busy = true;
        core.setMode(CoreView.THINK); showSel();
        heard.setText(revoke ? "Web-Sitzungen beenden" : "Web-Zugang");
        reply.setText("…");
        new Thread(() -> {
            try {
                JSONObject b = new JSONObject(); b.put("action", revoke ? "revoke" : "code");
                JSONObject r = Api.post("/api/watch/web", b);
                ui.post(() -> {
                    busy = false; core.setMode(CoreView.IDLE); buzz(60);
                    if (revoke) { core.setLabel("Web aus"); reply.setText(r.optString("text")); return; }
                    String code = r.optString("code");
                    core.setLabel(code.length() == 6 ? code.substring(0, 3) + " " + code.substring(3) : code);
                    String away = r.optString("away");
                    reply.setText("Gültig 5 Minuten, nur einmal.\nZu Hause: " + r.optString("home") + (away.isEmpty() ? "" : "\nUnterwegs: " + away));
                    ui.postDelayed(() -> { if (!busy && !recording) showSel(); }, r.optInt("valid_s", 300) * 1000L);
                });
            } catch (Exception e) {
                ui.post(() -> { busy = false; core.setMode(CoreView.ERROR); showSel(); reply.setText("Jarvis nicht erreichbar."); buzz(200); });
            }
        }).start();
    }

    private void answer(JSONObject r) {
        busy = false;
        String h = r.optString("heard", "");
        if (!h.isEmpty()) heard.setText("„" + h + "“");
        reply.setText(r.optString("reply", ""));
        scroll.smoothScrollTo(0, 0);
        buzz(60);
        String audio = r.optString("audio_b64", "");
        if (audio.isEmpty()) { core.setMode(CoreView.IDLE); showSel(); return; }
        try {
            String mime = r.optString("mime", "audio/mpeg");
            File f = new File(getCacheDir(), mime.contains("wav") ? "antwort.wav" : mime.contains("ogg") ? "antwort.ogg" : "antwort.mp3");
            try (FileOutputStream o = new FileOutputStream(f)) { o.write(Base64.decode(audio, Base64.DEFAULT)); }
            stopPlayer();
            player = new MediaPlayer();
            player.setDataSource(f.getAbsolutePath());
            player.setOnCompletionListener(mp -> { core.setMode(CoreView.IDLE); showSel(); });
            player.prepare();
            player.start();
            core.setMode(CoreView.SPEAK); showSel();
        } catch (Exception e) {
            core.setMode(CoreView.IDLE); showSel();
        }
    }

    private void idle(String msg) {
        busy = false;
        core.setMode(CoreView.IDLE); showSel();
        reply.setText(msg);
    }

    private void stopPlayer() {
        if (player != null) { try { player.stop(); } catch (Exception ignored) { } player.release(); player = null; }
    }

    private void buzz(int ms) {
        try {
            Vibrator v = getSystemService(Vibrator.class);
            if (v != null) v.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
        } catch (Exception ignored) { }
    }

    @Override protected void onPause() { super.onPause(); recording = false; }
    @Override protected void onDestroy() { super.onDestroy(); stopPlayer(); }
}
