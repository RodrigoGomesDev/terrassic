package com.terrassic.mixin.client;

import com.terrassic.client.BushyLeavesPacks;
import net.minecraft.client.Options;
import net.minecraft.server.packs.repository.PackRepository;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * At startup the game reads options.txt, finds the packs (Fabric's and Forge's built-in ones included) and only then
 * applies the selection: here every pack is known and the selection can still change (client/BushyLeavesPacks).
 */
@Mixin(Options.class)
public abstract class OptionsPacksMixin {
    @Inject(method = "loadSelectedResourcePacks", at = @At("HEAD"), require = 0)
    private void terrassic$bushyLeaves(PackRepository repo, CallbackInfo ci) {
        BushyLeavesPacks.beforeApply((Options) (Object) this, repo);
    }
}
