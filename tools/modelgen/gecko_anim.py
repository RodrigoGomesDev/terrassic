"""A bone channel of an animation.json evaluated exactly as GeckoLib 4.8 plays it (1.11.2, docs/DESEMPENHO_1_11.md).

GeckoLib (BakedAnimationsAdapter.buildKeyframeStack + addSplineArgs, EasingType.CatmullRomEasing) turns the keys
t0 < t1 < ... of a channel into segments: segment i runs from key i-1 to key i, uses the lerp mode of key i, and a
"catmullrom" segment is the Catmull-Rom spline through (p0, p1, p2, p3) = (v[i-1], v[i-1], v[i], v[i+1]) (GeckoLib
passes the previous segment's END value as p0, which is p1 itself; the last key repeats itself as p3). Before the first
key the value is v[0] (the first segment, from 0 to t0, starts and ends at v[0]); from the last key on, v[-1].

The tools that pose the models (geo.py, jsongif.py, javagen/parts.py) and the key thinner (anim_thin.py) all read the
channels through here, so they see what the game shows whatever keys the file keeps.
"""

def channel_keys(ch):
    """(times, values n x 3, linear n bools) of a channel as written in the file (dict of time -> key, or one value)."""
    if not isinstance(ch, dict) or {"post", "pre", "vector"} & set(ch):
        v = _vec(ch)
        import numpy as np
        return np.array([0.0]), np.array([v], float), np.array([True])
    import numpy as np
    items = sorted(((float(t), k) for t, k in ch.items()), key=lambda p: p[0])
    times = np.array([t for t, _ in items], float)
    vals = np.array([_vec(k) for _, k in items], float)
    lin = np.array([not (isinstance(k, dict) and k.get("lerp_mode", "linear") == "catmullrom") for _, k in items])
    return times, vals, lin


def _vec(k):
    if isinstance(k, dict):
        k = k.get("post", k.get("vector", k.get("pre")))
    if isinstance(k, (int, float)):
        k = [k, k, k]
    return [float(x) if not isinstance(x, str) else 0.0 for x in k]


def evaluate(times, vals, lin, ts):
    """The channel at the times ts (array), n x 3, as GeckoLib computes it."""
    import numpy as np
    ts = np.atleast_1d(np.asarray(ts, float))
    n = len(times)
    out = np.empty((len(ts), 3))
    i = np.searchsorted(times, ts, side="right")    # the segment that ends at the first key later than t
    last = i >= n
    out[last] = vals[-1]
    first = i == 0
    if first.any():
        if n == 1 or lin[0]:
            out[first] = vals[0]
        else:   # catmullrom from 0 to t0: (v0, v0, v0, v1)
            u = (ts[first] / times[0])[:, None]
            out[first] = _spline(u, vals[0], vals[0], vals[0], vals[1])
    mid = ~(last | first)
    if mid.any():
        k = i[mid]
        t0 = times[k - 1]
        t1 = times[k]
        u = ((ts[mid] - t0) / np.maximum(t1 - t0, 1e-12))[:, None]
        p1 = vals[k - 1]
        p2 = vals[k]
        p3 = vals[np.minimum(k + 1, n - 1)]
        res = _spline(u, p1, p1, p2, p3)
        straight = lin[k]
        if straight.any():
            res[straight] = (p1 + (p2 - p1) * u)[straight]
        out[mid] = res
    return out


def _spline(u, p0, p1, p2, p3):
    return 0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                  + (3 * p1 - p0 - 3 * p2 + p3) * u * u * u)


def sample(ch, t):
    """One channel of the file at time t (seconds), as a list of 3 floats (plain Python: no numpy needed)."""
    if not isinstance(ch, dict) or {"post", "pre", "vector"} & set(ch):
        return _vec(ch)
    keys = sorted((float(k), _vec(v), not (isinstance(v, dict) and v.get("lerp_mode", "linear") == "catmullrom"))
                  for k, v in ch.items())
    n = len(keys)
    i = next((k for k in range(n) if keys[k][0] > t), n)
    if i == n:
        return list(keys[-1][1])
    if i == 0:
        if n == 1 or keys[0][2]:
            return list(keys[0][1])
        u = t / keys[0][0]
        v0, v1 = keys[0][1], keys[1][1]
        return [_spline1(u, a, a, a, b) for a, b in zip(v0, v1)]
    t0, p1, _ = keys[i - 1]
    t1, p2, straight = keys[i]
    p3 = keys[min(i + 1, n - 1)][1]
    u = (t - t0) / max(t1 - t0, 1e-12)
    if straight:
        return [a + (b - a) * u for a, b in zip(p1, p2)]
    return [_spline1(u, a, a, b, c) for a, b, c in zip(p1, p2, p3)]


def _spline1(u, p0, p1, p2, p3):
    return 0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                  + (3 * p1 - p0 - 3 * p2 + p3) * u * u * u)
