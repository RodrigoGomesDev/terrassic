package com.terrassic.mixin.client;

import java.util.Collection;
import java.util.Map;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import software.bernie.geckolib.core.animatable.model.CoreGeoBone;
import software.bernie.geckolib.core.animation.AnimationController;
import software.bernie.geckolib.core.keyframe.BoneAnimationQueue;

/**
 * 1.11.2 (docs/DESEMPENHO_1_11.md, "Pacote de otimização 1.11.2: cliente"): GeckoLib 4.8 throws away and rebuilds, every
 * frame and for every controller of every animal, one BoneAnimationQueue per bone of the model (ten objects each: nine
 * LinkedLists and the record), then fills the queues of the bones the playing animation moves and reads each queue once.
 * With 70-150 bones and two controllers that was about 45 MB/s of garbage in the scene of 130 animals. While the
 * model's bones are the same objects in the same order, the queues of the last frame are emptied and used again: the
 * same map, the same entries, every queue empty, exactly what GeckoLib would have built. A new model (a resource
 * reload, a baby that grew) or a map someone cleared builds them anew the GeckoLib way.
 */
@Mixin(value = AnimationController.class, remap = false)
public abstract class AnimationControllerMixin {
    @Shadow
    @Final
    protected Map<String, BoneAnimationQueue> boneAnimationQueues;

    @Unique
    private CoreGeoBone[] terrassic$bones;

    @Inject(method = "createInitialQueues", at = @At("HEAD"), cancellable = true)
    private void terrassic$reuseQueues(Collection<CoreGeoBone> bones, CallbackInfo ci) {
        CoreGeoBone[] last = this.terrassic$bones;
        if (last == null || last.length != bones.size() || this.boneAnimationQueues.size() != last.length) {
            return;
        }
        int i = 0;
        for (CoreGeoBone b : bones) {
            if (b != last[i++]) {
                return;
            }
        }
        for (BoneAnimationQueue q : this.boneAnimationQueues.values()) {
            q.rotationXQueue().clear();
            q.rotationYQueue().clear();
            q.rotationZQueue().clear();
            q.positionXQueue().clear();
            q.positionYQueue().clear();
            q.positionZQueue().clear();
            q.scaleXQueue().clear();
            q.scaleYQueue().clear();
            q.scaleZQueue().clear();
        }
        ci.cancel();
    }

    @Inject(method = "createInitialQueues", at = @At("TAIL"))
    private void terrassic$rememberBones(Collection<CoreGeoBone> bones, CallbackInfo ci) {
        this.terrassic$bones = bones.toArray(new CoreGeoBone[0]);
    }
}
