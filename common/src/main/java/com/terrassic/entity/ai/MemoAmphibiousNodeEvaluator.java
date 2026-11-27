package com.terrassic.entity.ai;

import it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap;
import net.minecraft.core.BlockPos;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.PathNavigationRegion;
import net.minecraft.world.level.pathfinder.AmphibiousNodeEvaluator;
import net.minecraft.world.level.pathfinder.BlockPathTypes;

/**
 * 1.11.2 (docs/DESEMPENHO_1_11.md, "Pacote de otimização 1.11.2: servidor"): vanilla's AmphibiousNodeEvaluator with the type of
 * each single block remembered for the length of one search, as {@link MemoWalkNodeEvaluator} does for the walkers
 * (the search runs on a snapshot region in one go, so the answer and the path are vanilla's).
 */
public class MemoAmphibiousNodeEvaluator extends AmphibiousNodeEvaluator {
    private final Long2ObjectOpenHashMap<BlockPathTypes> single = new Long2ObjectOpenHashMap<>();
    private BlockGetter searching;

    public MemoAmphibiousNodeEvaluator() {
        super(false);
    }
    @Override
    public void prepare(PathNavigationRegion region, Mob mob) {
        super.prepare(region, mob);
        this.single.clear();
        this.searching = region;
    }

    @Override
    public void done() {
        super.done();
        this.single.clear();
        this.searching = null;
    }

    @Override
    public BlockPathTypes getBlockPathType(BlockGetter level, int x, int y, int z) {
        if (level != this.searching || level == null) {
            return super.getBlockPathType(level, x, y, z);
        }
        long key = BlockPos.asLong(x, y, z);
        BlockPathTypes type = this.single.get(key);
        if (type == null) {
            type = super.getBlockPathType(level, x, y, z);
            this.single.put(key, type);
        }
        return type;
    }
}
