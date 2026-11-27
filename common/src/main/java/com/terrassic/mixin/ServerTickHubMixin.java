package com.terrassic.mixin;

import com.terrassic.world.TickHub;
import java.util.function.BooleanSupplier;
import net.minecraft.server.MinecraftServer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The end of the server's tick calls world/TickHub (was TickEvent.SERVER_POST; see TickHubMixin). */
@Mixin(MinecraftServer.class)
public abstract class ServerTickHubMixin {
    @Inject(method = "tickServer", at = @At("TAIL"))
    private void terrassic$serverPost(BooleanSupplier hasTimeLeft, CallbackInfo ci) {
        TickHub.serverPost((MinecraftServer) (Object) this);
    }
}
