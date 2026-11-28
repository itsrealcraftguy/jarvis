package de.jarvis.echo;
import android.app.*;
import android.content.Context;
import android.content.Intent;
import android.media.*;
import android.os.*;
import okhttp3.*;
import okio.ByteString;
import org.json.JSONObject;
import java.io.InputStream;
import java.util.concurrent.TimeUnit;

public class JarvisService extends Service {
    interface Ui { void run(String js); }
    static JarvisService inst; static volatile Ui uiPush; static volatile String lastState;
    OkHttpClient http = new OkHttpClient.Builder().pingInterval(20, TimeUnit.SECONDS).readTimeout(0, TimeUnit.MILLISECONDS).build();
    WebSocket ws; volatile boolean connected, running, pendingTts; String url, token;
    AudioRecord rec; MediaPlayer mp; AudioManager am; Handler h = new Handler(Looper.getMainLooper());
    JSONObject track = new JSONObject(); boolean muted; float musicVol = 1f; PowerManager.WakeLock wl;

    @Override public IBinder onBind(Intent i) { return null; }
    @Override public int onStartCommand(Intent i, int f, int id) {
        if (inst != null) return START_STICKY;
        inst = this; am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        NotificationChannel ch = new NotificationChannel("jarvis", "Jarvis", NotificationManager.IMPORTANCE_MIN);
        ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(ch);
        startForeground(1, new Notification.Builder(this, "jarvis").setContentTitle("Jarvis hört zu").setSmallIcon(android.R.drawable.ic_btn_speak_now).build());
        wl = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "jarvis:svc"); wl.acquire();
        try (InputStream in = getAssets().open("config.json")) { JSONObject c = new JSONObject(readAll(in)); url = c.getString("url"); token = c.getString("token"); } catch (Exception e) { return START_NOT_STICKY; }
        running = true; connect(); new Thread(this::micLoop, "mic").start();
        h.postDelayed(this::tick, 500);
        return START_STICKY;
    }
    static String readAll(InputStream in) throws Exception { java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream(); byte[] b = new byte[1024]; int k; while ((k = in.read(b)) > 0) o.write(b, 0, k); return o.toString("UTF-8"); }
    void connect() {
        if (!running) return;
        ws = http.newWebSocket(new Request.Builder().url(url).header("Authorization", "Bearer " + token).build(), new WebSocketListener() {
            @Override public void onOpen(WebSocket w, Response r) { connected = true; push(); }
            @Override public void onMessage(WebSocket w, String t) { try { onJson(new JSONObject(t)); } catch (Exception e) { } }
            @Override public void onMessage(WebSocket w, ByteString b) { if (pendingTts) { pendingTts = false; playPcm(b.toByteArray(), 24000); } }
            @Override public void onClosed(WebSocket w, int c, String r) { lost(); }
            @Override public void onFailure(WebSocket w, Throwable t, Response r) { lost(); }
        });
    }
    void lost() { connected = false; push(); h.postDelayed(this::connect, 4000); }
    void onJson(JSONObject d) throws Exception {
        String type = d.optString("type");
        switch (type) {
            case "mute": muted = d.optBoolean("value"); push(); break;
            case "wake_ok": duck(true); beep(); ui("window.onWake && window.onWake()"); break;
            case "wake_inline": ui("window.onWake && window.onWake()"); break;
            case "silent": duck(false); break;
            case "tts": pendingTts = true; break;
            case "reply": ui("window.onReply && window.onReply(" + JSONObject.quote(d.optString("heard")) + "," + JSONObject.quote(d.optString("text")) + ")"); break;
            case "play": play(d); break;
            case "ctl": ctl(d); break;
        }
    }
    void play(JSONObject d) throws Exception {
        track = d; try { if (mp != null) { mp.release(); } } catch (Exception e) { }
        mp = new MediaPlayer(); mp.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build());
        mp.setDataSource(d.getString("url")); mp.setOnPreparedListener(m -> { m.setVolume(musicVol, musicVol); m.start(); send("{\"type\":\"strict\",\"value\":true}"); push(); });
        mp.setOnCompletionListener(m -> { send("{\"type\":\"strict\",\"value\":false}"); send("{\"type\":\"ended\"}"); push(); }); mp.setOnErrorListener((m, w, e) -> { send("{\"type\":\"ended\"}"); push(); return true; });
        mp.prepareAsync(); push();
    }
    void ctl(JSONObject d) {
        String c = d.optString("cmd");
        try {
            if (c.equals("pause") && mp != null) mp.pause();
            else if (c.equals("resume") && mp != null) mp.start();
            else if (c.equals("vol")) am.setStreamVolume(AudioManager.STREAM_MUSIC, am.getStreamMaxVolume(AudioManager.STREAM_MUSIC) * d.optInt("pct") / 100, 0);
            else if (c.equals("volstep")) am.setStreamVolume(AudioManager.STREAM_MUSIC, Math.max(0, Math.min(am.getStreamMaxVolume(AudioManager.STREAM_MUSIC), am.getStreamVolume(AudioManager.STREAM_MUSIC) + d.optInt("delta") / 10)), 0);
        } catch (Exception e) { }
        push();
    }
    void uiCommand(String c) {
        try { if (mp != null) { if (c.equals("toggle")) { if (mp.isPlaying()) mp.pause(); else mp.start(); } } } catch (Exception e) { }
        push();
    }
    void duck(boolean on) { musicVol = on ? 0.15f : 1f; try { if (mp != null) mp.setVolume(musicVol, musicVol); } catch (Exception e) { } }
    void beep() { new ToneGenerator(AudioManager.STREAM_MUSIC, 60).startTone(ToneGenerator.TONE_PROP_BEEP, 120); }
    void playPcm(byte[] pcm, int rate) {
        new Thread(() -> {
            try {
                send("{\"type\":\"speaking\",\"seconds\":" + (pcm.length / (rate * 2) + 2) + "}");
                int min = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT);
                AudioTrack t = new AudioTrack.Builder().setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                    .setAudioFormat(new AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()).setBufferSizeInBytes(Math.max(min, 32768)).setTransferMode(AudioTrack.MODE_STREAM).build();
                t.play(); t.write(pcm, 0, pcm.length); Thread.sleep(300); t.stop(); t.release();
            } catch (Exception e) { }
            h.post(() -> duck(false));
        }).start();
    }
    void micLoop() {
        int n = 1280 * 2, min = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        try { rec = new AudioRecord(MediaRecorder.AudioSource.MIC, 16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, n * 8)); rec.startRecording(); } catch (Exception e) { return; }
        byte[] buf = new byte[n];
        while (running) {
            int r = 0; while (r < n) { int k = rec.read(buf, r, n - r); if (k <= 0) break; r += k; }
            if (r == n && connected && ws != null) ws.send(ByteString.of(buf, 0, n));
        }
    }
    void send(String s) { if (ws != null && connected) ws.send(s); }
    void ui(String js) { Ui u = uiPush; if (u != null) u.run(js); }
    void push() {
        try {
            JSONObject s = new JSONObject(); s.put("connected", connected); s.put("muted", muted); s.put("track", track);
            boolean pl = false; int pos = 0; try { if (mp != null) { pl = mp.isPlaying(); pos = mp.getCurrentPosition(); } } catch (Exception e) { }
            s.put("playing", pl); s.put("pos", pos / 1000.0); lastState = s.toString(); ui("window.onState && window.onState(" + lastState + ")");
        } catch (Exception e) { }
    }
    void tick() { push(); h.postDelayed(this::tick, 500); }
    @Override public void onDestroy() { running = false; inst = null; super.onDestroy(); }
}
