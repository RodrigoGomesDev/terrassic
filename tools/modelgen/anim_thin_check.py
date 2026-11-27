#!/usr/bin/env python3
"""Proof that the thinned animations draw the same model (1.11.2, tools/modelgen/anim_thin.py).

For every species and every animation, poses the whole model (all cubes, hidden or not) with the animation.json of
git REF (default HEAD) and with the file on disk, both played as GeckoLib plays them (gecko_anim), every half tick
(40 poses a second, the frames between ticks included), and measures how far each cube corner moved, in model
pixels (1/16 of a block before the species' model scale). Prints per species the largest movement, the 99,9th
percentile and the animation where the largest one happened.

    build/menu-render-venv/bin/python -B tools/modelgen/anim_thin_check.py [--ref REV] [species ...]
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "handmade", "_engine"))
import gecko_anim as G  # noqa: E402
import geo  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ASSETS = os.path.join(ROOT, "common", "src", "main", "resources", "assets", "terrassic")
REL = "common/src/main/resources/assets/terrassic/animations/entity/"


def pose(an, t):
    p = {}
    for b, d in an.get("bones", {}).items():
        r = G.sample(d["rotation"], t) if "rotation" in d else [0.0, 0.0, 0.0]
        q = G.sample(d["position"], t) if "position" in d else [0.0, 0.0, 0.0]
        s = G.sample(d["scale"], t) if "scale" in d else None
        p[b] = ([-r[0], -r[1], r[2]], [-q[0], q[1], q[2]], s)
    return p


def points(spec, p):
    return np.concatenate([np.asarray(q, float).reshape(-1, 3) for _, q in geo.cube_points(spec, p)])


def check(args):
    sid, ref = args
    gpath = os.path.join(ASSETS, "geo", "entity", sid + ".geo.json")
    apath = os.path.join(ASSETS, "animations", "entity", sid + ".animation.json")
    if not (os.path.exists(gpath) and os.path.exists(apath)):
        return sid, None
    spec = geo.load_geo(gpath)
    old = json.loads(subprocess.run(["git", "show", f"{ref}:{REL}{sid}.animation.json"], cwd=ROOT,
                                    capture_output=True, check=True).stdout)["animations"]
    with open(apath) as f:
        new = json.load(f)["animations"]
    assert set(old) == set(new), sid
    worst = (0.0, "")
    moves = []
    for name, an in old.items():
        assert an.get("animation_length") == new[name].get("animation_length"), (sid, name)
        length = float(an.get("animation_length", 1.0))
        for i in range(int(length * 40) + 1):
            t = i / 40.0
            d = np.linalg.norm(points(spec, pose(an, t)) - points(spec, pose(new[name], t)), axis=1)
            m = float(d.max())
            moves.append(m)
            if m > worst[0]:
                worst = (m, f"{name.split('.')[-1]} @ {t:.3f} s")
    return sid, (worst, float(np.percentile(moves, 99.9)), float(np.mean(moves)), len(moves))


def main(argv):
    ref = "HEAD"
    if "--ref" in argv:
        i = argv.index("--ref")
        ref = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    ids = argv or sorted(f[:-len(".animation.json")] for f in os.listdir(os.path.join(ASSETS, "animations", "entity")))
    top = 0.0
    with ProcessPoolExecutor() as ex:
        for sid, r in ex.map(check, [(s, ref) for s in ids]):
            if r is None:
                print(f"{sid:22s} (no geo or animation)")
                continue
            (m, where), p999, mean, n = r
            top = max(top, m)
            print(f"{sid:22s} {n:6d} poses  largest {m:6.3f} px ({where})  99.9% {p999:6.3f} px  mean {mean:6.4f} px")
    print(f"largest corner movement in all species: {top:.3f} model px")


if __name__ == "__main__":
    main(sys.argv[1:])
