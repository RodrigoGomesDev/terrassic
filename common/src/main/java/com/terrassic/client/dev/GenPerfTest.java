package com.terrassic.client.dev;

import com.terrassic.entity.DinosaurEntity;
import dev.architectury.event.EventResult;
import dev.architectury.event.events.client.ClientTickEvent;
import dev.architectury.event.events.common.EntityEvent;
import dev.architectury.event.events.common.TickEvent;
import io.netty.channel.ChannelDuplexHandler;
import io.netty.channel.ChannelHandlerContext;
import jdk.jfr.Recording;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.protocol.game.ClientboundCustomPayloadPacket;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.Difficulty;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.chunk.LevelChunk;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPreset;

import java.io.File;
import java.lang.management.ManagementFactory;
import java.lang.management.ThreadInfo;
import java.lang.management.ThreadMXBean;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.LongAdder;

/**
 * Development only (TERRASSIC_GENPERF=1, started from the title screen): the cost of world generation while a player
 * explores new chunks without stopping, as on an elytra (1.12, docs/DESEMPENHO_1_11.md "Geração de mundo"; a player saw
 * spark give ~40% to Architectury and ~40% to Terrassic while generating a new world with a terrain mod).
 *
 * <p>A fresh world (TERRASSIC_GENPERF_PRESET: terrassic or normal; fixed seed), a creative player carried by the server
 * TERRASSIC_GENPERF_SPEED (1.6) blocks a tick along +X, 40 blocks over the ground, for TERRASSIC_GENPERF_SECONDS (150)
 * after a warm-up. A JFR recording samples every thread every 10 ms (tools/validation/genperf_report.py reads it: the
 * server thread and the Worker-Main threads, split into Architectury, Terrassic and vanilla, and who calls Architectury);
 * the report also has the CPU time of each group of threads, how many times the busy Architectury events fired and the
 * mod's packets by channel. TERRASSIC_GENPERF_SPARK=1 also runs spark's profiler on the same window (when spark is in
 * the dev client, -Pspark) and saves its profile to a file. Writes perf/terrassic_genperf_&lt;label&gt;.txt and .jfr.
 */
public final class GenPerfTest {
    private static final Map<String, LongAdder> COUNTS = new ConcurrentHashMap<>();
    private static final Map<String, long[]> PACKETS = new ConcurrentHashMap<>();
    private static final List<String> REPORT = new ArrayList<>();
    private static boolean started;
    private static int titleTicks;
    private static int phase;
    private static int wait;
    private static boolean counting;
    private static Recording recording;
    private static Map<Long, long[]> cpuStart;
    private static Map<Long, String> names;
    private static long wallStart;
    private static int tickStart;
    private static double x;
    private static double y;
    private static double z;
    private static double flown;
    private static int flightTicks;
    private static int stalled;
    private static final int LEAD = Integer.parseInt(System.getenv().getOrDefault("TERRASSIC_GENPERF_LEAD", "48"));

    private GenPerfTest() {
    }

    private static String env(String key, String def) {
        return System.getenv().getOrDefault(key, def);
    }

    private static void count(String what) {
        if (counting) {
            COUNTS.computeIfAbsent(what, k -> new LongAdder()).increment();
        }
    }

    public static void init() {
        if (!"1".equals(System.getenv("TERRASSIC_GENPERF"))) {
            return;
        }
        ClientTickEvent.CLIENT_POST.register(GenPerfTest::tick);
        // one listener more on each busy event, the same before and after: how many times each one fires
        TickEvent.SERVER_LEVEL_POST.register(level -> count("TickEvent.SERVER_LEVEL_POST"));
        TickEvent.SERVER_POST.register(server -> count("TickEvent.SERVER_POST"));
        TickEvent.PLAYER_POST.register(player -> count("TickEvent.PLAYER_POST (" + (player.level().isClientSide ? "client" : "server") + ")"));
        EntityEvent.ADD.register((entity, level) -> {
            count("EntityEvent.ADD (" + (level.isClientSide ? "client" : "server") + (entity instanceof DinosaurEntity ? ", Terrassic animal" : "") + ")");
            return EventResult.pass();
        });
        EntityEvent.LIVING_HURT.register((entity, source, amount) -> {
            count("EntityEvent.LIVING_HURT");
            return EventResult.pass();
        });
    }

    private static void tick(Minecraft mc) {
        if (!started) {
            if (mc.screen instanceof TitleScreen && mc.getOverlay() == null && ++titleTicks > 40) {
                started = true;
                makeWorld(mc);
            }
            return;
        }
        if (counting) {
            fly(mc);
        }
        if (wait > 0) {
            wait--;
            return;
        }
        MinecraftServer server = mc.getSingleplayerServer();
        switch (phase) {
            case 0 -> {
                if (mc.level == null || mc.player == null || server == null) {
                    return;
                }
                mc.options.hideGui = true;
                mc.player.getAbilities().flying = true;
                listenToPackets(mc);
                x = mc.player.getX();
                z = mc.player.getZ();
                y = mc.player.getY() + 40.0D;
                mc.player.connection.sendCommand("gamerule doDaylightCycle false");
                mc.player.connection.sendCommand("time set 6000");
                phase = 1;
                wait = 20 * Integer.parseInt(env("TERRASSIC_GENPERF_WARMUP", "30"));
                if ("1".equals(env("TERRASSIC_GENPERF_SPARK", "0"))) {
                    PerfTest.serverCommand(mc, "spark");   // spark swallows its first command
                }
            }
            case 1 -> {
                start(mc);
                phase = 2;
                wait = 20 * Integer.parseInt(env("TERRASSIC_GENPERF_SECONDS", "150"));
            }
            case 2 -> {
                stop(mc);
                phase = 3;
                wait = 100;     // spark writes its file
            }
            case 3 -> {
                phase = 4;
                mc.stop();
            }
            default -> {
            }
        }
    }

    private static void makeWorld(Minecraft mc) {
        long seed = Long.parseLong(env("TERRASSIC_GENPERF_SEED", "20261126"));
        String preset = env("TERRASSIC_GENPERF_PRESET", "terrassic");
        String name = "genperf_" + preset + "_" + seed;
        PerfTestFiles.deleteTree(new File(mc.gameDirectory, "saves/" + name));
        GameRules rules = new GameRules();
        rules.getRule(GameRules.RULE_DAYLIGHT).set(false, null);
        rules.getRule(GameRules.RULE_WEATHER_CYCLE).set(false, null);
        LevelSettings settings = new LevelSettings(name, GameType.CREATIVE, false, Difficulty.NORMAL, true, rules,
                WorldDataConfiguration.DEFAULT);
        ResourceLocation id = "normal".equals(preset) ? new ResourceLocation("minecraft", "normal") : new ResourceLocation("terrassic", "terrassic");
        ResourceKey<WorldPreset> key = ResourceKey.create(Registries.WORLD_PRESET, id);
        mc.createWorldOpenFlows().createFreshLevel(name, settings, new WorldOptions(seed, true, false),
                access -> access.registryOrThrow(Registries.WORLD_PRESET).getHolderOrThrow(key).value().createWorldDimensions());
        REPORT.add("Terrassic world generation: fresh world " + id + ", seed " + seed + ", flying +X at "
                + env("TERRASSIC_GENPERF_SPEED", "1.6") + " blocks/tick, view distance " + mc.options.renderDistance().get()
                + ", simulation distance " + mc.options.simulationDistance().get());
    }

    /** PerfTest: count the custom payloads from now on (the counter of this test, on PerfTest's window). */
    static void startCounting(Minecraft mc) {
        listenToPackets(mc);
        PACKETS.clear();
        counting = true;
    }

    /** PerfTest: stop counting; one line per channel, per second of the window. */
    static List<String> stopCounting(double seconds) {
        counting = false;
        List<String> out = new ArrayList<>();
        new TreeMap<>(PACKETS).forEach((k, v) -> out.add(String.format(Locale.ROOT, "  %-40s %7d packets = %6.1f/s, %9d bytes", k, v[0], v[0] / seconds, v[1])));
        return out;
    }

    /** The mod's packets (custom payloads) the client gets, by channel: how many and how many bytes. */
    private static void listenToPackets(Minecraft mc) {
        if (mc.getConnection() == null) {
            return;
        }
        io.netty.channel.Channel ch = null;
        for (java.lang.reflect.Field f : net.minecraft.network.Connection.class.getDeclaredFields()) {
            if (f.getType() == io.netty.channel.Channel.class) {
                try {
                    f.setAccessible(true);
                    ch = (io.netty.channel.Channel) f.get(mc.getConnection().getConnection());
                } catch (ReflectiveOperationException e) {
                    return;
                }
            }
        }
        if (ch == null || ch.pipeline().get("terrassic_genperf") != null) {
            return;
        }
        ch.pipeline().addBefore("packet_handler", "terrassic_genperf", new ChannelDuplexHandler() {
            @Override
            public void channelRead(ChannelHandlerContext ctx, Object msg) throws Exception {
                if (counting && msg instanceof ClientboundCustomPayloadPacket p) {
                    long[] c = PACKETS.computeIfAbsent(p.getIdentifier().toString(), k -> new long[2]);
                    synchronized (c) {
                        c[0]++;
                        c[1] += p.getData().readableBytes();
                    }
                }
                super.channelRead(ctx, msg);
            }
        });
    }

    /** The server carries the player on: like an elytra, 40 blocks over the ground where it is known, never forcing a chunk. */
    private static void fly(Minecraft mc) {
        MinecraftServer server = mc.getSingleplayerServer();
        if (server == null) {
            return;
        }
        double speed = Double.parseDouble(env("TERRASSIC_GENPERF_SPEED", "1.6"));
        server.execute(() -> {
            ServerPlayer p = server.getPlayerList().getPlayers().isEmpty() ? null : server.getPlayerList().getPlayers().get(0);
            if (p == null) {
                return;
            }
            ServerLevel level = p.serverLevel();
            flightTicks++;
            // as fast as the generator allows: a step only when the ground LEAD blocks ahead is already generated, so
            // the generator always has the frontier to work on and vanilla's own player tick never waits for a chunk
            // (an elytra outrunning generation makes the server thread wait in vanilla code and hides everything else)
            int ahead = (int) Math.floor(x + speed + LEAD);
            if (level.getChunkSource().getChunkNow(ahead >> 4, (int) Math.floor(z) >> 4) == null) {
                stalled++;
                return;
            }
            x += speed;
            flown += speed;
            int bx = (int) Math.floor(x);
            int bz = (int) Math.floor(z);
            LevelChunk chunk = level.getChunkSource().getChunkNow(bx >> 4, bz >> 4);
            if (chunk != null) {
                int ground = chunk.getHeight(Heightmap.Types.MOTION_BLOCKING, bx & 15, bz & 15);
                y = Math.max(y - 1.0D, ground + 40.0D);
            }
            p.teleportTo(level, x, y, z, -90.0F, 20.0F);
            p.getAbilities().flying = true;
        });
    }

    private static Map<Long, long[]> threadCpu() {
        ThreadMXBean mx = ManagementFactory.getThreadMXBean();
        Map<Long, long[]> out = new HashMap<>();
        for (ThreadInfo info : mx.getThreadInfo(mx.getAllThreadIds())) {
            if (info == null) {
                continue;
            }
            long cpu = mx.getThreadCpuTime(info.getThreadId());
            out.put(info.getThreadId(), new long[]{cpu});
            names.put(info.getThreadId(), info.getThreadName());
        }
        return out;
    }

    private static String group(String thread) {
        if (thread.startsWith("Worker-Main")) {
            return "Worker-Main (geração)";
        }
        if (thread.equals("Server thread") || thread.equals("Render thread")) {
            return thread;
        }
        if (thread.contains("IO") || thread.startsWith("Chunk") || thread.startsWith("Light") || thread.contains("light")) {
            return "IO e luz";
        }
        return "outras";
    }

    private static void start(Minecraft mc) {
        names = new HashMap<>();
        COUNTS.clear();
        PACKETS.clear();
        if ("1".equals(env("TERRASSIC_GENPERF_SPARK", "0"))) {
            PerfTest.serverCommand(mc, "spark profiler start --force-java-sampler --thread *");
        }
        recording = new Recording();
        recording.enable("jdk.ExecutionSample").withPeriod(Duration.ofMillis(10));
        recording.enable("jdk.GarbageCollection");
        recording.start();
        cpuStart = threadCpu();
        wallStart = System.nanoTime();
        tickStart = mc.getSingleplayerServer().getTickCount();
        counting = true;
        startWallSampler(mc.getSingleplayerServer().getRunningThread());
        REPORT.add("at the start: " + census(mc.getSingleplayerServer()));
    }

    private static void stop(Minecraft mc) {
        counting = false;
        recording.stop();
        sampling = false;
        Map<Long, long[]> cpuEnd = threadCpu();
        double wall = (System.nanoTime() - wallStart) / 1.0E9D;
        MinecraftServer server = mc.getSingleplayerServer();
        int ticks = server.getTickCount() - tickStart;
        if ("1".equals(env("TERRASSIC_GENPERF_SPARK", "0"))) {
            PerfTest.serverCommand(mc, "spark profiler stop --save-to-file");
        }
        REPORT.add("at the end: " + census(server));
        REPORT.add(String.format(Locale.ROOT, "window %.1f s, %d server ticks (%.1f TPS), flown %.0f blocks in %d flight ticks (%d waiting for the ground %d blocks ahead) = %.1f blocks/s",
                wall, ticks, ticks / wall, flown, flightTicks, stalled, LEAD, flown / wall));
        Map<String, Double> byGroup = new TreeMap<>();
        for (Map.Entry<Long, long[]> e : cpuEnd.entrySet()) {
            long before = cpuStart.containsKey(e.getKey()) ? cpuStart.get(e.getKey())[0] : 0L;
            if (e.getValue()[0] < 0 || before < 0) {
                continue;
            }
            byGroup.merge(group(names.getOrDefault(e.getKey(), "?")), (e.getValue()[0] - before) / 1.0E6D, Double::sum);
        }
        REPORT.add("CPU by thread group in the window (threads alive at the end):");
        byGroup.forEach((g, ms) -> REPORT.add(String.format(Locale.ROOT, "  %-24s %9.0f ms = %5.1f ms per second%s", g, ms, ms / wall,
                "Server thread".equals(g) ? String.format(Locale.ROOT, " = %.2f ms/tick", ms / Math.max(1, ticks)) : "")));
        REPORT.add("Architectury events fired in the window (counted by one extra listener each):");
        new TreeMap<>(COUNTS).forEach((k, v) -> REPORT.add(String.format(Locale.ROOT, "  %-56s %9d = %8.1f per second", k, v.sum(), v.sum() / wall)));
        REPORT.add("custom payload packets to the client in the window:");
        new TreeMap<>(PACKETS).forEach((k, v) -> REPORT.add(String.format(Locale.ROOT, "  %-40s %7d packets, %9d bytes", k, v[0], v[1])));
        try {
            Path dir = new File(mc.gameDirectory, "perf").toPath();
            Files.createDirectories(dir);
            String label = env("TERRASSIC_GENPERF_LABEL", "run");
            recording.dump(dir.resolve("terrassic_genperf_" + label + ".jfr"));
            recording.close();
            Files.write(dir.resolve("terrassic_genperf_" + label + ".txt"), REPORT, StandardCharsets.UTF_8);
            List<String> stacks = new ArrayList<>();
            synchronized (WALL) {
                WALL.forEach((k, v) -> stacks.add(v[0] + "\t" + k));
            }
            Files.write(dir.resolve("terrassic_genperf_" + label + ".wall.txt"), stacks, StandardCharsets.UTF_8);
        } catch (Exception e) {
            org.slf4j.LoggerFactory.getLogger("terrassic").error("[genperf] report", e);
        }
    }

    // Wall-clock samples of the server thread, running or waiting (what spark's sampler sees: a tick blocked while a
    // chunk is generated for it counts for whoever asked for the chunk; JFR's execution samples leave waits out)
    private static final Map<String, long[]> WALL = new HashMap<>();
    private static volatile boolean sampling;

    private static void startWallSampler(Thread server) {
        sampling = true;
        Thread t = new Thread(() -> {
            while (sampling) {
                StackTraceElement[] st = server.getStackTrace();
                StringBuilder b = new StringBuilder(server.getState().name());
                for (StackTraceElement e : st) {
                    b.append(';').append(e.getClassName()).append('.').append(e.getMethodName());
                }
                synchronized (WALL) {
                    WALL.computeIfAbsent(b.toString(), k -> new long[1])[0]++;
                }
                try {
                    Thread.sleep(10L);
                } catch (InterruptedException e) {
                    return;
                }
            }
        }, "terrassic-genperf-sampler");
        t.setDaemon(true);
        t.start();
    }

    private static String census(MinecraftServer server) {
        ServerLevel lv = server.overworld();
        int dinos = 0;
        int all = 0;
        for (Entity e : lv.getAllEntities()) {
            all++;
            if (e instanceof DinosaurEntity) {
                dinos++;
            }
        }
        return dinos + " Terrassic animals of " + all + " entities, " + lv.getChunkSource().getLoadedChunksCount() + " chunks loaded";
    }

    /** Small file helper (the same as PerfTest's). */
    private static final class PerfTestFiles {
        static void deleteTree(File f) {
            File[] in = f.listFiles();
            if (in != null) {
                for (File c : in) {
                    deleteTree(c);
                }
            }
            f.delete();
        }
    }
}
