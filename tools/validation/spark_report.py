#!/usr/bin/env python3
"""Reads a spark profile (.sparkprofile, saved by `spark profiler stop --save-to-file`) without spark's viewer and
splits the time of one thread between the mods, the way players read it (docs/DESEMPENHO_1_11.md, "Pacote de
otimização 1.11.2: servidor").

    python3 -B tools/validation/spark_report.py run/config/spark/profile-*.sparkprofile [--thread "Server thread"]

The mod of each frame is spark's own (`class_sources` and `method_sources` of the profile: a mixin handler counts for
the mod that injected it). "na pilha": the time of the samples where a frame of the mod is anywhere on the stack (an
Architectury event that calls our handler counts for both). Then, for Terrassic: the outermost of our methods on the
stack (who started the work), our innermost method (where our code was when it was sampled, vanilla below it included)
and each of our methods with its inclusive time.
No protobuf library: the wire format is decoded here (spark_sampler.proto of spark 1.10).
"""
import collections
import gzip
import sys


def varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return r, i


def fields(b):
    """(number, wire type, value) of each field of one message; length-delimited values stay as bytes."""
    i = 0
    n = len(b)
    while i < n:
        key, i = varint(b, i)
        f, w = key >> 3, key & 7
        if w == 0:
            v, i = varint(b, i)
        elif w == 1:
            v = b[i:i + 8]
            i += 8
        elif w == 2:
            ln, i = varint(b, i)
            v = b[i:i + ln]
            i += ln
        elif w == 5:
            v = b[i:i + 4]
            i += 4
        else:
            raise ValueError(f"wire type {w}")
        yield f, w, v


def doubles(v, w):
    import struct
    if w == 1:
        return [struct.unpack("<d", v)[0]]
    return list(struct.unpack(f"<{len(v) // 8}d", v))


def ints(v, w):
    if w == 0:
        return [v]
    out, i = [], 0
    while i < len(v):
        x, i = varint(v, i)
        out.append(x)
    return out


def node(b):
    d = {"cls": "", "method": "", "times": [], "refs": []}
    for f, w, v in fields(b):
        if f == 3:
            d["cls"] = v.decode()
        elif f == 4:
            d["method"] = v.decode()
        elif f == 8:
            d["times"] += doubles(v, w)
        elif f == 9:
            d["refs"] += ints(v, w)
    return d


def load(path):
    raw = open(path, "rb").read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    threads, cls_src, meth_src = [], {}, {}
    for f, w, v in fields(raw):
        if f == 2:
            t = {"name": "", "nodes": [], "times": [], "roots": []}
            for g, gw, gv in fields(v):
                if g == 1:
                    t["name"] = gv.decode()
                elif g == 3:
                    t["nodes"].append(node(gv))
                elif g == 4:
                    t["times"] += doubles(gv, gw)
                elif g == 5:
                    t["roots"] += ints(gv, gw)
            threads.append(t)
        elif f in (3, 4):
            k = val = ""
            for g, _, gv in fields(v):
                if g == 1:
                    k = gv.decode()
                elif g == 2:
                    val = gv.decode()
            (cls_src if f == 3 else meth_src)[k] = val
    return threads, cls_src, meth_src


def report(path, want="Server thread", top=25):
    threads, cls_src, meth_src = load(path)
    th = [t for t in threads if want.lower() in t["name"].lower()]
    if not th:
        print("threads:", [t["name"] for t in threads])
        return
    t = th[0]
    nodes = t["nodes"]

    def src(n):
        s = meth_src.get(n["cls"] + ";" + n["method"]) or cls_src.get(n["cls"])
        if not s and "$terrassic$" in n["method"]:
            s = "terrassic"
        return s

    def short(n):
        return n["cls"].rsplit(".", 1)[-1] + "." + n["method"]

    total = sum(t["times"]) or sum(sum(nodes[r]["times"]) for r in t["roots"])
    on = collections.Counter()
    outer = collections.Counter()
    inner = collections.Counter()
    incl = collections.Counter()

    # inclusive times per node; walk the tree once, with the sources and our methods already on the path
    def walk(i, path_srcs, our_path, first_ours):
        n = nodes[i]
        tm = sum(n["times"])
        s = src(n)
        new_srcs = path_srcs
        if s and s not in path_srcs:
            on[s] += tm
            new_srcs = path_srcs | {s}
        ours = s == "terrassic"
        fo = first_ours
        op = our_path
        if ours:
            name = short(n)
            if fo is None:
                fo = name
                outer[name] += tm
            if name not in our_path:
                incl[name] += tm
                op = our_path | {name}
        # our innermost method: this node is ours and no child path below has ours (approx: self time + vanilla below)
        child_ours = 0.0
        for c in n["refs"]:
            child_ours += walk(c, new_srcs, op, fo)
        if ours:
            inner[short(n)] += tm - child_ours
            return tm
        return child_ours

    import sys as _s
    _s.setrecursionlimit(100000)
    for r in t["roots"]:
        walk(r, frozenset(), frozenset(), None)
    print(f"# {path} ({t['name']}, {total / 1000:.1f} s amostrados)")
    print("  na pilha: " + ", ".join(f"{k} {100 * v / total:.1f}%" for k, v in on.most_common(12)))
    for title, c in (("Terrassic: quadro mais externo", outer), ("Terrassic: nosso quadro mais interno (com o vanilla abaixo)", inner),
                     ("Terrassic: inclusivo por método", incl)):
        print(f"  {title}:")
        for k, v in c.most_common(top):
            print(f"    {100 * v / total:5.2f}%  {k}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    th = "Server thread"
    if "--thread" in sys.argv:
        th = sys.argv[sys.argv.index("--thread") + 1]
        args = [a for a in args if a != th]
    if not args:
        sys.exit(__doc__)
    for f in args:
        report(f, th)
        print()
