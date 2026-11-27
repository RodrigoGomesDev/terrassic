package com.terrassic.mixin.client;

import com.terrassic.client.ClientTickHub;
import net.minecraft.client.Minecraft;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The start and the end of the client tick call client/ClientTickHub directly (were ClientTickEvent.CLIENT_PRE and
 *  CLIENT_POST of Architectury, fired by Fabric and Forge at these same two spots). Works on every loader. */
@Mixin(Minecraft.class)
public abstract class ClientTickHubMixin {
    @Inject(method = "tick", at = @At("HEAD"))
    private void terrassic$preTick(CallbackInfo ci) {
        ClientTickHub.preTick((Minecraft) (Object) this);
    }

    @Inject(method = "tick", at = @At("TAIL"))
    private void terrassic$postTick(CallbackInfo ci) {
        ClientTickHub.postTick((Minecraft) (Object) this);
    }
}
