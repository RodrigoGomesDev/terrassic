#!/usr/bin/env python3
"""Dedicated server with several players far apart, measured with spark and JFR (docs/DESEMPENHO_1_11.md,
"Pacote de otimização 1.11.2: servidor", scenario "muitos bichos e muitos jogadores").

    caffeinate -dimsu python3 -B tools/validation/server_perf.py --eula-file build/.../eula.txt --players 8 \
        --revision HEAD --label depois1

A normal (or Terrassic, --world terrassic) world, view distance 8 and simulation distance 6, with the ecosystem on and
the day cycle running. The protocol clients of tools/validation/minecraft_client.py (creative, stationary, no
rendering) join one by one and are spread on a ring --spread blocks apart, so each has its own ecosystem around it (the
spawner works per player). After --warmup seconds the server records --duration seconds of spark (`spark profiler`,
the server thread, saved to a file and read by spark_report.py) and of its own JFR (`/jfr`, tick times read by
JfrSummary). The server is built from --revision in a temporary copy (load_profile.freeze_sources), so the before
and after are two revisions of the same tree.
"""
import argparse
import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_profile import dinosaur_count, freeze_sources, wait_line, wait_seconds  # noqa: E402
from local_server import ROOT, LocalServer  # noqa: E402
from minecraft_client import LocalClient  # noqa: E402
from check_project import assignment  # noqa: E402
import ast  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--loader", default="fabric", choices=["fabric", "forge"])
    ap.add_argument("--eula-file", type=Path, required=True)
    ap.add_argument("--players", type=int, default=8)
    ap.add_argument("--spread", type=int, default=160)
    ap.add_argument("--warmup", type=int, default=150)
    ap.add_argument("--duration", type=int, default=180)
    ap.add_argument("--revision", default="HEAD")
    ap.add_argument("--world", default="normal", choices=["normal", "terrassic"])
    ap.add_argument("--label", default="run")
    args = ap.parse_args()
    revision = subprocess.check_output(["git", "rev-parse", args.revision], cwd=ROOT, text=True).strip()
    props = {"view-distance": 8, "simulation-distance": 6, "max-players": args.players + 4, "allow-flight": "true",
             "level-seed": "20261126", "level-type": "minecraft:normal" if args.world == "normal" else "terrassic:terrassic",
             "generate-structures": "true", "spawn-monsters": "true", "generator-settings": "{}"}
    server = LocalServer(args.loader, args.eula_file, report="server-perf", properties=props)
    _, tmp = freeze_sources(server, revision)
    pack = server.directory / "world/datapacks/terrassic_perf"
    tag = pack / "data/terrassic_test/tags/entity_types/dinosaurs.json"
    tag.parent.mkdir(parents=True)
    table = ast.literal_eval(assignment(server.source_root / "tools/javagen/gen_resources.py", "SPECIES"))
    tag.write_text(json.dumps({"values": [f"terrassic:{n}" for n in sorted(table)]}))
    (pack / "pack.mcmeta").write_text(json.dumps({"pack": {"pack_format": 15, "description": "perf"}}))
    # spark's background profiler (on by default) makes "profiler start" stop it first and then start nothing
    (server.directory / "config" / "spark").mkdir(parents=True, exist_ok=True)
    (server.directory / "config" / "spark" / "config.json").write_text(json.dumps({"backgroundProfiler": False}))
    print(f"{args.label}: {revision[:10]} in {server.directory}", flush=True)
    clients = []
    result = {"label": args.label, "revision": revision, "players": args.players, "world": args.world}
    try:
        with tempfile.TemporaryDirectory(prefix="terrassic-jfr-") as classes:
            subprocess.run(["javac", "--release", "17", "-d", classes, str(ROOT / "tools/validation/java/JfrSummary.java")], check=True)
            server.start("perf", timeout=900, gradle_args=("-Pspark",))
            server.command("scoreboard objectives add reg_count dummy")
            server.command("gamerule doMobSpawning true")
            server.command("gamerule doDaylightCycle true")
            server.command("time set 9000")
            for i in range(args.players):
                c = LocalClient(server.port, f"TerraPerf{i:02d}", server.loader)
                c.wait_for(lambda cl: cl.knowledge is not None, timeout=60)
                clients.append(c)
                a = 2 * math.pi * i / max(1, args.players)
                r = args.spread * max(1, args.players) / (2 * math.pi) if args.players > 1 else 0
                x, z = int(r * math.cos(a)), int(r * math.sin(a))
                server.command(f"gamemode creative {c.name}")
                server.command(f"spreadplayers {x} {z} 0 8 false {c.name}")
                wait_seconds(3, clients)
            server.command("spark")   # spark swallows the first command it gets (its lazy start)
            print(f"{args.label}: warm-up {args.warmup} s", flush=True)
            wait_seconds(args.warmup, clients)
            result["dinosaurs_start"] = dinosaur_count(server)
            before = set((server.directory / "debug").glob("*.jfr"))
            cur = len(server.lines)
            server.command("jfr start")
            wait_line(server, cur, "JFR profiling started")
            server.command("spark profiler start --force-java-sampler")
            t0 = time.monotonic()
            wait_seconds(args.duration, clients)
            cur = len(server.lines)
            server.command("spark profiler stop --save-to-file")
            server.command("jfr stop")
            wait_line(server, cur, "JFR profiling stopped and dumped to", timeout=60)
            result["seconds"] = round(time.monotonic() - t0, 1)
            time.sleep(5)
            rec = (set((server.directory / "debug").glob("*.jfr")) - before).pop()
            s = subprocess.run(["java", "-cp", classes, "JfrSummary", str(rec)], text=True, capture_output=True, check=True)
            result.update(json.loads(s.stdout))
            result["jfr"] = str(rec)
            result["dinosaurs_end"] = dinosaur_count(server)
            spark = sorted((server.directory / "config" / "spark").rglob("*.sparkprofile"), key=lambda p: p.stat().st_mtime)
            result["spark"] = str(spark[-1]) if spark else None
    finally:
        for c in clients:
            c.close()
        try:
            server.stop()
        finally:
            tmp.cleanup()
    out = ROOT / "build" / "server-perf" / f"{args.label}.json"
    out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    if result.get("spark"):
        subprocess.run([sys.executable, "-B", str(ROOT / "tools/validation/spark_report.py"), result["spark"]])


if __name__ == "__main__":
    main()
