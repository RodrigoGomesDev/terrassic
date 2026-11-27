package com.terrassic.mixin;

import com.terrassic.entity.DinosaurEntity;
import com.terrassic.entity.ai.FarAi;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.ai.goal.GoalSelector;
import net.minecraft.world.entity.ai.goal.WrappedGoal;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

import java.util.Collections;
import java.util.EnumSet;
import java.util.Map;
import java.util.Set;

/**
 * The lighter AI far from the players (entity/ai/FarAi): on a skipped selection the selector does what vanilla does
 * before and after choosing (stops the running goals that no longer apply, frees their flags, ticks the running ones)
 * and leaves out only the choosing, the {@code canUse} of every idle goal. Only the selectors of our creatures are
 * told an owner; every other mob's selector runs as vanilla.
 */
@Mixin(GoalSelector.class)
public abstract class GoalSelectorMixin implements FarAi.Holder {
    @Shadow
    @Final
    private Set<WrappedGoal> availableGoals;
    @Shadow
    @Final
    private Map<Goal.Flag, WrappedGoal> lockedFlags;
    @Shadow
    @Final
    private EnumSet<Goal.Flag> disabledFlags;

    @Shadow
    public abstract void tickRunningGoals(boolean tickAll);

    @Unique
    private DinosaurEntity terrassic$farAiOwner;

    @Override
    public void terrassic$setFarAi(DinosaurEntity owner) {
        this.terrassic$farAiOwner = owner;
    }

    @Inject(method = "tick", at = @At("HEAD"), cancellable = true)
    private void terrassic$farAi(CallbackInfo ci) {
        DinosaurEntity owner = this.terrassic$farAiOwner;
        if (owner == null || !FarAi.skip(owner)) {
            return;
        }
        for (WrappedGoal g : this.availableGoals) {
            if (g.isRunning() && (!Collections.disjoint(g.getFlags(), this.disabledFlags) || !g.canContinueToUse())) {
                g.stop();
            }
        }
        this.lockedFlags.entrySet().removeIf(e -> !e.getValue().isRunning());
        this.tickRunningGoals(true);
        ci.cancel();
    }
}
