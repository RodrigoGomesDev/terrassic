package com.terrassic;

import com.terrassic.client.TerrassicClient;
import com.terrassic.client.TerrassicWorldClient;
import com.terrassic.config.Rules;
import com.terrassic.leap.Leap;
import com.terrassic.network.RulesNetwork;
import com.terrassic.registry.ModBlockEntities;
import com.terrassic.registry.ModBlocks;
import com.terrassic.registry.ModEffects;
import com.terrassic.registry.ModEntities;
import com.terrassic.registry.ModItems;
import com.terrassic.registry.ModParticles;
import com.terrassic.registry.ModSounds;
import com.terrassic.registry.ModTabs;
import com.terrassic.research.Research;
import com.terrassic.world.ArrivalCrater;
import com.terrassic.world.CretaceousBiomes;
import com.terrassic.world.EcoSpawner;
import com.terrassic.world.KatarinaRefuge;
import com.terrassic.world.RiftStorm;
import com.terrassic.world.continent.ModContinent;
import com.terrassic.world.ModSpawns;
import com.terrassic.world.ModWorldgen;
import dev.architectury.utils.Env;
import dev.architectury.utils.EnvExecutor;
import net.minecraft.resources.ResourceLocation;

/**
 * Terrassic - common entry point shared by Fabric and Forge.
 */
public final class Terrassic {
    public static final String MOD_ID = "terrassic";

    private Terrassic() {
    }

    public static void init() {
        // order matters on Fabric (registered immediately): tabs, entities, blocks, then items
        ModSounds.SOUNDS.register();
        ModParticles.PARTICLES.register();
        ModEffects.EFFECTS.register(); // 1.10.1: bleeding (the Carcharodontosaurus' tearing bite)
        ModTabs.TABS.register();
        ModEntities.ENTITY_TYPES.register();
        ModBlocks.BLOCKS.register();
        ModBlockEntities.BLOCK_ENTITY_TYPES.register();
        ModItems.ITEMS.register();
        com.terrassic.config.StoryCondition.CONDITIONS.register(); // v0.10: loot condition terrassic:story
        ModEntities.registerAttributes();
        ModSpawns.init();
        ModWorldgen.init();
        CretaceousBiomes.init(); // v0.8: Cretaceous biomes of the "Terrassic" world type
        ArrivalCrater.init(); // v0.8: the arrival crater next to the world spawn
        KatarinaRefuge.init(); // v0.8: Mate at the River House, the Amber Lens pointing to it
        RiftStorm.init(); // v0.8: Rift Storms
        Leap.init(); // v0.9: Leap Altar, ritual of the meteors, Rift Tyrant, the Leap (docs/SALTO.md)
        ModContinent.init(); // v0.8: the Terrassic continent, its world border
        EnvExecutor.runInEnv(Env.CLIENT, () -> TerrassicWorldClient::init); // v0.8: storm effects, HUD
        Research.init();
        com.terrassic.entity.Whistle.init(); // 1.5: whom each player last hit, for the whistle's "attack my target"
        Rules.init(); // world rules in the style of ARK (docs/REGRAS.md)
        com.terrassic.network.Net.declareServerToClient();
        com.terrassic.entity.Alphas.init(); // the alphas' command (docs/ALFAS.md)
        RulesNetwork.init();
        com.terrassic.network.LensNetwork.init(); // the Field Lens card (item/FieldLensItem)
        com.terrassic.network.DinoNetwork.init(); // v0.12: the dino screen and the mounted controls
        com.terrassic.network.TamedNetwork.init(); // 1.7: where the player's tamed dinos are ("My dinos", /terrassic dinos)
        com.terrassic.world.TickHub.init(); // 1.11.2: the mod's ticks and death listeners in one dispatcher (was 9 Architectury listeners)
        com.terrassic.item.WeaponDispensing.init(); // v1.1.4: dispensers shoot the mod's arrows and darts
        EcoSpawner.init(); // the living ecosystem around every player
        EnvExecutor.runInEnv(Env.CLIENT, () -> TerrassicClient::init);
    }

    public static ResourceLocation id(String path) {
        return ResourceLocation.fromNamespaceAndPath(MOD_ID, path);
    }
}
