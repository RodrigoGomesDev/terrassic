package com.terrassic.client.dev;

import com.terrassic.config.Eras;
import com.terrassic.entity.DinosaurEntity;
import com.terrassic.entity.SwimmingDinosaur;
import dev.architectury.event.events.client.ClientTickEvent;
import jdk.jfr.Recording;
import jdk.jfr.consumer.RecordedEvent;
import jdk.jfr.consumer.RecordedFrame;
import jdk.jfr.consumer.RecordedStackTrace;
import jdk.jfr.consumer.RecordedThread;
import jdk.jfr.consumer.RecordingFile;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.Difficulty;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPreset;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Development only (TERRASSIC_PERF=1, started from the title screen with no world argument): the cost of the mod with
 * every active species in one place (1.11, docs/DESEMPENHO_1_11.md; a player measured 3.7% with Spark doing just that).
 *
 * <p>A fresh Terrassic world (fixed seed), a creative player hovering over a patch of ground; TERRASSIC_PERF_COUNT (2)
 * of every active species summoned on a grid in front of them, the swimmers in a pool dug beside it. After the warm-up
 * a JFR recording samples every thread every 10 ms for TERRASSIC_PERF_SECONDS (60); the report says what share of the
 * busy time of the server thread and of the render thread had a Terrassic frame on the stack (the same attribution a
 * sampling profiler such as Spark makes for "a mod"), the mean tick time and frame rate, and where inside the mod the
 * samples fall. Writes perf/terrassic_perf_&lt;label&gt;.txt and .jfr in the game directory, then closes the game.
 *
 * <p>1.11.2 ("Pacote de otimização 1.11.2: cliente"): every window also gives frames, render-thread CPU and wall time
 * per frame and the bytes allocated per second (render thread, server thread, all threads; exact counts from the JVM,
 * not samples). TERRASSIC_PERF_SCENE: {@code dense} (the grid above), {@code spread} (the same animals in a wide cone in
 * front of the camera, 10 to 130 blocks away: where the LOD works) or {@code mounted} (the grid, the player riding a
 * tamed T. rex that walks in circles inside the herd). TERRASSIC_PERF_SCREENS=1 then measures 10 s each of the HUD, the
 * Field Notebook, the Pocket Guide and "My dinos" over the same scene. TERRASSIC_PERF_RELOAD=1 first measures, on the
 * title screen, the time from the JVM start, two resource reloads (F3+T) and the heap in use after a GC.
 * TERRASSIC_PERF_SPARK=1 (with -Pspark) runs spark's profiler over the main window and saves its file.
 */
public final class PerfTest {
    private interface Step {
        int run(Minecraft mc);
    }

    private static final Deque<Step> STEPS = new ArrayDeque<>();
    private static final List<String> REPORT = new ArrayList<>();
    private static final List<Double> MSPT = new ArrayList<>();
    private static final List<Integer> FPS = new ArrayList<>();
    private static int wait;
    private static boolean started;
    private static int titleTicks;
    private static boolean measuring;
    private static int measuredTicks;
    private static Recording recording;
    private static long[] cpuStart;
    private static long[] cpuEnd;
    private static int tickStart;
    private static int ticks;

    /** CPU time (ns) of the server thread and of the render thread: what the samples are a share of. */
    private static long[] cpu(Minecraft mc) {
        java.lang.management.ThreadMXBean mx = java.lang.management.ManagementFactory.getThreadMXBean();
        Thread server = mc.getSingleplayerServer().getRunningThread();
        Thread render = Thread.currentThread();
        return new long[]{mx.getThreadCpuTime(server.getId()), mx.getThreadCpuTime(render.getId())};
    }
    private static int cx;
    private static int cz;
    private static int gy;

    // 1.11.2: exact per-window figures (frames, CPU, wall time, allocated bytes)
    private static final String SCENE = env("TERRASSIC_PERF_SCENE", "dense");
    private static int frameLog = -1;
    private static long frames;
    private static long[] win;
    private static java.util.concurrent.CompletableFuture<Void> reloading;
    private static int reloads;
    private static long reloadStart;

    private static long[] snapshot(Minecraft mc) {
        com.sun.management.ThreadMXBean mx = (com.sun.management.ThreadMXBean) java.lang.management.ManagementFactory.getThreadMXBean();
        long render = Thread.currentThread().getId();
        long server = mc.getSingleplayerServer() == null ? -1 : mc.getSingleplayerServer().getRunningThread().getId();
        return new long[]{frames, System.nanoTime(), mx.getThreadCpuTime(render), mx.getThreadAllocatedBytes(render),
                server < 0 ? 0 : mx.getThreadAllocatedBytes(server), allThreads(mx)};
    }

    /** Bytes allocated by the live threads (a thread that ended in the window is missed: few, short ones). */
    private static long allThreads(com.sun.management.ThreadMXBean mx) {
        long sum = 0;
        for (long b : mx.getThreadAllocatedBytes(mx.getAllThreadIds())) {
            sum += Math.max(0, b);
        }
        return sum;
    }

    /** "label: N frames, fps, render ms CPU and wall per frame, MB/s allocated (render, server, all)" since {@code from}. */
    private static String window(Minecraft mc, String label, long[] from) {
        long[] to = snapshot(mc);
        double f = Math.max(1, to[0] - from[0]);
        double s = (to[1] - from[1]) / 1.0E9D;
        return String.format(Locale.ROOT, "window %s: %.0f frames in %.1f s = %.1f fps; render thread %.2f ms CPU, %.2f ms wall per frame; "
                        + "allocated %.1f MB/s render, %.1f MB/s server, %.1f MB/s all threads",
                label, f, s, f / s, (to[2] - from[2]) / 1.0E6D / f, (to[1] - from[1]) / 1.0E6D / f,
                (to[3] - from[3]) / s / 1.0E6D, (to[4] - from[4]) / s / 1.0E6D, (to[5] - from[5]) / s / 1.0E6D);
    }

    private static String heap() {
        System.gc();
        System.gc();
        java.lang.management.MemoryUsage u = java.lang.management.ManagementFactory.getMemoryMXBean().getHeapMemoryUsage();
        return String.format(Locale.ROOT, "heap in use after GC: %.1f MB (committed %.1f MB)", u.getUsed() / 1.0E6D, u.getCommitted() / 1.0E6D);
    }

    /** On the title screen: two resource reloads timed, then the heap; false until done. */
    private static boolean reloadDone(Minecraft mc) {
        if (!"1".equals(env("TERRASSIC_PERF_RELOAD", "0")) || reloads >= 2) {
            return true;
        }
        if (reloading == null) {
            if (reloads == 0) {
                REPORT.add(String.format(Locale.ROOT, "title screen %.1f s after the JVM started; %s",
                        java.lang.management.ManagementFactory.getRuntimeMXBean().getUptime() / 1000.0D, heap()));
            }
            reloadStart = System.nanoTime();
            reloading = mc.reloadResourcePacks();
            return false;
        }
        if (reloading.isDone() && mc.getOverlay() == null) {
            REPORT.add(String.format(Locale.ROOT, "resource reload %d (F3+T): %.2f s; %s", reloads + 1,
                    (System.nanoTime() - reloadStart) / 1.0E9D, heap()));
            reloading = null;
            reloads++;
        }
        return false;
    }

    private PerfTest() {
    }

    public static void init() {
        if (!"1".equals(System.getenv("TERRASSIC_PERF"))) {
            return;
        }
        ClientTickEvent.CLIENT_POST.register(PerfTest::tick);
        plan();
    }

    private static String env(String key, String def) {
        return System.getenv().getOrDefault(key, def);
    }

    private static void tick(Minecraft mc) {
        int log = mc.getFrameTimer().getLogEnd();
        if (frameLog >= 0) {
            frames += Math.floorMod(log - frameLog, 240);
        }
        frameLog = log;
        if (!started) {
            if (mc.screen instanceof TitleScreen && mc.getOverlay() == null && ++titleTicks > 40 && reloadDone(mc)) {
                started = true;
                makeWorld(mc);
            }
            return;
        }
        if (measuring) {
            measuredTicks++;
            if ("mounted".equals(SCENE) && mc.player != null && mc.player.getVehicle() != null) {
                mc.options.keyUp.setDown(true);     // the mount walks in circles inside the herd
                mc.player.setYRot(mc.player.getYRot() + 2.5F);
            }
            alternate(mc);
            if (measuredTicks % 20 == 0) {
                FPS.add(mc.getFps());
            }
            if (measuredTicks % 100 == 0 && mc.getSingleplayerServer() != null) {
                MSPT.add(meanTick(mc.getSingleplayerServer()));
            }
        }
        if (wait > 0) {
            wait--;
            return;
        }
        Step s = STEPS.peek();
        if (s == null) {
            return;
        }
        int w;
        try {
            w = s.run(mc);
        } catch (Throwable e) {
            REPORT.add("STEP FAILED: " + e);
            org.slf4j.LoggerFactory.getLogger("terrassic").error("[perf] step failed", e);
            w = 1;
        }
        if (w < 0) {
            return;
        }
        STEPS.poll();
        wait = w;
    }

    // 1.11, "Modelos" (docs/DESEMPENHO_1_11.md): TERRASSIC_PERF_ALTERNATE=1 switches the cube writer every 5 s during
    // the recording, GeckoLib's own (A) and the lean one with back faces left out (C, client/LeanGeoRenderer), so both
    // are measured on the same scene at the same time; the report gives render-thread CPU and wall time per frame of each
    private static final boolean ALTERNATE = "1".equals(System.getenv("TERRASSIC_PERF_ALTERNATE"));
    private static final double[][] WAYS = new double[2][3];    // [A, C] x [frames, cpu ns, wall ns]
    private static long altCpu;
    private static long altWall;
    private static int altLog;
    private static int altFrames;

    private static void alternate(Minecraft mc) {
        if (!ALTERNATE) {
            return;
        }
        int end = mc.getFrameTimer().getLogEnd();
        altFrames += Math.floorMod(end - altLog, 240);
        altLog = end;
        if (measuredTicks % 100 != 1) {
            return;
        }
        long cpu = java.lang.management.ManagementFactory.getThreadMXBean().getCurrentThreadCpuTime();
        long wall = System.nanoTime();
        if (measuredTicks > 1) {
            int way = com.terrassic.client.LeanGeoRenderer.lean() ? 1 : 0;
            WAYS[way][0] += altFrames;
            WAYS[way][1] += cpu - altCpu;
            WAYS[way][2] += wall - altWall;
        }
        boolean lean = (measuredTicks / 100) % 2 == 1;
        com.terrassic.client.LeanGeoRenderer.setLean(lean);
        com.terrassic.client.LeanGeoRenderer.setBackfaces(lean);
        altCpu = cpu;
        altWall = wall;
        altFrames = 0;
    }

    private static void alternateReport() {
        if (!ALTERNATE) {
            return;
        }
        String[] names = {"A (GeckoLib's cube writer)", "C (lean writer, back faces left out)"};
        for (int i = 0; i < 2; i++) {
            double f = Math.max(1, WAYS[i][0]);
            REPORT.add(String.format(Locale.ROOT, "alternate %s: %.0f frames in %.1f s, %.1f fps, render thread %.2f ms CPU and %.2f ms wall per frame",
                    names[i], WAYS[i][0], WAYS[i][2] / 1.0E9D, WAYS[i][0] / (WAYS[i][2] / 1.0E9D), WAYS[i][1] / 1.0E6D / f, WAYS[i][2] / 1.0E6D / f));
        }
        com.terrassic.client.LeanGeoRenderer.setLean(true);
        com.terrassic.client.LeanGeoRenderer.setBackfaces(true);
    }

    /** The mean of the last 100 server ticks (the server's own ring of tick times), in ms. */
    private static double meanTick(MinecraftServer server) {
        long sum = 0;
        for (long t : server.tickTimes) {
            sum += t;
        }
        return sum / (double) server.tickTimes.length / 1.0E6D;
    }

    private static void makeWorld(Minecraft mc) {
        long seed = Long.parseLong(env("TERRASSIC_PERF_SEED", "20261108"));
        String name = "perf_" + seed;
        deleteTree(new File(mc.gameDirectory, "saves/" + name));
        GameRules rules = new GameRules();
        rules.getRule(GameRules.RULE_DAYLIGHT).set("world".equals(scene()), null);
        rules.getRule(GameRules.RULE_WEATHER_CYCLE).set(false, null);
        LevelSettings settings = new LevelSettings(name, GameType.CREATIVE, false, Difficulty.NORMAL, true, rules,
                WorldDataConfiguration.DEFAULT);
        ResourceKey<WorldPreset> preset = ResourceKey.create(Registries.WORLD_PRESET, new ResourceLocation("terrassic", "terrassic"));
        mc.createWorldOpenFlows().createFreshLevel(name, settings, new WorldOptions(seed, true, false),
                access -> access.registryOrThrow(Registries.WORLD_PRESET).getHolderOrThrow(preset).value().createWorldDimensions());
        REPORT.add("Terrassic performance, scene " + scene() + ", fresh Terrassic world, seed " + seed);
    }

    private static void deleteTree(File f) {
        File[] in = f.listFiles();
        if (in != null) {
            for (File c : in) {
                deleteTree(c);
            }
        }
        f.delete();
    }

    /** Spark's commands from the server console (op level 4, its answers in the log), not from the player. */
    static void serverCommand(Minecraft mc, String c) {
        MinecraftServer server = mc.getSingleplayerServer();
        server.execute(() -> server.getCommands().performPrefixedCommand(server.createCommandSourceStack(), c));
    }

    private static void command(Minecraft mc, String c) {
        mc.player.connection.sendCommand(c);
    }

    private static void plan() {
        int count = Integer.parseInt(env("TERRASSIC_PERF_COUNT", "2"));
        int seconds = Integer.parseInt(env("TERRASSIC_PERF_SECONDS", "60"));
        int warmup = Integer.parseInt(env("TERRASSIC_PERF_WARMUP", "20"));
        // the fresh world's chunks around the player are generated first, so world generation is not in the numbers
        int settle = Integer.parseInt(env("TERRASSIC_PERF_SETTLE", "60"));
        cx = Integer.parseInt(env("TERRASSIC_PERF_X", "260"));
        cz = Integer.parseInt(env("TERRASSIC_PERF_Z", "0"));
        STEPS.add(mc -> mc.level == null || mc.player == null || mc.getSingleplayerServer() == null ? -1 : 200);
        STEPS.add(mc -> {
            for (String c : new String[]{"time set 6000", "weather clear"}) {
                command(mc, c);
            }
            mc.options.hideGui = true;
            mc.player.getAbilities().flying = true;
            command(mc, String.format(Locale.ROOT, "tp @s %d 200 %d", cx, cz));
            return 60;
        });
        STEPS.add(mc -> {
            ServerLevel lv = mc.getSingleplayerServer().overworld();
            if (!lv.hasChunkAt(new BlockPos(cx, 64, cz + 24))) {
                return -1;
            }
            gy = lv.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, cx, cz + 20);
            if ("world".equals(scene())) {
                command(mc, String.format(Locale.ROOT, "tp @s %d %d %d", cx, gy + 12, cz + 20));
                command(mc, "time set " + env("TERRASSIC_PERF_TIME", "9000"));
                REPORT.add(String.format(Locale.ROOT, "place %d %d %d (%s)", cx, gy, cz + 20,
                        lv.getBiome(new BlockPos(cx, gy, cz + 20)).unwrapKey().map(k -> k.location().getPath()).orElse("?")));
                return settle * 20;
            }
            // a clearing for the herd (trees cut, ground levelled) and a pool for the swimmers beside it
            // two halves: one fill takes at most 32768 blocks
            command(mc, String.format(Locale.ROOT, "fill %d %d %d %d %d %d air", cx - 20, gy, cz + 4, cx + 20, gy + 15, cz + 44));
            command(mc, String.format(Locale.ROOT, "fill %d %d %d %d %d %d air", cx - 20, gy + 16, cz + 4, cx + 20, gy + 30, cz + 44));
            command(mc, String.format(Locale.ROOT, "fill %d %d %d %d %d %d grass_block", cx - 20, gy - 1, cz + 4, cx + 20, gy - 1, cz + 44));
            command(mc, String.format(Locale.ROOT, "fill %d %d %d %d %d %d water", cx + 8, gy - 4, cz + 30, cx + 20, gy - 1, cz + 44));
            if ("spread".equals(SCENE)) {
                mc.options.renderDistance().set(Math.max(12, mc.options.renderDistance().get()));
                command(mc, String.format(Locale.ROOT, "tp @s %d %d %d facing %d %d %d", cx, gy + 14, cz - 8, cx, gy, cz + 70));
            } else {
                command(mc, String.format(Locale.ROOT, "tp @s %d %d %d facing %d %d %d", cx, gy + 10, cz - 4, cx, gy, cz + 24));
            }
            BlockPos at = new BlockPos(cx, gy, cz + 20);
            REPORT.add(String.format(Locale.ROOT, "place %d %d %d (%s)", cx, gy, cz + 20,
                    lv.getBiome(at).unwrapKey().map(k -> k.location().getPath()).orElse("?")));
            return settle * 20;
        });
        STEPS.add(mc -> {
            List<String> land = new ArrayList<>();
            List<String> sea = new ArrayList<>();
            ServerLevel lv = mc.getSingleplayerServer().overworld();
            for (EntityType<?> type : BuiltInRegistries.ENTITY_TYPE) {
                ResourceLocation key = BuiltInRegistries.ENTITY_TYPE.getKey(type);
                if (!"terrassic".equals(key.getNamespace()) || !Eras.active(key.getPath())) {
                    continue;
                }
                Entity probe = type.create(mc.level);   // the client level: the server one's random is the server thread's
                if (!(probe instanceof DinosaurEntity)) {
                    continue;
                }
                (probe instanceof SwimmingDinosaur || probe.getType().getCategory().getName().contains("water") ? sea : land)
                        .add(key.toString());
                probe.discard();
            }
            if ("world".equals(scene())) {
                REPORT.add("living world: nothing summoned, the ecosystem fills it");
                return warmup * 20;
            }
            if ("tamed".equals(scene())) {
                // only the tamed ones: no ecosystem around the pen, the wild ones that came already taken away
                command(mc, "gamerule doMobSpawning false");
                command(mc, "kill @e[type=!player]");
                tamedPen(mc, land);
                return warmup * 20;
            }
            int n = 0;
            if ("spread".equals(SCENE)) {
                // a wide cone in front of the camera, 10 to 130 blocks away, on the ground wherever it is
                int total = land.size() * count;
                List<int[]> at = new ArrayList<>();
                List<String> ids = new ArrayList<>();
                java.util.Random r = new java.util.Random(20261126L);
                for (String id : land) {
                    for (int c = 0; c < count; c++, n++) {
                        double dist = 10.0D + 120.0D * (n + 0.5D) / total;
                        double ang = Math.toRadians(-45.0D + 90.0D * r.nextDouble());
                        at.add(new int[]{cx + (int) Math.round(Math.sin(ang) * dist), cz - 8 + (int) Math.round(Math.cos(ang) * dist)});
                        ids.add(id);
                    }
                }
                net.minecraft.server.MinecraftServer server = mc.getSingleplayerServer();
                server.execute(() -> {
                    for (int i = 0; i < at.size(); i++) {
                        int[] p = at.get(i);
                        int y = lv.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, p[0], p[1]);
                        server.getCommands().performPrefixedCommand(server.createCommandSourceStack().withSuppressedOutput(),
                                String.format(Locale.ROOT, "summon %s %d %d %d", ids.get(i), p[0], y, p[1]));
                    }
                });
            } else {
                for (String id : land) {
                    for (int c = 0; c < count; c++, n++) {
                        int x = cx - 18 + (n % 12) * 3;
                        int z = cz + 6 + (n / 12) * 4;
                        command(mc, String.format(Locale.ROOT, "summon %s %d %d %d", id, x, gy, z));
                    }
                }
            }
            if ("mounted".equals(SCENE)) {
                // a tamed, saddled T. rex in the middle of the herd, the player on its back
                net.minecraft.server.MinecraftServer server = mc.getSingleplayerServer();
                java.util.UUID me = mc.player.getUUID();
                server.execute(() -> {
                    net.minecraft.server.level.ServerPlayer sp = server.getPlayerList().getPlayer(me);
                    Entity e = BuiltInRegistries.ENTITY_TYPE.get(new ResourceLocation("terrassic", "tyrannosaurus")).create(lv);
                    if (sp == null || !(e instanceof DinosaurEntity d)) {
                        return;
                    }
                    d.moveTo(cx, gy, cz + 14, 0.0F, 0.0F);
                    lv.addFreshEntity(d);
                    d.tameBy(sp);
                    d.setSaddled(true);
                    sp.getAbilities().flying = false;
                    sp.startRiding(d, true);
                });
            }
            int m = 0;
            for (String id : sea) {
                for (int c = 0; c < count; c++, m++) {
                    command(mc, String.format(Locale.ROOT, "summon %s %d %d %d", id, cx + 10 + (m % 5) * 2, gy - 2, cz + 32 + (m / 5) * 2));
                }
            }
            REPORT.add("species: " + land.size() + " on land " + land + ", " + sea.size() + " in the pool " + sea + "; " + count + " of each");
            return warmup * 20;
        });
        STEPS.add(mc -> {
            // spark swallows the first command it gets (its lazy start): a harmless one first, the profiler 5 s later
            if (spark()) {
                serverCommand(mc, "spark");
            }
            return 100;
        });
        STEPS.add(mc -> {
            REPORT.add("at the start of the recording: " + census(mc));
            Screenshot.grab(mc.gameDirectory, "perf_scene_" + label() + ".png", mc.getMainRenderTarget(), msg -> {
            });
            if (spark()) {
                serverCommand(mc, "spark profiler start --force-java-sampler");
            }
            GenPerfTest.startCounting(mc);
            recording = new Recording();
            recording.enable("jdk.ExecutionSample").withPeriod(Duration.ofMillis(10));
            recording.enable("jdk.GarbageCollection");
            recording.enable("jdk.ObjectAllocationSample").with("throttle", "1000/s");
            recording.start();
            if ("1".equals(env("TERRASSIC_PERF_SPARK", "0"))) {
                command(mc, "spark profiler start --thread *");
            }
            win = snapshot(mc);
            cpuStart = cpu(mc);
            tickStart = mc.getSingleplayerServer().getTickCount();
            measuring = true;
            return seconds * 20;
        });
        STEPS.add(mc -> {
            measuring = false;
            recording.stop();
            REPORT.add(window(mc, "main (" + SCENE + ")", win));
            mc.options.keyUp.setDown(false);
            if ("1".equals(env("TERRASSIC_PERF_SPARK", "0"))) {
                command(mc, "spark profiler stop --save-to-file");
            }
            cpuEnd = cpu(mc);
            ticks = mc.getSingleplayerServer().getTickCount() - tickStart;
            REPORT.add("at the end of the recording: " + census(mc));
            REPORT.add("custom payload packets to the client in the window (GeckoLib animations, the mod's own):");
            REPORT.addAll(GenPerfTest.stopCounting(Double.parseDouble(env("TERRASSIC_PERF_SECONDS", "60"))));
            if (spark()) {
                serverCommand(mc, "spark profiler stop --save-to-file");
            }
            alternateReport();
            try {
                Path dir = new File(mc.gameDirectory, "perf").toPath();
                Files.createDirectories(dir);
                Path jfr = dir.resolve("terrassic_perf_" + label() + ".jfr");
                recording.dump(jfr);
                recording.close();
                analyse(jfr);
            } catch (Exception e) {
                org.slf4j.LoggerFactory.getLogger("terrassic").error("[perf] report", e);
            }
            REPORT.add(heap());
            return 100;
        });
        if ("1".equals(env("TERRASSIC_PERF_SCREENS", "0"))) {
            String[] screens = {"hud", "notebook", "guide", "mydinos"};
            for (String name : screens) {
                STEPS.add(mc -> {
                    mc.options.hideGui = false;
                    switch (name) {
                        case "notebook" -> mc.setScreen(new com.terrassic.client.NotebookScreen("guide"));
                        case "guide" -> mc.setScreen(new com.terrassic.client.PocketGuideScreen(""));
                        case "mydinos" -> mc.setScreen(new com.terrassic.client.MyDinosScreen());
                        default -> mc.setScreen(null);
                    }
                    return 60;  // the screen settles (first frames, fonts)
                });
                STEPS.add(mc -> {
                    win = snapshot(mc);
                    return 200;
                });
                STEPS.add(mc -> {
                    REPORT.add(window(mc, "screen " + name, win));
                    mc.setScreen(null);
                    return 1;
                });
            }
        }
        STEPS.add(mc -> {
            try {
                Path dir = new File(mc.gameDirectory, "perf").toPath();
                Files.write(dir.resolve("terrassic_perf_" + label() + ".txt"), REPORT, StandardCharsets.UTF_8);
            } catch (Exception e) {
                org.slf4j.LoggerFactory.getLogger("terrassic").error("[perf] report", e);
            }
            return spark() ? 200 : 1;     // spark writes its file
        });
        STEPS.add(mc -> {
            mc.stop();
            return 1;
        });
    }

    /** crowd (default: every active species in one place), world (one player in a living world, the ecosystem
     *  fills it; day turns to night during the recording) or tamed (40 tamed animals in a pen: sitting, following,
     *  wandering, one ridden). Server optimisation package 1.11.2, docs/DESEMPENHO_1_11.md. */
    private static String scene() {
        return env("TERRASSIC_PERF_SCENE", "crowd");
    }

    private static boolean spark() {
        return "1".equals(env("TERRASSIC_PERF_SPARK", "0"));
    }

    /** 40 tamed animals of the land species around the player, a third sitting, a third following, a third told to
     *  wander; the player rides the first saddled one. Runs on the server thread. */
    private static void tamedPen(Minecraft mc, List<String> land) {
        MinecraftServer server = mc.getSingleplayerServer();
        java.util.UUID id = mc.player.getUUID();
        int total = Integer.parseInt(env("TERRASSIC_PERF_TAMED", "40"));
        server.execute(() -> {
            ServerLevel lv = server.overworld();
            net.minecraft.server.level.ServerPlayer p = server.getPlayerList().getPlayer(id);
            boolean ridden = false;
            int sit = 0;
            int follow = 0;
            int wander = 0;
            for (int n = 0; n < total; n++) {
                EntityType<?> type = BuiltInRegistries.ENTITY_TYPE.get(new ResourceLocation(land.get(n % land.size())));
                Entity e = type.create(lv);
                if (!(e instanceof DinosaurEntity d)) {
                    continue;
                }
                d.moveTo(cx - 18 + (n % 10) * 4 + 0.5D, gy, cz + 8 + (n / 10) * 8 + 0.5D, 0, 0);
                d.finalizeSpawn(lv, lv.getCurrentDifficultyAt(d.blockPosition()), net.minecraft.world.entity.MobSpawnType.COMMAND, null, null);
                lv.addFreshEntity(d);
                d.tameBy(p);
                if (!ridden && d.isRideable() && !d.isBaby()) {
                    d.setSaddled(true);
                    d.setOrderedToSit(false);
                    p.startRiding(d, true);
                    ridden = true;
                } else if (n % 3 == 0) {
                    d.setOrderedToSit(true);
                    sit++;
                } else if (n % 3 == 1) {
                    d.setOrderedToSit(false);
                    follow++;
                } else {
                    d.wanderHere();
                    wander++;
                }
            }
            REPORT.add("tamed pen: " + total + " animals, " + sit + " sitting, " + follow + " following, " + wander + " wandering, ridden " + ridden);
        });
    }

    private static String label() {
        return env("TERRASSIC_PERF_LABEL", "run");
    }

    private static String census(Minecraft mc) {
        ServerLevel lv = mc.getSingleplayerServer().overworld();
        int dinos = 0;
        int all = 0;
        for (Entity e : lv.getAllEntities()) {
            all++;
            if (e instanceof DinosaurEntity) {
                dinos++;
            }
        }
        return dinos + " Terrassic animals of " + all + " entities on the server, " + mc.level.getEntityCount() + " on the client";
    }

    private static boolean ours(RecordedFrame f) {
        if (!f.isJavaFrame()) {
            return false;
        }
        String type = f.getMethod().getType().getName();
        if (type.startsWith("com.terrassic.client.dev.")) {
            return false;   // this measurement itself (the recording is stopped and read in a step of PerfTest)
        }
        // mixin handlers are merged into the vanilla class with the mod id in their name
        return type.startsWith("com.terrassic.") || f.getMethod().getName().contains("$terrassic$");
    }

    private static String name(RecordedFrame f) {
        String type = f.getMethod().getType().getName();
        return type.substring(type.lastIndexOf('.') + 1) + "." + f.getMethod().getName();
    }

    /** Reads the recording back: for each thread of interest, its samples, the ones with a Terrassic frame, and where. */
    private static void analyse(Path jfr) throws Exception {
        String[] threads = {"Server thread", "Render thread"};
        Map<String, int[]> totals = new HashMap<>();
        Map<String, Map<String, Integer>> inner = new HashMap<>();
        Map<String, Map<String, Integer>> outer = new HashMap<>();
        Map<String, Map<String, Integer>> leaf = new HashMap<>();
        int gcs = 0;
        double gcMs = 0;
        Map<String, Map<String, Long>> alloc = new HashMap<>();
        Map<String, long[]> allocTotal = new HashMap<>();
        for (RecordedEvent e : RecordingFile.readAllEvents(jfr)) {
            String type = e.getEventType().getName();
            if ("jdk.GarbageCollection".equals(type)) {
                gcs++;
                gcMs += e.getDuration("sumOfPauses").toNanos() / 1.0E6D;
                continue;
            }
            if ("jdk.ObjectAllocationSample".equals(type)) {
                RecordedThread at = e.getThread("eventThread");
                String an = at == null ? "" : at.getJavaName();
                if (!"Server thread".equals(an) && !"Render thread".equals(an)) {
                    continue;
                }
                long w = e.getLong("weight");
                long[] tw = allocTotal.computeIfAbsent(an, k -> new long[2]);
                tw[0] += w;
                RecordedStackTrace ast = e.getStackTrace();
                if (ast != null) {
                    for (RecordedFrame f : ast.getFrames()) {
                        if (ours(f)) {
                            tw[1] += w;
                            alloc.computeIfAbsent(an, k -> new HashMap<>()).merge(name(f) + " (" + e.getClass("objectClass").getName() + ")", w, Long::sum);
                            break;
                        }
                    }
                }
                continue;
            }
            if (!"jdk.ExecutionSample".equals(type)) {
                continue;
            }
            RecordedThread t = e.getThread("sampledThread");
            String tn = t == null ? "" : t.getJavaName();
            String key = null;
            for (String want : threads) {
                if (want.equals(tn)) {
                    key = want;
                }
            }
            if (key == null) {
                continue;
            }
            int[] tot = totals.computeIfAbsent(key, k -> new int[3]);
            tot[0]++;
            RecordedStackTrace st = e.getStackTrace();
            if (st == null) {
                continue;
            }
            if (st.isTruncated()) {
                tot[2]++;
            }
            List<RecordedFrame> frames = st.getFrames();
            RecordedFrame first = null;
            RecordedFrame last = null;
            for (RecordedFrame f : frames) {
                if (ours(f)) {
                    if (first == null) {
                        first = f;
                    }
                    last = f;
                }
            }
            if (first != null) {
                tot[1]++;
                inner.computeIfAbsent(key, k -> new HashMap<>()).merge(name(first), 1, Integer::sum);
                outer.computeIfAbsent(key, k -> new HashMap<>()).merge(name(last), 1, Integer::sum);
                if (!frames.isEmpty()) {
                    leaf.computeIfAbsent(key, k -> new HashMap<>()).merge(name(frames.get(0)), 1, Integer::sum);
                }
            }
        }
        double mspt = MSPT.stream().mapToDouble(Double::doubleValue).average().orElse(0);
        double fps = FPS.stream().mapToInt(Integer::intValue).average().orElse(0);
        REPORT.add(String.format(Locale.ROOT, "server: mean tick %.2f ms over %d windows of 100 ticks %s", mspt, MSPT.size(), fmt(MSPT)));
        REPORT.add(String.format(Locale.ROOT, "client: mean %.0f fps (%s)", fps, FPS));
        REPORT.add(String.format(Locale.ROOT, "GC: %d collections, %.0f ms of pauses", gcs, gcMs));
        for (String key : threads) {
            int[] tot = totals.getOrDefault(key, new int[3]);
            double share = tot[0] == 0 ? 0 : 100.0D * tot[1] / tot[0];
            REPORT.add("");
            REPORT.add(String.format(Locale.ROOT, "== %s: %d samples, %d with a Terrassic frame = %.2f%% (%d truncated stacks)",
                    key, tot[0], tot[1], share, tot[2]));
            int which = "Server thread".equals(key) ? 0 : 1;
            double cpuMs = cpuStart == null ? 0 : (cpuEnd[which] - cpuStart[which]) / 1.0E6D;
            if (which == 0) {
                double perTick = cpuMs / Math.max(1, ticks);
                REPORT.add(String.format(Locale.ROOT, "   server thread CPU %.0f ms over %d ticks = %.2f ms/tick; mod ~ %.3f ms/tick = %.2f%% of the 50 ms budget",
                        cpuMs, ticks, perTick, perTick * share / 100.0D, perTick * share / 100.0D / 50.0D * 100.0D));
            } else {
                REPORT.add(String.format(Locale.ROOT, "   render thread CPU %.0f ms; mod ~ %.0f ms = %.1f ms per second",
                        cpuMs, cpuMs * share / 100.0D, cpuMs * share / 100.0D / Double.parseDouble(env("TERRASSIC_PERF_SECONDS", "60"))));
            }
            top(key, "innermost Terrassic frame", inner.get(key), tot[0]);
            top(key, "outermost Terrassic frame", outer.get(key), tot[0]);
            top(key, "leaf frame of the Terrassic samples", leaf.get(key), tot[0]);
            long[] tw = allocTotal.getOrDefault(key, new long[2]);
            double secs = Double.parseDouble(env("TERRASSIC_PERF_SECONDS", "60"));
            REPORT.add(String.format(Locale.ROOT, "  allocation (sampled weight): %.0f MB/s on this thread, %.0f MB/s with a Terrassic frame",
                    tw[0] / secs / 1.0E6D, tw[1] / secs / 1.0E6D));
            Map<String, Long> am = alloc.get(key);
            if (am != null) {
                am.entrySet().stream().sorted((a, b) -> Long.compare(b.getValue(), a.getValue())).limit(15)
                        .forEach(en -> REPORT.add(String.format(Locale.ROOT, "    %8.1f MB/s  %s", en.getValue() / secs / 1.0E6D, en.getKey())));
            }
        }
    }

    private static String fmt(List<Double> v) {
        StringBuilder b = new StringBuilder("[");
        for (double d : v) {
            b.append(String.format(Locale.ROOT, "%.1f ", d));
        }
        return b.toString().trim() + "]";
    }

    private static void top(String thread, String what, Map<String, Integer> counts, int total) {
        if (counts == null) {
            return;
        }
        REPORT.add("  " + what + ":");
        counts.entrySet().stream().sorted((a, b) -> b.getValue() - a.getValue()).limit(30)
                .forEach(en -> REPORT.add(String.format(Locale.ROOT, "    %6.2f%%  %5d  %s", 100.0D * en.getValue() / Math.max(1, total),
                        en.getValue(), en.getKey())));
    }
}
