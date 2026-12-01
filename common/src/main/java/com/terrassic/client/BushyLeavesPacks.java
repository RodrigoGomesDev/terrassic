package com.terrassic.client;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.terrassic.Terrassic;
import dev.architectury.platform.Platform;
import net.minecraft.client.Options;
import net.minecraft.server.packs.repository.Pack;
import net.minecraft.server.packs.repository.PackRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.Reader;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Locale;

/**
 * Motschen's Better Leaves (1.11.3, player request). Better Leaves is a resource pack that only knows its own list of
 * leaves: ours stayed square cubes in a bushy forest, and the Cretaceous pack put square vanilla leaf textures under
 * its bushy models. Two built-in packs fix it (resourcepacks/folhas_cheias and folhas_cheias_cretaceo, written by
 * tools/compat/folhas_cheias.py). They are off by default; this switches them on ONCE when a Better Leaves pack is
 * selected (the second one only with the Cretaceous pack), and keeps them above both, where they have to be.
 * A player who turns one off keeps it off (config/terrassic-packs.json, "auto_enabled").
 * Called from {@code mixin.client.OptionsPacksMixin} just before the game applies the selected packs at startup.
 * Cull Leaves needs nothing: it works on every LeavesBlock, and all our leaves are LeavesBlock.
 */
public final class BushyLeavesPacks {
    public static final String LEAVES = "folhas_cheias";
    public static final String ERA_LEAVES = "folhas_cheias_cretaceo";
    private static final String MOD_RESOURCES = "mod_resources";
    private static final Logger LOG = LoggerFactory.getLogger("terrassic");
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();

    private BushyLeavesPacks() {
    }

    /** The pack id each loader gives a built-in pack (Fabric "terrassic:x", Forge "terrassic_x", see EraPacks). */
    public static String id(String pack) {
        return Platform.isFabric() ? Terrassic.MOD_ID + ":" + pack : Terrassic.MOD_ID + "_" + pack;
    }

    /** "file/Better-Leaves-9.4.zip", "file/Motschen's Better Leaves (Lite)" and the like. */
    static boolean isBetterLeaves(String id) {
        String s = id.toLowerCase(Locale.ROOT).replace('-', ' ').replace('_', ' ');
        return s.contains("better leaves") || s.contains("betterleaves");
    }

    public static void beforeApply(Options options, PackRepository repo) {
        try {
            List<String> selected = options.resourcePacks;
            int betterLeaves = -1;
            for (int i = 0; i < selected.size(); i++) {
                if (isBetterLeaves(selected.get(i))) {
                    betterLeaves = i;
                }
            }
            String leaves = id(LEAVES);
            String eraLeaves = id(ERA_LEAVES);
            String era = id("cretaceo");
            boolean changed = false;
            if (betterLeaves >= 0) {
                changed |= enableOnce(selected, repo, leaves, LEAVES);
                if (selected.contains(era)) {
                    changed |= enableOnce(selected, repo, eraLeaves, ERA_LEAVES);
                }
            }
            // above Better Leaves and the Cretaceous pack, or their textures win and the leaves break
            changed |= keepAbove(selected, leaves, era);
            changed |= keepAbove(selected, eraLeaves, era);
            changed |= keepAboveModResources(selected, repo, leaves);
            if (changed) {
                options.save();
            }
        } catch (Exception e) {
            LOG.warn("Terrassic: could not set up the bushy leaves packs ({})", e.toString());
        }
    }

    private static boolean enableOnce(List<String> selected, PackRepository repo, String id, String key) throws Exception {
        if (repo.getPack(id) == null) {
            return false;
        }
        Path file = Platform.getConfigFolder().resolve(Terrassic.MOD_ID + "-packs.json");
        JsonObject root = null;
        if (Files.exists(file)) {
            try (Reader r = Files.newBufferedReader(file, StandardCharsets.UTF_8)) {
                root = GSON.fromJson(r, JsonObject.class);
            }
        }
        if (root == null) {
            root = new JsonObject();   // keep the other settings (era filter, enabled_once of the Forge era pack)
        }
        JsonArray done = root.has("auto_enabled") ? root.getAsJsonArray("auto_enabled") : new JsonArray();
        for (JsonElement e : done) {
            if (key.equals(e.getAsString())) {
                return false;
            }
        }
        boolean changed = false;
        if (!selected.contains(id)) {
            selected.add(id);
            changed = true;
            LOG.info("Terrassic: Better Leaves is on, switching on the built-in pack {}", id);
        }
        done.add(key);
        root.add("auto_enabled", done);
        Files.createDirectories(file.getParent());
        try (Writer w = Files.newBufferedWriter(file, StandardCharsets.UTF_8)) {
            GSON.toJson(root, w);
        }
        return changed;
    }

    /**
     * NeoForge (1.21.1) puts "mod_resources", the mods' own assets, on top of every pack when it is not in the list:
     * there our leaves' own blockstates beat the pack's. It is required but not fixed, so it is listed right under
     * the pack. On Forge 1.20.1 its place is the bottom and nothing changes.
     */
    private static boolean keepAboveModResources(List<String> selected, PackRepository repo, String id) {
        int at = selected.indexOf(id);
        Pack mods = repo.getPack(MOD_RESOURCES);
        if (at < 0 || mods == null) {
            return false;
        }
        int listed = selected.indexOf(MOD_RESOURCES);
        // listed under the pack, or not listed and placed at the bottom (Forge 1.20.1): leave it where it is
        if (listed >= 0 ? listed < at : mods.getDefaultPosition() != Pack.Position.TOP) {
            return false;
        }
        if (listed >= 0) {
            selected.remove(listed);
        }
        selected.add(selected.indexOf(id), MOD_RESOURCES);
        return true;
    }

    /** Moves a selected pack to the top when Better Leaves or the Cretaceous pack sits above it. */
    private static boolean keepAbove(List<String> selected, String id, String era) {
        int at = selected.indexOf(id);
        if (at < 0) {
            return false;
        }
        for (int i = at + 1; i < selected.size(); i++) {
            String other = selected.get(i);
            if (other.equals(era) || isBetterLeaves(other)) {
                selected.remove(at);
                selected.add(id);
                return true;
            }
        }
        return false;
    }
}
