package com.terrassic.mixin;

import com.terrassic.world.TickHub;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.player.Player;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The end of a server player's tick calls world/TickHub (was TickEvent.PLAYER_POST, at the same spot; see
 *  TickHubMixin). ServerPlayer.doTick runs Player.tick; the client's players are left out here. */
@Mixin(Player.class)
public abstract class PlayerTickHubMixin {
    @Inject(method = "tick", at = @At("TAIL"))
    private void terrassic$playerPost(CallbackInfo ci) {
        if ((Object) this instanceof ServerPlayer sp) {
            TickHub.playerPost(sp);
        }
    }
}
