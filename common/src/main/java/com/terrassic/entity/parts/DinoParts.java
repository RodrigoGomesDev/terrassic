package com.terrassic.entity.parts;

import com.terrassic.entity.DinosaurEntity;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.AABB;

import java.util.List;
import java.util.function.Predicate;

/** Hit parts (1.7): the lookups shared by the mixins and by the code that asks "which creature is this?". */
public final class DinoParts {
    /** No species has more parts than this (tools/javagen/parts.py MAX_TOTAL). */
    public static final int MAX_PARTS = 20;

    private DinoParts() {
    }

    /** The creature a hit part belongs to, or the entity itself. Use it wherever a hit or the crosshair is read. */
    public static Entity owner(Entity entity) {
        return entity instanceof DinoPart part ? part.owner : entity;
    }

    /** How far a creature's parts may move within one tick past the bounds the index took (blocks). */
    private static final double PAD = 4.0D;

    /**
     * 1.11 (docs/DESEMPENHO_1_11.md): every Level#getEntities call (each entity's collisions and pushes, every tick)
     * walked all the creatures with parts and read each one's bounds object; with every species in one place that was
     * 5% of the server tick. Once a tick the bounds go into one flat array, padded by {@link #PAD}, and a query only
     * looks closer at the creatures whose padded bounds touch its box. The exact test stays the same as before.
     */
    public static final class Index {
        final DinosaurEntity[] owners;
        final double[] box;
        final long tick;
        /** 1.11.2: which owners' padded boxes touch each 16 x 16 column (x, z), so a query looks only at the owners in
         *  the columns its own box covers instead of all of them (every entity's collisions ask, every tick). Only
         *  built when there are enough owners for it to pay. */
        final it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap<int[]> cells;

        Index(DinosaurEntity[] owners, long tick) {
            this.owners = owners;
            this.tick = tick;
            this.box = new double[owners.length * 6];
            for (int i = 0; i < owners.length; i++) {
                AABB b = owners[i].partsBounds();
                int k = i * 6;
                this.box[k] = b.minX - PAD;
                this.box[k + 1] = b.minY - PAD;
                this.box[k + 2] = b.minZ - PAD;
                this.box[k + 3] = b.maxX + PAD;
                this.box[k + 4] = b.maxY + PAD;
                this.box[k + 5] = b.maxZ + PAD;
            }
            if (owners.length < GRID_FROM) {
                this.cells = null;
                return;
            }
            this.cells = new it.unimi.dsi.fastutil.longs.Long2ObjectOpenHashMap<>();
            for (int i = 0; i < owners.length; i++) {
                int k = i * 6;
                int x0 = cell(this.box[k]), x1 = cell(this.box[k + 3]), z0 = cell(this.box[k + 2]), z1 = cell(this.box[k + 5]);
                if ((long) (x1 - x0 + 1) * (z1 - z0 + 1) > 64) {
                    x1 = x0;   // a box spread over 64+ columns (it cannot be one of ours): kept in a column of its own...
                    z1 = z0;
                    this.wide = append(this.wide, i);   // ...and looked at by every query
                    continue;
                }
                for (int x = x0; x <= x1; x++) {
                    for (int z = z0; z <= z1; z++) {
                        long key = (long) x << 32 | (z & 0xFFFFFFFFL);
                        this.cells.put(key, append(this.cells.get(key), i));
                    }
                }
            }
        }

        int[] wide;

        static int cell(double v) {
            return (int) Math.floor(v) >> 4;
        }

        static int[] append(int[] list, int i) {
            if (list == null) {
                return new int[]{1, i};
            }
            if (list[0] + 1 == list.length) {
                list = java.util.Arrays.copyOf(list, list.length * 2);
            }
            list[++list[0]] = i;
            return list;
        }
    }

    /** From this many owners in the level the index is laid on a grid. */
    private static final int GRID_FROM = 24;

    /** Adds to a Level#getEntities result the parts that lie in the box (the owner itself is found by the engine). */
    public static void addParts(Level level, Entity except, AABB box, Predicate<? super Entity> filter, List<Entity> out) {
        PartOwners holder = (PartOwners) level;
        DinosaurEntity[] owners = holder.terrassic$partOwners();
        if (owners.length == 0) {
            return;
        }
        long now = level.getGameTime();
        Index index = holder.terrassic$partIndex();
        if (index == null || index.owners != owners || index.tick != now) {
            index = new Index(owners, now);
            holder.terrassic$setPartIndex(index);
        }
        boolean stale = false;
        if (index.cells == null) {
            for (int i = 0; i < owners.length; i++) {
                stale |= visit(index, i, level, except, box, filter, out);
            }
        } else {
            int x0 = Index.cell(box.minX), x1 = Index.cell(box.maxX), z0 = Index.cell(box.minZ), z1 = Index.cell(box.maxZ);
            if ((long) (x1 - x0 + 1) * (z1 - z0 + 1) > 64) {
                for (int i = 0; i < owners.length; i++) {   // a huge query box: every owner, as before
                    stale |= visit(index, i, level, except, box, filter, out);
                }
            } else {
                // an owner over several columns is met once per column: a query covering more than one remembers whom
                // it has seen (the list stays in the order of the owners, as before, only within each column)
                boolean many = x1 > x0 || z1 > z0;
                java.util.BitSet seen = many ? new java.util.BitSet(owners.length) : null;
                for (int x = x0; x <= x1; x++) {
                    for (int z = z0; z <= z1; z++) {
                        int[] list = index.cells.get((long) x << 32 | (z & 0xFFFFFFFFL));
                        if (list == null) {
                            continue;
                        }
                        for (int j = 1; j <= list[0]; j++) {
                            int i = list[j];
                            if (seen != null) {
                                if (seen.get(i)) {
                                    continue;
                                }
                                seen.set(i);
                            }
                            stale |= visit(index, i, level, except, box, filter, out);
                        }
                    }
                }
                if (index.wide != null) {
                    for (int j = 1; j <= index.wide[0]; j++) {
                        int i = index.wide[j];
                        if (seen == null || !seen.get(i)) {
                            stale |= visit(index, i, level, except, box, filter, out);
                        }
                    }
                }
            }
        }
        if (stale) {
            holder.terrassic$prunePartOwners();
        }
    }

    /** The exact test for one owner (true: it has gone, the list needs pruning). */
    private static boolean visit(Index index, int i, Level level, Entity except, AABB box, Predicate<? super Entity> filter, List<Entity> out) {
        double[] b = index.box;
        int k = i * 6;
        if (b[k] >= box.maxX || b[k + 3] <= box.minX || b[k + 1] >= box.maxY || b[k + 4] <= box.minY
                || b[k + 2] >= box.maxZ || b[k + 5] <= box.minZ) {
            return false;
        }
        DinosaurEntity owner = index.owners[i];
        if (owner.isRemoved() || owner.level() != level) {
            return true;
        }
        if (owner == except || !owner.partsActive() || !owner.partsBounds().intersects(box)) {
            return false;
        }
        for (DinoPart part : owner.parts()) {
            if (part != except && part.enabled() && part.getBoundingBox().intersects(box) && filter.test(part)) {
                out.add(part);
            }
        }
        return false;
    }

    /** The part with this id, for the server's interaction packets (its id follows its owner's). */
    public static Entity partById(ServerLevel level, int id) {
        for (int k = 1; k <= MAX_PARTS; k++) {
            if (level.getEntity(id - k) instanceof DinosaurEntity owner) {
                return owner.partById(id);
            }
        }
        return null;
    }
}
