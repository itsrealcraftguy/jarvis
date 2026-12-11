package de.jarvis.watch;

import android.content.Context;
import android.graphics.BlurMaskFilter;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.view.View;

/** Animierter Jarvis-Kern: ruhig atmend, beim Zuhoeren lautstaerkeabhaengig, beim Denken kreisend, beim Sprechen pulsierend. */
class CoreView extends View {
    static final int IDLE = 0, LISTEN = 1, THINK = 2, SPEAK = 3, ERROR = 4;
    private int mode = IDLE;
    private float level = 0f, shown = 0f;
    private final long t0 = System.currentTimeMillis();
    private final Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG), glow = new Paint(Paint.ANTI_ALIAS_FLAG), core = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r = new RectF();
    private String label = "";
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);

    CoreView(Context c) {
        super(c);
        ring.setStyle(Paint.Style.STROKE);
        ring.setStrokeCap(Paint.Cap.ROUND);
        glow.setStyle(Paint.Style.STROKE);
        glow.setMaskFilter(new BlurMaskFilter(18, BlurMaskFilter.Blur.NORMAL));
        setLayerType(LAYER_TYPE_SOFTWARE, null);           // BlurMaskFilter braucht Software-Ebene
        text.setColor(0xFFE6F1FF);
        text.setTextAlign(Paint.Align.CENTER);
        text.setFakeBoldText(true);
    }

    void setMode(int m) { mode = m; invalidate(); }
    int mode() { return mode; }
    void setLevel(float l) { level = Math.max(0f, Math.min(1f, l)); }
    void setLabel(String s) { label = s == null ? "" : s; invalidate(); }

    private int color() {
        switch (mode) {
            case LISTEN: return 0xFF4FC3FF;
            case THINK: return 0xFFB388FF;
            case SPEAK: return 0xFF7FD4FF;
            case ERROR: return 0xFFFF5370;
            default: return 0xFF2E8BC0;
        }
    }

    @Override protected void onDraw(Canvas c) {
        float w = getWidth(), h = getHeight(), cx = w / 2f, cy = h / 2f, R = Math.min(w, h) * 0.24f;
        float t = (System.currentTimeMillis() - t0) / 1000f;
        shown += (level - shown) * 0.25f;
        float pulse;
        switch (mode) {
            case LISTEN: pulse = 1f + shown * 0.35f; break;
            case SPEAK: pulse = 1f + 0.08f * (float) Math.abs(Math.sin(t * 7)); break;
            case THINK: pulse = 1f + 0.03f * (float) Math.sin(t * 3); break;
            default: pulse = 1f + 0.04f * (float) Math.sin(t * 1.6);
        }
        int col = color();
        float rr = R * pulse;

        core.setShader(new RadialGradient(cx, cy, rr, new int[]{0xFFFFFFFF, col, 0x00000000}, new float[]{0f, 0.35f, 1f}, Shader.TileMode.CLAMP));
        c.drawCircle(cx, cy, rr, core);

        glow.setColor(col); glow.setStrokeWidth(10); glow.setAlpha(150);
        c.drawCircle(cx, cy, rr * 1.15f, glow);

        // drei Ringsegmente, die je nach Zustand unterschiedlich schnell kreisen
        float speed = mode == THINK ? 220 : mode == LISTEN ? 90 : mode == SPEAK ? 120 : 25;
        for (int i = 0; i < 3; i++) {
            float rad = R * (1.30f + i * 0.20f);
            r.set(cx - rad, cy - rad, cx + rad, cy + rad);
            ring.setColor(col); ring.setAlpha(220 - i * 60); ring.setStrokeWidth(4 - i);
            float start = (t * speed * (i % 2 == 0 ? 1 : -1) + i * 40) % 360;
            c.drawArc(r, start, 70 + i * 25, false, ring);
            c.drawArc(r, start + 180, 40 + i * 15, false, ring);
        }

        if (!label.isEmpty()) {
            text.setTextSize(R * 0.30f);
            c.drawText(label, cx, cy + R * 0.11f, text);
        }
        postInvalidateOnAnimation();
    }
}
