package de.jarvis.watch;

import android.util.Base64;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Verbindung zum Jarvis-Server: nur HTTPS, nur das eine fest hinterlegte Server-Zertifikat (SHA-256-Pin). */
final class Api {
    private static SSLSocketFactory factory;

    static String base() {
        String u = BuildConfig.URL;
        int i = u.indexOf("/app");
        return i > 0 ? u.substring(0, i) : u;
    }

    private static String sha256(byte[] der) throws Exception {
        byte[] d = MessageDigest.getInstance("SHA-256").digest(der);
        StringBuilder sb = new StringBuilder();
        for (byte x : d) sb.append(String.format("%02X", x));
        return sb.toString();
    }

    private static boolean pinned(X509Certificate c) {
        try {
            String want = BuildConfig.CERT_SHA256.replace(":", "").toUpperCase();
            return sha256(c.getEncoded()).equals(want);
        } catch (Exception e) { return false; }
    }

    private static synchronized SSLSocketFactory factory() throws Exception {
        if (factory == null) {
            TrustManager tm = new X509TrustManager() {
                public void checkClientTrusted(X509Certificate[] ch, String a) throws CertificateException { throw new CertificateException(); }
                public void checkServerTrusted(X509Certificate[] ch, String a) throws CertificateException {
                    if (ch == null || ch.length == 0 || !pinned(ch[0])) throw new CertificateException("Zertifikat passt nicht");
                }
                public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            };
            SSLContext ctx = SSLContext.getInstance("TLS");
            ctx.init(null, new TrustManager[]{tm}, new SecureRandom());
            factory = ctx.getSocketFactory();
        }
        return factory;
    }

    private static HttpsURLConnection open(String path) throws Exception {
        HttpsURLConnection c = (HttpsURLConnection) new URL(base() + path).openConnection();
        c.setSSLSocketFactory(factory());
        // Hostname spielt keine Rolle: vertraut wird ausschliesslich dem gepinnten Zertifikat
        c.setHostnameVerifier((h, s) -> true);
        c.setConnectTimeout(8000);
        c.setReadTimeout(60000);
        c.setRequestProperty("x-dash-key", BuildConfig.DASH_KEY);
        return c;
    }

    private static String read(InputStream in) throws Exception {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] b = new byte[8192]; int n;
        while ((n = in.read(b)) > 0) bo.write(b, 0, n);
        return bo.toString("UTF-8");
    }

    static JSONObject post(String path, JSONObject body) throws Exception {
        HttpsURLConnection c = open(path);
        c.setRequestMethod("POST");
        c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/json");
        try (OutputStream o = c.getOutputStream()) { o.write(body.toString().getBytes("UTF-8")); }
        int code = c.getResponseCode();
        if (code != 200) throw new Exception("HTTP " + code);
        try (InputStream in = c.getInputStream()) { return new JSONObject(read(in)); }
    }

    static JSONObject get(String path) throws Exception {
        HttpsURLConnection c = open(path);
        int code = c.getResponseCode();
        if (code != 200) throw new Exception("HTTP " + code);
        try (InputStream in = c.getInputStream()) { return new JSONObject(read(in)); }
    }

    /** Sprache (16 kHz, 16 Bit mono) oder Text an Jarvis, Antwort mit Stimme. */
    static JSONObject talk(byte[] pcm, String text) throws Exception {
        JSONObject b = new JSONObject();
        if (pcm != null) b.put("pcm_b64", Base64.encodeToString(pcm, Base64.NO_WRAP));
        if (text != null) b.put("text", text);
        b.put("speak", true);
        b.put("device", "watch");
        return post("/api/app/talk", b);
    }
}
