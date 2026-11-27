#!/usr/bin/env python3
"""Takes out of the animation.json files the keyframes the eye cannot miss (1.11.2, docs/DESEMPENHO_1_11.md,
"Pacote de otimização 1.11.2: cliente").

The handmade rigs bake every channel at 20 keys a second (one per tick: 1,3 million keys in 59 files, 118 MB of
JSON). GeckoLib keeps three Keyframe objects per key and, every frame, walks each channel from its first key to find
the current one. Most of those keys sit on the curve the neighbours already draw.

A key goes when the channel WITHOUT it, played the way GeckoLib plays it (gecko_anim.evaluate: its own Catmull-Rom
and linear segments), stays within TOL of the ORIGINAL channel at every instant (sampled 8 times a tick, plus every
original key): rotation 0,05 degree, position 0,01 pixel (1/1600 of a block), scale 0,0005. The kept keys are the
original ones, untouched (same time, value and lerp mode); the first and the last key of every channel stay, so the
animation's length, its loop seam and every blow's timing are the same. Always compared with the original curve,
never with a thinned one, so errors never add up.

A thinned file is recorded with its SHA-1 in tools/modelgen/anim_thin_done.json and left alone afterwards (thinning
a thinned file again would compare with a curve that already moved): the tool is safe to run again, and a model build
thins only the file it wrote (geo_cull.after_build calls it).

    build/menu-render-venv/bin/python -B tools/modelgen/anim_thin.py [species ...] [--dry]

Proof (whole posed models against the version in git): tools/modelgen/anim_thin_check.py.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gecko_anim as G  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ANIM_DIR = os.path.join(ROOT, "common", "src", "main", "resources", "assets", "terrassic", "animations", "entity")
TOL = {"rotation": 0.05, "position": 0.01, "scale": 0.0005}
PER_TICK = 8


DONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "anim_thin_done.json")


def _sha(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def _done():
    try:
        with open(DONE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def thin_channel(ch, tol):
    """The keys of one channel that must stay (a new dict, same key strings and objects)."""
    keys = sorted(ch.items(), key=lambda p: float(p[0]))
    times, vals, lin = G.channel_keys(dict(keys))
    n = len(times)
    if n < 3:
        return dict(keys)
    step = 0.05 / PER_TICK
    ts = np.unique(np.concatenate([np.arange(times[0], times[-1] + 1e-9, step), times]))
    ref = G.evaluate(times, vals, lin, ts)
    keep = list(range(n))   # indices of kept keys, in order
    pos = 1                 # position in keep of the candidate
    while pos < len(keep) - 1:
        trial = keep[:pos] + keep[pos + 1:]
        # the segments that change: the one ending at the previous kept key (its p3 was v[j]) and the merged one;
        # a segment ending at key k reads keys k-1, k and k+1
        s = max(pos - 2, 0)
        idx = np.array(trial[s:min(pos + 2, len(trial))])
        a = np.searchsorted(ts, times[trial[s]], side="left")
        b = np.searchsorted(ts, times[trial[pos]], side="right")
        got = G.evaluate(times[idx], vals[idx], lin[idx], ts[a:b])
        if np.max(np.abs(got - ref[a:b])) <= tol:
            keep = trial
        else:
            pos += 1
    return {keys[i][0]: keys[i][1] for i in keep}


def thin_animations(anims):
    """Thins every channel of an "animations" dict in place; (keys before, keys after)."""
    before = after = 0
    for an in anims.values():
        for bone in an.get("bones", {}).values():
            for kind, ch in list(bone.items()):
                if not isinstance(ch, dict) or {"post", "pre", "vector"} & set(ch):
                    continue
                before += len(ch)
                bone[kind] = thin_channel(ch, TOL.get(kind, TOL["position"]))
                after += len(bone[kind])
    return before, after


def write(path, data):
    """Compact JSON (no indentation: half the bytes, the same numbers)."""
    with open(path, "w") as f:
        json.dump(data, f, separators=(",", ":"))
        f.write("\n")


def thin_species(sid, dry=False):
    path = os.path.join(ANIM_DIR, sid + ".animation.json")
    if not os.path.exists(path):
        return sid, 0, 0, 0, 0, "no file"
    size0 = os.path.getsize(path)
    with open(path) as f:
        data = json.load(f)
    anims = data.get("animations", {})
    if _done().get(sid) == _sha(path):
        return sid, 0, 0, size0, size0, "already thinned"
    before, after = thin_animations(anims)
    if dry:
        return sid, before, after, size0, -1, "dry"
    write(path, data)
    return sid, before, after, size0, os.path.getsize(path), _sha(path)


def _record(results):
    done = _done()
    for sid, b, a, s0, s1, msg in results:
        if len(msg) == 40:
            done[sid] = msg
    with open(DONE, "w") as f:
        json.dump(dict(sorted(done.items())), f, indent=1)
        f.write("\n")


def after_build(sid):
    """Called by geo_cull.after_build at the end of a model build: thins the file this build wrote."""
    r = thin_species(sid)
    _record([r])
    print("anim_thin:", *r[:3])


def species_ids():
    return sorted(f[:-len(".animation.json")] for f in os.listdir(ANIM_DIR) if f.endswith(".animation.json"))


def main(argv):
    dry = "--dry" in argv
    ids = [a for a in argv if not a.startswith("--")] or species_ids()
    tb = ta = sb = sa = 0
    with ProcessPoolExecutor() as ex:
        results = list(ex.map(thin_species, ids, [dry] * len(ids)))
    if not dry:
        _record(results)
    if True:
        for sid, b, a, s0, s1, msg in results:
            tb += b
            ta += a
            sb += s0
            sa += max(s1, 0)
            print(f"{sid:24s} keys {b:8d} -> {a:7d} ({(1 - a / b) * 100 if b else 0:5.1f}% out)  "
                  f"{s0 / 1e6:6.2f} MB -> {max(s1, 0) / 1e6:5.2f} MB  {msg}")
    print(f"total keys {tb} -> {ta}; bytes {sb / 1e6:.1f} MB -> {sa / 1e6:.1f} MB")


if __name__ == "__main__":
    main(sys.argv[1:])
