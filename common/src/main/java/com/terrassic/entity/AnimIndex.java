package com.terrassic.entity;

import com.terrassic.Terrassic;
import software.bernie.geckolib.cache.GeckoLibCache;
import software.bernie.geckolib.loading.object.BakedAnimations;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Which animations a species' file has (06/11/2026): the live layer plays a guard, sidesteps, step-round turns or tired
 * loops only for the rigs that were given them. Reads GeckoLib's cache (filled on the client; on a server it is empty
 * and every answer is false, which is fine: the server never picks movement loops). Cached per species and name.
 */
public final class AnimIndex {
    /** species -> animation name -> whether the rig has it (1.11.2: no key string built per question). */
    private static final Map<String, Map<String, Boolean>> CACHE = new ConcurrentHashMap<>();

    private AnimIndex() {
    }

    public static boolean has(String species, String name) {
        Map<String, Boolean> names = CACHE.computeIfAbsent(species, k -> new ConcurrentHashMap<>());
        Boolean known = names.get(name);
        if (known != null) {
            return known;
        }
        boolean answer;
        BakedAnimations anims = GeckoLibCache.getBakedAnimations().get(Terrassic.id("animations/entity/" + species + ".animation.json"));
        if (anims != null) {
            answer = anims.getAnimation("animation." + species + "." + name) != null;
        } else {
            // a dedicated server has no GeckoLib cache: the names straight from the file in the jar
            answer = fileNames(species).contains("animation." + species + "." + name);
        }
        names.put(name, answer);
        return answer;
    }

    private static final Map<String, java.util.Set<String>> FILES = new ConcurrentHashMap<>();

    /** The animation names of a species' file. 1.11.2: read as a stream, the key of each animation and the rest
     *  skipped (the files hold thousands of keyframes; the whole tree was built on the server thread at first use). */
    private static java.util.Set<String> fileNames(String species) {
        return FILES.computeIfAbsent(species, sp -> {
            String path = "/assets/terrassic/animations/entity/" + sp + ".animation.json";
            try (java.io.InputStream in = AnimIndex.class.getResourceAsStream(path)) {
                if (in == null) {
                    return java.util.Set.of();
                }
                java.util.Set<String> out = new java.util.HashSet<>();
                com.google.gson.stream.JsonReader r = new com.google.gson.stream.JsonReader(new java.io.BufferedReader(
                        new java.io.InputStreamReader(in, java.nio.charset.StandardCharsets.UTF_8)));
                r.beginObject();
                while (r.hasNext()) {
                    if (!"animations".equals(r.nextName())) {
                        r.skipValue();
                        continue;
                    }
                    r.beginObject();
                    while (r.hasNext()) {
                        out.add(r.nextName());
                        r.skipValue();
                    }
                    r.endObject();
                }
                return java.util.Set.copyOf(out);
            } catch (Exception e) {
                return java.util.Set.of();
            }
        });
    }

    /** Resources reloaded: ask again. */
    public static void clear() {
        CACHE.clear();
    }
}
