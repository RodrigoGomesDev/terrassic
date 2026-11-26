package com.terrassic.world;

import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.LevelReader;

/**
 * Whether a chunk can be read now without waiting (1.12, docs/DESEMPENHO_1_11.md "Geração de mundo").
 *
 * <p>On the server, {@code Level.hasChunk} only says the chunk is <i>meant</i> to be loaded: a chunk at the edge of the
 * view distance that is still being generated says yes, and the next getHeight or getBlockState there makes the server
 * thread wait for the generator to finish it. With a slow generator (a terrain mod) and a player exploring, every such
 * wait stops the whole tick, and a profiler gives it to whoever asked (spark showed it under Architectury's tick event
 * and under Terrassic). {@link #ready} is true only for a chunk that is already complete: what used to wait now skips
 * the spot, as it already did for a chunk outside the view distance.
 */
public final class Chunks {
    /** Test only: TERRASSIC_GENPERF_OLD=1 brings back the waiting checks of 1.11 to measure them (client/dev/GenPerfTest). */
    public static final boolean OLD = "1".equals(System.getenv("TERRASSIC_GENPERF_OLD"));

    private Chunks() {
    }

    /** The chunk {@code (cx, cz)} is complete and can be read without waiting. */
    public static boolean ready(LevelReader level, int cx, int cz) {
        if (level instanceof ServerLevel server && !OLD) {
            return server.getChunkSource().getChunkNow(cx, cz) != null;
        }
        return level.hasChunk(cx, cz);
    }

    /** The chunk of block {@code (x, z)} is complete. */
    public static boolean readyAt(LevelReader level, int x, int z) {
        return ready(level, x >> 4, z >> 4);
    }

    /** The chunk of {@code pos} is complete. */
    public static boolean readyAt(LevelReader level, BlockPos pos) {
        return ready(level, pos.getX() >> 4, pos.getZ() >> 4);
    }
}
