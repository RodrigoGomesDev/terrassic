package com.terrassic.client;

import dev.architectury.event.events.client.ClientGuiEvent;
import dev.architectury.event.events.client.ClientTickEvent;
import java.util.Arrays;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;

/**
 * 1.11.2, "Architectury (1.11.2)" in docs/DESEMPENHO_1_11.md: the mod's client ticks in one place. The start and the
 * end of Minecraft.tick call {@link #preTick}/{@link #postTick} straight from mixin/client/ClientTickHubMixin (the spots
 * of Fabric's START/END_CLIENT_TICK and Forge's ClientTickEvent), and the HUD layers share ONE Architectury
 * RENDER_HUD listener (the HUD keeps the loader's own drawing spot). Before, each was its own Architectury listener
 * (16 on CLIENT_POST and 6 on RENDER_HUD: a reflective call each, every tick or frame). The listeners run in the
 * order they were added, which is the order they used to be registered in; the measurement ones (client/dev) are only
 * added when their environment variable is on, as before.
 */
public final class ClientTickHub {
    private static ClientTickEvent.Client[] pre = new ClientTickEvent.Client[0];
    private static ClientTickEvent.Client[] post = new ClientTickEvent.Client[0];
    private static ClientGuiEvent.RenderHud[] hud = new ClientGuiEvent.RenderHud[0];

    private ClientTickHub() {
    }

    /** Was ClientTickEvent.CLIENT_PRE.register. */
    public static synchronized void pre(ClientTickEvent.Client listener) {
        pre = add(pre, listener);
    }

    /** Was ClientTickEvent.CLIENT_POST.register. */
    public static synchronized void post(ClientTickEvent.Client listener) {
        post = add(post, listener);
    }

    /** Was ClientGuiEvent.RENDER_HUD.register. */
    public static synchronized void hud(ClientGuiEvent.RenderHud listener) {
        if (hud.length == 0) {
            ClientGuiEvent.RENDER_HUD.register(ClientTickHub::renderHud);
        }
        hud = add(hud, listener);
    }

    private static <T> T[] add(T[] list, T listener) {
        T[] grown = Arrays.copyOf(list, list.length + 1);
        grown[list.length] = listener;
        return grown;
    }

    public static void preTick(Minecraft mc) {
        ClientTickEvent.Client[] l = pre;
        for (int i = 0; i < l.length; i++) {
            l[i].tick(mc);
        }
    }

    public static void postTick(Minecraft mc) {
        ClientTickEvent.Client[] l = post;
        for (int i = 0; i < l.length; i++) {
            l[i].tick(mc);
        }
    }

    private static void renderHud(GuiGraphics graphics, DeltaTracker delta) {
        ClientGuiEvent.RenderHud[] l = hud;
        for (int i = 0; i < l.length; i++) {
            l[i].renderHud(graphics, delta);
        }
    }
}
