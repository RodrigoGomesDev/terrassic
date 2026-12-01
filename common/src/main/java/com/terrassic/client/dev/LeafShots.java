package com.terrassic.client.dev;

import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.renderer.block.model.BakedQuad;
import net.minecraft.client.resources.model.BakedModel;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.util.RandomSource;
import net.minecraft.world.Difficulty;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.File;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.Locale;

/**
 * Development only (TERRASSIC_LEAF_SHOTS=1; with Cull Leaves: ./gradlew :fabric:runClient -PcullLeaves, and Motschen's
 * Better Leaves in run/resourcepacks): the bushy leaves compatibility of 1.11.3 (client/BushyLeavesPacks). Builds the
 * nine Terrassic trees and four vanilla ones on a flat world, logs the selected packs and whether each leaf has the
 * bushy model ("[folhas]" lines), photographs them from the side and up close (folhas_*.png in screenshots/)
 * and closes the game.
 */
public final class LeafShots {
    private interface Step {
        int run(Minecraft mc);
    }

    private static final Logger LOG = LoggerFactory.getLogger("terrassic");
    private static final Deque<Step> STEPS = new ArrayDeque<>();
    private static final String[] OURS = {"araucaria", "ginkgo", "magnolia", "metasequoia", "platanus", "podocarpus", "sabal",
            "taxodium", "tree_fern"};
    private static final String[] VANILLA = {"oak", "birch", "spruce", "cherry"};
    private static final int GROUND = -61;
    private static int wait;
    private static int title;
    private static boolean made;

    private LeafShots() {
    }

    public static void init() {
        if (!"1".equals(System.getenv("TERRASSIC_LEAF_SHOTS"))) {
            return;
        }
        com.terrassic.client.ClientTickHub.post(LeafShots::tick);
        plan();
    }

    private static void tick(Minecraft mc) {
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
            LOG.error("[folhas] step failed", e);
            w = 1;
        }
        if (w < 0) {
            return;
        }
        STEPS.poll();
        wait = w;
    }

    private static void command(Minecraft mc, String c) {
        net.minecraft.server.MinecraftServer server = mc.getSingleplayerServer();
        server.execute(() -> server.getCommands().performPrefixedCommand(server.createCommandSourceStack().withSuppressedOutput(), c));
    }

    private static void plan() {
        STEPS.add(mc -> {
            if (!made && mc.screen instanceof TitleScreen && mc.getOverlay() == null && ++title > 40) {
                made = true;
                LOG.info("[folhas] selected packs: {}", mc.getResourcePackRepository().getSelectedIds());
                report(mc);
                deleteTree(new File(mc.gameDirectory, "saves/folhas"));
                GameRules rules = new GameRules();
                rules.getRule(GameRules.RULE_DAYLIGHT).set(false, null);
                rules.getRule(GameRules.RULE_WEATHER_CYCLE).set(false, null);
                rules.getRule(GameRules.RULE_DOMOBSPAWNING).set(false, null);
                mc.createWorldOpenFlows().createFreshLevel("folhas", new LevelSettings("folhas", GameType.CREATIVE, false,
                                Difficulty.PEACEFUL, true, rules, WorldDataConfiguration.DEFAULT), new WorldOptions(1L, false, false),
                        access -> access.registryOrThrow(Registries.WORLD_PRESET).getHolderOrThrow(WorldPresets.FLAT).value()
                                .createWorldDimensions(), mc.screen);
            }
            return mc.level == null || mc.player == null || mc.getSingleplayerServer() == null ? -1 : 100;
        });
        STEPS.add(mc -> {
            for (String c : new String[]{"gamemode creative @a", "time set 6000", "weather clear", "kill @e[type=!player]"}) {
                command(mc, c);
            }
            mc.options.hideGui = true;
            mc.player.getAbilities().flying = true;
            int x = 0;
            for (String w : OURS) {
                tree(mc, x, "terrassic:" + w + "_log", "terrassic:" + w + "_leaves");
                x += 6;
            }
            for (String w : VANILLA) {
                tree(mc, x, "minecraft:" + w + "_log", "minecraft:" + w + "_leaves");
                x += 6;
            }
            return 60;
        });
        // the whole row from the side, two halves, then the first crowns up close
        view("side_terrassic", 24.5D, GROUND + 4.5D, 22.0D, 180.0F, 8.0F);
        view("side_vanilla", 64.5D, GROUND + 4.5D, 14.0D, 180.0F, 8.0F);
        view("close_terrassic", 9.5D, GROUND + 5.0D, 6.5D, 180.0F, 20.0F);
        STEPS.add(mc -> {
            mc.stop();
            return 1;
        });
    }

    /** A trunk four logs high under a crown five wide and three high, the top a plus. */
    private static void tree(Minecraft mc, int x, String log, String leaves) {
        String leaf = leaves + "[persistent=true]";
        int y = GROUND + 1;
        command(mc, String.format(Locale.ROOT, "fill %d %d -2 %d %d 2 %s", x - 2, y + 3, x + 2, y + 4, leaf));
        command(mc, String.format(Locale.ROOT, "fill %d %d -1 %d %d 1 %s", x - 1, y + 5, x + 1, y + 5, leaf));
        command(mc, String.format(Locale.ROOT, "setblock %d %d 0 %s", x, y + 6, leaf));
        command(mc, String.format(Locale.ROOT, "fill %d %d 0 %d %d 0 %s", x, y, x, y + 4, log));
    }

    private static void view(String name, double x, double y, double z, float yaw, float pitch) {
        STEPS.add(mc -> {
            command(mc, String.format(Locale.ROOT, "tp @p %.1f %.1f %.1f %.1f %.1f", x, y, z, yaw, pitch));
            return 60;
        });
        STEPS.add(mc -> {
            Screenshot.grab(mc.gameDirectory, "folhas_" + name + ".png", mc.getMainRenderTarget(), m -> {
            });
            return 10;
        });
    }

    /** Bushy = the model has faces that no neighbour hides (the crossed planes); a plain leaf cube has none. */
    private static void report(Minecraft mc) {
        RandomSource random = RandomSource.create(1L);
        for (String w : OURS) {
            report(mc, ResourceLocation.fromNamespaceAndPath("terrassic", w + "_leaves"), random);
        }
        for (String w : VANILLA) {
            report(mc, ResourceLocation.fromNamespaceAndPath("minecraft", w + "_leaves"), random);
        }
    }

    private static void report(Minecraft mc, ResourceLocation id, RandomSource random) {
        Block block = BuiltInRegistries.BLOCK.get(id);
        BlockState state = block.defaultBlockState();
        BakedModel model = mc.getBlockRenderer().getBlockModel(state);
        boolean missing = model == mc.getModelManager().getMissingModel();
        List<BakedQuad> free = model.getQuads(state, null, random);
        int culled = 0;
        for (Direction d : Direction.values()) {
            culled += model.getQuads(state, d, random).size();
        }
        String sprite = model.getParticleIcon().contents().name().toString();
        LOG.info("[folhas] {} bushy={} missing={} quads={}+{} sprite={} {}x{}", id, !free.isEmpty(), missing, culled, free.size(),
                sprite, model.getParticleIcon().contents().width(), model.getParticleIcon().contents().height());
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
}
