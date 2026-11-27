#!/usr/bin/env python3
"""Reads the JFR recording of the world generation run (client/dev/GenPerfTest, TERRASSIC_GENPERF=1) and splits the
samples of the server thread and of the generation workers (Worker-Main-*) between Architectury, Terrassic and the
rest (docs/DESEMPENHO_1_11.md, "Geração de mundo (1.12)").

    TERRASSIC_GENPERF=1 TERRASSIC_GENPERF_LABEL=antes caffeinate -dimsu ./gradlew :fabric:runClient
    python3 -B tools/validation/genperf_report.py fabric/run/perf/terrassic_genperf_antes.jfr [more.jfr ...]

Two attributions:
- "na pilha": a source counts when any frame of the sample is its own (Spark's "sources" view adds a mod's frames
  this way: an Architectury event that calls our handler counts for both);
- "próprio": the innermost frame that belongs to a mod (com.terrassic, dev.architectury, or a mixin handler with
  $terrassic$/$architectury$ in its name), the rest is vanilla.
Then, for the samples with Architectury on the stack: the Terrassic method it called (the outermost of ours above it)
and the vanilla/loader method that called it (the frame under its outermost frame).
"""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from perf_report import samples  # noqa: E402


def source(cls, method):
    if cls.startswith("com.terrassic.client.dev."):
        return "dev"
    if cls.startswith("com.terrassic.") or "$terrassic$" in method:
        return "terrassic"
    if cls.startswith("dev.architectury.transformer."):
        return None     # the dev launcher (TransformerRuntime.main is the root of every stack in runClient)
    if cls.startswith("dev.architectury.") or "$architectury$" in method:
        return "architectury"
    if cls.startswith("net.fabricmc.") or "$fabric" in method:
        return "fabric"
    if cls.startswith("software.bernie.") or "$geckolib$" in method:
        return "geckolib"
    if cls.startswith("jdk.jfr") or cls.startswith("jdk.internal.event"):
        return "jfr"
    return None


def group(thread):
    if thread.startswith("Worker-Main"):
        return "Worker-Main"
    if thread in ("Server thread", "Render thread"):
        return thread
    return None


def short(c, m):
    return c.rsplit(".", 1)[-1] + "." + m


def report(path, top=15):
    tot = collections.Counter()
    on = {g: collections.Counter() for g in ("Server thread", "Worker-Main", "Worker-Main (malhas do cliente)", "Render thread")}
    own = {g: collections.Counter() for g in on}
    arch_calls = {g: collections.Counter() for g in on}
    arch_callers = {g: collections.Counter() for g in on}
    ours_inner = {g: collections.Counter() for g in on}
    ours_outer = {g: collections.Counter() for g in on}
    vanilla_leaf = {g: collections.Counter() for g in on}
    dispatch = collections.Counter()     # Architectury on the stack with none of our frames above it: the dispatch itself
    for thread, frames in samples(path):
        g = group(thread or "")
        if g is None:
            continue
        if g == "Worker-Main" and any("ChunkRenderDispatcher" in c for c, _ in frames):
            g = "Worker-Main (malhas do cliente)"   # the client's chunk meshes share the pool: not world generation
        tot[g] += 1
        srcs = [source(c, m) for c, m in frames]
        if "dev" in srcs:
            on[g]["(medida)"] += 1
            continue
        for s in set(srcs):
            if s:
                on[g][s] += 1
        inner = next((s for s in srcs if s), "vanilla")
        own[g][inner] += 1
        if "terrassic" in srcs:
            i = srcs.index("terrassic")
            ours_inner[g][short(*frames[i])] += 1
            j = len(srcs) - 1 - srcs[::-1].index("terrassic")
            ours_outer[g][short(*frames[j])] += 1
            vanilla_leaf[g][short(*frames[0])] += 1
        if "architectury" in srcs:
            last = len(srcs) - 1 - srcs[::-1].index("architectury")     # outermost Architectury frame
            caller = frames[last + 1] if last + 1 < len(frames) else ("?", "?")
            arch_callers[g][short(*caller)] += 1
            # what Architectury runs: our outermost frame above it, or else the innermost frame
            above = [k for k in range(last) if srcs[k] == "terrassic"]
            called = short(*frames[above[-1]]) if above else "(sem Terrassic acima) " + short(*frames[0])
            arch_calls[g][called] += 1
            if not above:
                dispatch[g] += 1
    print(f"# {os.path.basename(path)}")
    for g in on:
        n = tot[g]
        if not n:
            continue
        print(f"\n== {g}: {n} amostras")
        print("  na pilha: " + ", ".join(f"{s} {100.0 * k / n:.1f}%" for s, k in on[g].most_common()))
        print("  próprio:  " + ", ".join(f"{s} {100.0 * k / n:.1f}%" for s, k in own[g].most_common()))
        print(f"  Architectury: despacho {100.0 * dispatch[g] / n:.2f}%, ouvintes nossos "
              f"{100.0 * (on[g]['architectury'] - dispatch[g]) / n:.2f}%")
        for title, c in (("Architectury chamado por", arch_callers[g]), ("Architectury roda (nosso quadro mais externo acima dele)", arch_calls[g]),
                         ("Terrassic: quadro mais externo", ours_outer[g]), ("Terrassic: quadro mais interno", ours_inner[g]),
                         ("Terrassic: folha (vanilla chamado por nós)", vanilla_leaf[g])):
            if c:
                print(f"  {title}:")
                for name, k in c.most_common(top):
                    print(f"    {100.0 * k / n:5.1f}%  {k:6d}  {name}")
    return tot, on


def wall_report(path, top=12):
    """The wall-clock samples of the server thread (GenPerfTest's own sampler, the way spark's sampler sees it: waiting
    counts). Each line is "count<TAB>STATE;root;...;leaf"."""
    total = 0
    on = collections.Counter()
    waiting = collections.Counter()
    blocked_by = collections.Counter()
    arch_runs = collections.Counter()
    ours_outer = collections.Counter()
    for line in open(path, encoding="utf-8"):
        n, _, rest = line.rstrip("\n").partition("\t")
        n = int(n)
        parts = rest.split(";")
        state, frames = parts[0], parts[1:][::-1]    # the file has the leaf first; root first here
        cm = [tuple(f.rsplit(".", 1)) if "." in f else (f, "") for f in frames]
        srcs = [source(c, m) for c, m in cm]
        total += n
        if "dev" in srcs:
            on["(medida)"] += n
            continue
        for s_ in set(srcs):
            if s_:
                on[s_] += n
        # a tick blocked on a chunk: ServerChunkCache.getChunk waiting (managedBlock) for the generator
        if any(c.endswith("ServerChunkCache") and m == "getChunk" for c, m in cm) and any(m == "managedBlock" for _, m in cm):
            waiting["esperando chunk (getChunk síncrono)"] += n
            k = min(i for i, (c, m) in enumerate(cm) if c.endswith("ServerChunkCache") and m == "getChunk")
            chain = " > ".join(short(*cm[i]) for i in range(max(0, k - 5), k))
            mine = [i for i in range(k) if srcs[i] == "terrassic"]
            blocked_by[(short(*cm[mine[-1]]) + " ... " if mine else "") + chain] += n
        elif state != "RUNNABLE":
            waiting["parado (" + state + ") " + short(*cm[-1])] += n
        if "architectury" in srcs:
            first = srcs.index("architectury")
            mine = [i for i in range(first, len(srcs)) if srcs[i] == "terrassic"]
            arch_runs[short(*cm[mine[0]]) if mine else "(sem Terrassic abaixo) " + short(*cm[-1])] += n
        if "terrassic" in srcs:
            ours_outer[short(*cm[srcs.index("terrassic")])] += n
    print(f"# {os.path.basename(path)} (relógio de parede da thread do servidor, {total} amostras)")
    print("  na pilha: " + ", ".join(f"{s_} {100.0 * k / total:.1f}%" for s_, k in on.most_common()))
    for title, c in (("esperas", waiting), ("quem esperou chunk (nosso quadro ... cadeia até getChunk)", blocked_by),
                     ("Architectury roda (nosso quadro mais externo abaixo dele)", arch_runs),
                     ("Terrassic: quadro mais externo", ours_outer)):
        if c:
            print(f"  {title}:")
            for name, k in c.most_common(top):
                print(f"    {100.0 * k / total:5.1f}%  {k:6d}  {name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for f in sys.argv[1:]:
        if f.endswith(".wall.txt"):
            wall_report(f)
        else:
            report(f)
        print()
