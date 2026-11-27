package com.terrassic.mixin;

import com.terrassic.world.TickHub;
import java.util.function.BooleanSupplier;
import net.minecraft.server.level.ServerLevel;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * 1.11.2 (docs/DESEMPENHO_1_11.md, "Architectury (1.11.2)"): the end of a server level's tick calls world/TickHub
 * directly, at the spot where Fabric (END_WORLD_TICK) and Forge (LevelTickEvent, END) fire their own "post" events.
 * The same mixin works on Fabric, Forge and NeoForge: no event bus on the stack, only vanilla and the mod.
 */
@Mixin(ServerLevel.class)
public abstract class TickHubMixin {
    @Inject(method = "tick", at = @At("TAIL"))
    private void terrassic$levelPost(BooleanSupplier hasTimeLeft, CallbackInfo ci) {
        TickHub.levelPost((ServerLevel) (Object) this);
    }

}
