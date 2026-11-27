package com.terrassic.entity.ai;

import it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap;
import net.minecraft.core.BlockPos;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.level.PathNavigationRegion;
import net.minecraft.world.level.pathfinder.AmphibiousNodeEvaluator;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.level.pathfinder.PathfindingContext;

/**
 * 1.11.2 (docs/DESEMPENHO_1_11.md, "Pacote de otimização 1.11.2: servidor"): vanilla's AmphibiousNodeEvaluator with the type of
 * each single block remembered for the length of one search, as {@link MemoWalkNodeEvaluator} does for the walkers
 * (the search runs on a snapshot region in one go, so the answer and the path are vanilla's).
 */
public class MemoAmphibiousNodeEvaluator extends AmphibiousNodeEvaluator {
    private final Long2ObjectOpenHashMap<PathType> single = new Long2ObjectOpenHashMap<>();
    private PathfindingContext searching;

    public MemoAmphibiousNodeEvaluator() {
        super(false);
    }
    @Override
    public void prepare(PathNavigationRegion region, Mob mob) {
        super.prepare(region, mob);
        this.single.clear();
        this.searching = this.currentContext;
    }

    @Override
    public void done() {
        super.done();
        this.single.clear();
        this.searching = null;
    }

    @Override
    public PathType getPathType(PathfindingContext context, int x, int y, int z) {
        if (context != this.searching || context == null) {
            return super.getPathType(context, x, y, z);
        }
        long key = BlockPos.asLong(x, y, z);
        PathType type = this.single.get(key);
        if (type == null) {
            type = super.getPathType(context, x, y, z);
            this.single.put(key, type);
        }
        return type;
    }
}
