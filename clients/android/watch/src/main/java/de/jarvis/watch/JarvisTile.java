package de.jarvis.watch;

import androidx.annotation.NonNull;
import androidx.concurrent.futures.CallbackToFutureAdapter;
import androidx.wear.protolayout.ActionBuilders;
import androidx.wear.protolayout.ColorBuilders;
import androidx.wear.protolayout.DimensionBuilders;
import androidx.wear.protolayout.LayoutElementBuilders;
import androidx.wear.protolayout.ModifiersBuilders;
import androidx.wear.protolayout.ResourceBuilders;
import androidx.wear.protolayout.TimelineBuilders;
import androidx.wear.tiles.RequestBuilders;
import androidx.wear.tiles.TileBuilders;
import androidx.wear.tiles.TileService;

import com.google.common.util.concurrent.ListenableFuture;

import org.json.JSONObject;

/** Kachel: Jarvis-Status (PC an/aus, Cloud/Lokal, letzte Meldung) und zwei Tasten: Sprechen, Status. */
public class JarvisTile extends TileService {
    private static final String RES = "1";
    private static final int CYAN = 0xFF4FC3FF, WHITE = 0xFFE6F1FF, GREY = 0xFF7FA8C9, RED = 0xFFFF5370, CHIP = 0xFF0E2A3B;

    @NonNull @Override
    protected ListenableFuture<TileBuilders.Tile> onTileRequest(@NonNull RequestBuilders.TileRequest req) {
        return CallbackToFutureAdapter.getFuture(done -> {
            new Thread(() -> {
                JSONObject s = null;
                try { s = Api.get("/api/watch/tile"); } catch (Exception ignored) { }
                done.set(tile(s));
            }).start();
            return "jarvis-tile";
        });
    }

    @NonNull @Override
    protected ListenableFuture<ResourceBuilders.Resources> onTileResourcesRequest(@NonNull RequestBuilders.ResourcesRequest req) {
        return CallbackToFutureAdapter.getFuture(done -> { done.set(new ResourceBuilders.Resources.Builder().setVersion(RES).build()); return "res"; });
    }

    private TileBuilders.Tile tile(JSONObject s) {
        String line, last = "";
        boolean urgent = false;
        if (s == null) line = "nicht erreichbar";
        else {
            line = "PC " + (s.optBoolean("pc") ? "an" : "aus") + " · " + ("local".equals(s.optString("brain")) ? "Lokal" : "Cloud");
            int vm = s.optInt("vm_new", 0);
            if (vm > 0) line += " · 📼 " + vm;
            last = s.optString("last", "");
            urgent = s.optBoolean("urgent");
        }
        LayoutElementBuilders.Column.Builder col = new LayoutElementBuilders.Column.Builder()
                .setHorizontalAlignment(LayoutElementBuilders.HORIZONTAL_ALIGN_CENTER)
                .addContent(text("J.A.R.V.I.S.", 16, CYAN, true, 1))
                .addContent(space(4))
                .addContent(text(line, 13, s == null ? RED : WHITE, false, 1));
        if (!last.isEmpty()) col.addContent(space(6)).addContent(text(last, 12, urgent ? RED : GREY, false, 3));
        col.addContent(space(10)).addContent(new LayoutElementBuilders.Row.Builder()
                .addContent(chip("Sprechen", "listen"))
                .addContent(new LayoutElementBuilders.Spacer.Builder().setWidth(DimensionBuilders.dp(6)).build())
                .addContent(chip("Status", "status"))
                .build());

        LayoutElementBuilders.Layout layout = new LayoutElementBuilders.Layout.Builder()
                .setRoot(new LayoutElementBuilders.Box.Builder()
                        .setWidth(DimensionBuilders.expand()).setHeight(DimensionBuilders.expand())
                        .setModifiers(new ModifiersBuilders.Modifiers.Builder()
                                .setPadding(new ModifiersBuilders.Padding.Builder().setAll(DimensionBuilders.dp(18)).build()).build())
                        .addContent(col.build()).build())
                .build();
        return new TileBuilders.Tile.Builder()
                .setResourcesVersion(RES)
                .setFreshnessIntervalMillis(15 * 60 * 1000)
                .setTileTimeline(new TimelineBuilders.Timeline.Builder()
                        .addTimelineEntry(new TimelineBuilders.TimelineEntry.Builder().setLayout(layout).build()).build())
                .build();
    }

    private static LayoutElementBuilders.LayoutElement text(String t, float sp, int color, boolean bold, int lines) {
        return new LayoutElementBuilders.Text.Builder()
                .setText(t).setMaxLines(lines)
                .setMultilineAlignment(LayoutElementBuilders.TEXT_ALIGN_CENTER)
                .setOverflow(LayoutElementBuilders.TEXT_OVERFLOW_ELLIPSIZE_END)
                .setFontStyle(new LayoutElementBuilders.FontStyle.Builder()
                        .setSize(DimensionBuilders.sp(sp)).setColor(ColorBuilders.argb(color))
                        .setWeight(bold ? LayoutElementBuilders.FONT_WEIGHT_BOLD : LayoutElementBuilders.FONT_WEIGHT_NORMAL).build())
                .build();
    }

    private static LayoutElementBuilders.LayoutElement space(int dp) {
        return new LayoutElementBuilders.Spacer.Builder().setHeight(DimensionBuilders.dp(dp)).build();
    }

    private LayoutElementBuilders.LayoutElement chip(String label, String action) {
        ActionBuilders.LaunchAction launch = new ActionBuilders.LaunchAction.Builder()
                .setAndroidActivity(new ActionBuilders.AndroidActivity.Builder()
                        .setPackageName(getPackageName()).setClassName(WatchActivity.class.getName())
                        .addKeyToExtraMapping("action", new ActionBuilders.AndroidStringExtra.Builder().setValue(action).build())
                        .build())
                .build();
        return new LayoutElementBuilders.Box.Builder()
                .setWidth(DimensionBuilders.dp(78)).setHeight(DimensionBuilders.dp(36))
                .setModifiers(new ModifiersBuilders.Modifiers.Builder()
                        .setBackground(new ModifiersBuilders.Background.Builder()
                                .setColor(ColorBuilders.argb(CHIP))
                                .setCorner(new ModifiersBuilders.Corner.Builder().setRadius(DimensionBuilders.dp(18)).build()).build())
                        .setClickable(new ModifiersBuilders.Clickable.Builder().setId(action).setOnClick(launch).build())
                        .build())
                .addContent(text(label, 13, CYAN, true, 1))
                .build();
    }
}
