package com.terrassic.world;

import com.terrassic.entity.DinosaurEntity;
import com.terrassic.leap.Leap;
import com.terrassic.network.RulesNetwork;
import com.terrassic.research.Research;
import dev.architectury.event.EventResult;
import dev.architectury.event.events.common.EntityEvent;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;

/**
 * 1.11.2, "Architectury (1.11.2)" in docs/DESEMPENHO_1_11.md: the mod's server ticks in one place, called straight from
 * the game's own tick methods (mixin/TickHubMixin: TAIL of ServerLevel.tick, MinecraftServer.tickServer and
 * Player.tick, the same spots where Fabric and Forge fire their "post" tick events), with no event bus in between.
 * Before, every listener was its own Architectury event listener (TickEvent.SERVER_LEVEL_POST, SERVER_POST,
 * PLAYER_POST): a reflective MethodHandle call each, and the whole of our tick counted for "Architectury" in spark.
 * The order is the one the listeners had when they were registered (Terrassic.init).
 */
public final class TickHub {
    /** Measurement only (client/dev/GenPerfTest): counts the hub's calls; null outside the measurement. */
    public static java.util.function.Consumer<String> probe;

    private TickHub() {
    }

    public static void init() {
        // the three death listeners (RiftStorm, Research, DinosaurEntity, in the order they were registered) behind
        // one Architectury listener: deaths are rare, and on Forge the death event can be cancelled by other mods
        // before it reaches us, which a mixin would not see
        EntityEvent.LIVING_DEATH.register((entity, source) -> {
            RiftStorm.onDeath(entity, source);
            Research.onDeath(entity, source);
            DinosaurEntity.onAnyDeath(entity, source);
            return EventResult.pass();
        });
    }

    /** After a server level ticked (was TickEvent.SERVER_LEVEL_POST). */
    public static void levelPost(ServerLevel level) {
        if (probe != null) {
            probe.accept("level");
        }
        KatarinaRefuge.visit(level);
        RiftStorm.tick(level);
        EcoSpawner.tick(level);
    }

    /** After the server ticked (was TickEvent.SERVER_POST). */
    public static void serverPost(MinecraftServer server) {
        if (probe != null) {
            probe.accept("server");
        }
        Leap.tick(server);
        RulesNetwork.watchPermissions(server);
    }

    /** After a server player ticked (was TickEvent.PLAYER_POST, which also ran for the client's players). */
    public static void playerPost(ServerPlayer player) {
        if (probe != null) {
            probe.accept("player");
        }
        Research.onPlayerTick(player);
    }
}
