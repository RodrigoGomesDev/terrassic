package com.terrassic.entity.ai;

import com.terrassic.config.Rule;
import com.terrassic.config.Rules;
import com.terrassic.entity.DinosaurEntity;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;

/**
 * 1.11.2 (docs/DESEMPENHO_1_11.md, "Pacote de otimização 1.11.2: servidor"; rule {@link Rule#FAR_AI_LOD}, on by
 * default, waiting for Rodrigo's approval): a creature more than {@link #FAR} blocks from every player chooses what to
 * do four times less often. Vanilla asks every idle goal of a mob whether it wants to start ({@code canUse}) every
 * other tick; out there it asks one time in four (every 8 ticks). What it is already doing is untouched: the running
 * goals still tick and are still stopped when they no longer apply, the path is still followed, the body still moves.
 * Far from everyone, nobody sees a herd start grazing or a predator notice its prey 0.3 s later.
 */
public final class FarAi {
    /** Blocks from the nearest player beyond which the lighter AI applies. */
    public static final double FAR = 64.0D;
    /** How often (ticks) the distance to the players is looked at again. */
    private static final int RECHECK = 20;
    /** Out there, one goal selection in this many. */
    private static final int EVERY = 4;

    /** The goal and target selectors of a creature, told who they belong to (mixin/GoalSelectorMixin). */
    public interface Holder {
        void terrassic$setFarAi(DinosaurEntity owner);
    }

    private FarAi() {
    }

    /** Whether this goal selection is skipped (only the running goals are kept up). */
    public static boolean skip(DinosaurEntity mob) {
        if (!(mob.level() instanceof ServerLevel level)) {
            return false;
        }
        long time = level.getGameTime();
        if (time - mob.farAiCheckedAt >= RECHECK || time < mob.farAiCheckedAt) {
            mob.farAiCheckedAt = time;
            mob.farAi = far(mob, level);
        }
        // the selection runs every other tick, on the same parity for this creature: one of every EVERY of those
        return mob.farAi && ((time + mob.getId()) >> 1) % EVERY != 0;
    }

    private static boolean far(DinosaurEntity mob, ServerLevel level) {
        if (mob.isVehicle() || mob.isPassenger() || Rules.of(level).get(Rule.FAR_AI_LOD) <= 0.0D) {
            return false;
        }
        for (ServerPlayer p : level.players()) {
            if (!p.isSpectator() && p.distanceToSqr(mob) < FAR * FAR) {
                return false;
            }
        }
        return true;
    }
}
