#!/usr/bin/env python3
"""Reads fabric/run/terrassic_behavior_report.txt after the in-game battery and says what passed and what failed.

Run the battery first (sound muted, see the memory note "patches estaveis"):
    TERRASSIC_BEHAVIOR_TEST=1 TERRASSIC_BEHAVIOR_SPECIES=regressao ./gradlew :fabric:runClient --args="--quickPlaySingleplayer partes"
then:
    python3 tools/validation/behavior_regression.py [report]

Each check comes from a bug that reached players or nearly did (1.9.0 -> 1.9.1): spinning jaws, flipped legs, bouncing
in the water, the carcass turned to another angle, raptors asleep at spawn, sea hunters killing fish after fish, herds
and hunters asleep side by side, the calf never picked, duels that never start. The images (rexmotion_gait_*, _jaw_,
_water_, _duel_) still have to be looked at: a number cannot see an elbow bent the wrong way.
"""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fabric/run/terrassic_behavior_report.txt"
text = open(path, encoding="utf-8").read()
results = []


def check(name, ok, detail):
    results.append((name, ok, detail))


# jaws: no jaw may turn more than 90 deg from its open to its shut (they spun thousands of degrees in 1.9.0)
jaws = re.findall(r"jaw (\w+): standing after the run, from (-?[\d.]+) to (-?[\d.]+) deg", text)
check("mandíbulas presentes", len(jaws) >= 15, f"{len(jaws)} espécies medidas")
for sp, lo, hi in jaws:
    span = float(hi) - float(lo)
    # no jaw bone found on the client gives +-3.4e38: that is no measure, not a pass
    check(f"mandíbula {sp}", 0.0 <= span <= 90.0, f"abre {span:.0f} graus")

# legs, in two parts. The files: no leg bone in a walk or a run may turn faster than the exporter's limiter
# (anim2.LEG_RATE, 1500 deg/s = 75 a tick); a joint flipping in the keys shows here. In the game: a gait plays at most
# 1.5x (DinosaurEntity.gaitSpeed), so a fast run legitimately reaches 112 a tick (the Pachycephalosaurus run measured
# 107-118 on both versions, 07/11); more than 125 is a pose coming from somewhere else, not the cycle.
import json, os
LEG = re.compile(r"(thigh|shin|foot|arm|forearm|hand|upper|lower)_?[lr]?$|_(l|r)$")
anims = "common/src/main/resources/assets/terrassic/animations/entity"
for sp, _ in re.findall(r"gait (\w+): legs turn at most (-?[\d.]+) deg", text):
    f = os.path.join(anims, f"{sp}.animation.json")
    if not os.path.exists(f):
        continue
    data = json.load(open(f))["animations"]
    worst, where = 0.0, ""
    for g in ("walk", "run"):
        an = data.get(f"animation.{sp}.{g}")
        if not an:
            continue
        for bone, ch in an.get("bones", {}).items():
            if not LEG.search(bone) or not isinstance(ch.get("rotation"), dict):
                continue
            r = ch["rotation"]
            ks = sorted(r, key=float)
            val = lambda k: (r[k].get("post", r[k]) if isinstance(r[k], dict) else r[k])
            for k0, k1 in zip(ks, ks[1:]):
                dt = float(k1) - float(k0)
                if dt <= 0:
                    continue
                for q in range(3):
                    a0, a1 = val(k0)[q], val(k1)[q]
                    if isinstance(a0, (int, float)) and isinstance(a1, (int, float)):
                        rate = abs(a1 - a0) / dt
                        if rate > worst:
                            worst, where = rate, f"{g} {bone} {k0}s"
    check(f"pernas {sp} (arquivo)", worst <= 1550.0, f"{worst:.0f} graus/s no máximo ({where})")
for sp, j in re.findall(r"gait (\w+): legs turn at most (-?[\d.]+) deg", text):
    check(f"pernas {sp}", 0.0 <= float(j) <= 125.0, f"maior salto {float(j):.0f} graus por tick")
for sp in re.findall(r"frame \d+: the animal is gone.*", text):
    check("bicho sumiu na caminhada", False, sp)

# water: the Deinosuchus floats, no hops
m = re.search(r"deinosuchus: (\d+) hops in 10 s", text)
check("Deinossuco na água", m is not None and int(m.group(1)) <= 3, f"{m.group(1) if m else '?'} quiques")

# carcass: lies at the angle of death (it turned south in 1.8.1)
m = re.search(r"body yaw at death (-?[\d.]+)", text)
n = re.search(r"carcasses on the client: (\d+), yaw (-?[\d.]+)", text)
if m and n:
    diff = abs((float(m.group(1)) - float(n.group(2)) + 180) % 360 - 180)
    check("carcaça no ângulo da morte", int(n.group(1)) == 1 and diff < 5.0, f"diferença {diff:.1f} graus")
else:
    check("carcaça no ângulo da morte", False, "sem medida")

# sleep: a Velociraptor spawned by day is awake; sea hunters do not kill fish after fish
check("Velociraptor acordado ao nascer de dia", "spawned at 07:00, 5 s later: awake" in text, "")
m = re.search(r"with 12 fish for 60 s: (\d+) killed", text)
check("caçador do mar saciado", m is not None and int(m.group(1)) <= 3, f"{m.group(1) if m else '?'} peixes em 60 s")

# night: no sleeping herbivore within 16 blocks of a predator
m = re.search(r"sleeping herbivores: nearest predator ([\d.]+) blocks at the closest, ([\d.]+) on average; (\d+) within 16", text)
check("noite: presa longe do predador", m is not None and int(m.group(3)) == 0, m.group(0) if m else "sem medida")

# hunting: the calf first, never a grown sauropod
check("o mais fraco primeiro", "its target is THE CALF" in text, "")
check("topo não caça saurópode adulto", "far: its target is argentinosaurus" not in text, "")

# duels: every pair fights (lunges or blows landed on each side)
for pair, block in re.findall(r"== Duel: (\w+ against \w+)\n((?:    .*\n)+)", text):
    landed = sum(int(x) for x in re.findall(r"landed (\d+)", block))
    check(f"duelo {pair}", landed > 0, f"{landed} golpes acertados")

# behaviour (1.9.5): a hunter brought low runs and heals; a chase that cannot land a blow is given up
m = re.search(r"10 s later ([\d.]+) blocks from its attacker", text)
check("predador ferido foge", m is not None and float(m.group(1)) > 16.0, f"{m.group(1) if m else '?'} blocos do atacante")
m = re.search(r"100 s later: health (\d+)%", text)
check("selvagem se cura", m is not None and int(m.group(1)) >= 35, f"{m.group(1) if m else '?'}% depois de 100 s")
check("desiste da perseguição", "target none (gave up)" in text and "stays given up" in text, "")

# water (1.9.5): no land animal hops while it swims
for sp in ("edmontosaurus", "triceratops", "tyrannosaurus"):
    m = re.search(sp + r": (\d+) hops in 10 s", text)
    if m:
        check(f"{sp} nadando", int(m.group(1)) <= 3, f"{m.group(1)} quiques")

# steps (1.9.5): the model never jumps a whole block in a tick on a 1-block step
for sp, box, drawn in re.findall(r"  (\w+): box jumps up to ([\d.]+) blocks in a tick, the model up to ([\d.]+)", text):
    if sp == "velociraptor":
        continue        # a small one hops the step: the arc is smooth already
    check(f"degrau {sp}", float(drawn) <= 0.4, f"caixa {box}, modelo {drawn} bloco por tick")

# territory and pack (1.9.5)
check("território: sem aviso fora do alcance", "player 9 blocks off, 4 s: warning false, target none" in text, "")
check("território: ataca quem fica perto", "the player (charged)" in text, "")
m = re.search(r"pack (\d+), pack bonus \+(\d+)%", text)
check("bônus de bando", m is not None and int(m.group(1)) == 2 and int(m.group(2)) == 30, m.group(0) if m else "sem medida")

# paths (1.9.5): every walker gets through the pillars (a straight-line navigation once left three of four stuck)
for sp, how in re.findall(r"  (\w+): body turned \d+ deg in all, (arrived in [\d.]+ s|DID NOT ARRIVE in 30 s)", text):
    check(f"caminho {sp}", how.startswith("arrived"), how)

# 1.10.1, behaviour (docs/estudos/12, sections 6-7): each phase ran the 1.9.5 way and the new one side by side
def line(prefix):
    m = re.search(r"^  " + re.escape(prefix) + r".*$", text, re.M)
    return m.group(0) if m else ""

roar, loud, oldroar = line("roar: "), line("loud roar: "), line("roar (1.9.5): ")
check("rugido: o pequeno foge", "velociraptor at 10: FLED" in roar, roar[:90] or "sem medida")
check("rugido: o grande fica", "triceratops at 12: stayed" in roar and "triceratops at 12: stayed" in loud, "")
check("rugido normal não chega a 32", "velociraptor at 32: stayed" in roar, "")
check("rugido alto chega a 32", "velociraptor at 32: FLED" in loud, "")
check("rugido 1.9.5 sem medo", oldroar != "" and "FLED" not in oldroar, "")

def aggro(sp, how, d, old=False):
    m = re.search(r"aggro %s, player %s at %d%s: target (\w+)" % (sp, how, d, re.escape(" (1.9.5)") if old else ""), text)
    return m.group(1) if m else "?"
check("alcance: carnotauro nota a 20", aggro("carnotaurus", "standing", 20) == "PLAYER", "")
check("alcance: carnotauro não nota a 26", aggro("carnotaurus", "standing", 26) == "none", "1.9.5: " + aggro("carnotaurus", "standing", 26, True))
check("alcance: agachado a 20 passa", aggro("carnotaurus", "crouching", 20) == "none", "")
check("alcance: raptor (pequeno) nota a 14, não a 18", aggro("velociraptor", "standing", 14) == "PLAYER" and aggro("velociraptor", "standing", 18) == "none", "")
check("alcance: agachado a 14 passa pelo raptor", aggro("velociraptor", "crouching", 14) == "none", "")

m = re.search(r"^ +eggs taken: .*$", text, re.M)
egg = m.group(0) if m else ""
check("ovo: adultos a 22 blocos vêm", "at 22 target PLAYER" in egg, egg[:100] or "sem medida")
check("ovo: o corredor foge", "edmontosaurus fled true" in egg, "")
check("ovo: a raiva volta ao alvo", "PLAYER again, enraged true" in text, "")
check("ovo: a raiva acaba em 60 s", "61 s after: enraged false" in text, "")

helpl = [l for l in re.findall(r"^  triceratops at 6 .*$", text, re.M)]
newhelp = helpl[-1] if helpl else ""
check("ajuda: a manada a 16 vem", "triceratops at 6 CHARGES" in newhelp and "triceratops at 12 CHARGES" in newhelp, newhelp[:80] or "sem medida")
check("ajuda: fora dos 16 fica", "triceratops at 22 stays" in newhelp, "")
check("ajuda: o bando a 24 vem, a 30 fica", "velociraptor at 20 CHARGES" in newhelp and "velociraptor at 30 stays" in newhelp, "")
check("ajuda: corredores e filhote correm", "edmontosaurus at 10 RUNS" in newhelp and "calf at 8 RUNS" in newhelp, "")

m = re.search(r"^  calf put 14 blocks from its mother, 10 s later: ([\d.]+)", text, re.M)
check("filhote volta para perto da mãe", m is not None and float(m.group(1)) <= 6.5, f"{m.group(1) if m else '?'} blocos dela")
m = re.search(r"^  a velociraptor 4 blocks from the calf, 5 s later: calf ([\d.]+) blocks from it, ([\d.]+) from its mother", text, re.M)
check("filhote se afasta do predador e fica com a mãe", m is not None and float(m.group(1)) > 5.0 and float(m.group(2)) <= 6.5,
      m.group(0)[2:] if m else "sem medida")

h = re.findall(r"^  (\(1\.9\.5\) )?6 edmontosaurus, 90 s: spread ([\d.]+) .*?alignment ([\d.]+) .*travelled ([\d.]+)", text, re.M)
old = [x for x in h if x[0]]
new = [x for x in h if not x[0]]
if old and new:
    check("manada junta", float(new[-1][1]) <= max(8.0, float(old[-1][1])), f"espalhamento {new[-1][1]} (1.9.5: {old[-1][1]})")
    # how far a herd goes in 90 s is chance (one stroll more or less); together is the measure
    samples = re.findall(r"6 edmontosaurus, 90 s:.*over (\d+) samples", text)
    check("manada anda alinhada", (samples and int(samples[-1]) == 0) or float(new[-1][2]) >= 0.5, f"alinhamento {new[-1][2]}, andou {new[-1][3]} (1.9.5: {old[-1][3]})")
    # walking in place (the playtest saw two Gallimimus push against each other for 11 s): the new herd goal itself
    # never does it for long (it gives up after 2 s); the old goals keep a few seconds of it, in both versions alike
    st = re.findall(r"6 edmontosaurus, 90 s:.*walking in place (\d+) animal-seconds \{([^}]*)\}", text)
    if len(st) >= 2:
        hm = re.search(r"HerdMoveGoal=(\d+)", st[-1][1])
        check("manada sem andar no lugar", (int(hm.group(1)) if hm else 0) <= 4 and int(st[-1][0]) <= int(st[0][0]) + 12,
              f"{st[-1][0]} bicho-segundos {{{st[-1][1]}}} (1.9.5: {st[0][0]})")
else:
    check("manada junta", False, "sem medida")

q = line("species with generic quirks: ")
check("manias só onde não há gestos próprios", q != "" and not any(sp + " [" in q for sp in ("tyrannosaurus", "velociraptor", "giganotosaurus", "therizinosaurus")), q[2:90])
m = re.search(r"3 idle ankylosaurus, 120 s: (\d+) quirks played", text)
check("manias tocam", m is not None and int(m.group(1)) >= 1, f"{m.group(1) if m else '?'} em 120 s")

for sp, how, o, n in re.findall(r"feet (\w+) \(([^)]+)\): 1\.9\.5 off by (-?[\d.]+) .*?; new (-?[\d.]+)", text):
    # the correction has small limits (the body drops half a block at most): a one-block step is not closed, it is halved
    # (the triceratops' idle and graze move its front feet: the flat-ground calibration is a few tenths noisy)
    # release gate: never worse than 1.9.5 (0.05 of calibration noise); the gain is shown, a case that does not gain is
    # flagged in the detail (08/11: the triceratops side on a step stays at ~0.6, its worst foot 1.75 -> 1.31)
    gain = float(o) - float(n)
    check(f"pés {sp} ({how})", 0.0 <= float(n) <= float(o) + 0.05,
          f"1.9.5 {o}, novo {n} bloco" + ("" if gain >= 0.1 else "  [SEM GANHO: a melhorar]"))

m = re.search(r"^  \(1\.9\.5\) emptied round, player arrives: 60 rounds put (\d+)", text, re.M)
n = re.search(r"^  emptied round, player arrives: 60 rounds put (\d+)", text, re.M)
check("população: região caçada não volta na hora", n is not None and int(n.group(1)) == 0 and m is not None and int(m.group(1)) > 0,
      f"novo {n.group(1) if n else '?'}, 1.9.5 {m.group(1) if m else '?'}")
cells = re.findall(r"^  (after 1 day|after 3 days|player leaves 600 blocks and comes back|comes back again): 60 rounds put (\d+), in its cell (\d+) \(share (\d+)", text, re.M)
for what, put, cell, share in cells:
    check(f"população: {what} sem passar da cota", int(cell) <= int(share), f"{cell} na célula, cota {share}")
m = re.search(r"^  after 1 day: 60 rounds put (\d+)", text, re.M)
check("população: repõe aos poucos", m is not None and int(m.group(1)) > 0, f"{m.group(1) if m else '?'} em um dia")

# 1.10.1: out of a pond over a one-block bank (a calf stuck 107 s in the playtest of 09/11)
for sp, how in re.findall(r"  bank (\w+(?: calf)?): (out in [\d.]+ s|STILL IN THE WATER after 30 s)", text):
    check(f"sai da água: {sp}", how.startswith("out"), how)

# 1.11.0, the Maiasaura's colony (docs/estudos/15; BehaviorTest phase "maia")
if "== Maiasaura (1.11.0)" in text:
    m = re.search(r"maia calf: scale [\d.]+, on two legs (\w+)", text)
    check("maia: filhote em duas patas", m is not None and m.group(1) == "true", m.group(0) if m else "sem medida")
    m = re.search(r"maia home: (.*?); nest covered by its mother after ([\d.]+) s: (\d+) of (\d+) eggs; the nest without a mother: (\d+) covered", text)
    check("maia: a mãe toma o ninho", m is not None and "(nest A)" in m.group(1), m.group(1) if m else "sem medida")
    check("maia: a mãe cobre os ovos", m is not None and int(m.group(3)) > 0 and int(m.group(5)) == 0,
          f"{m.group(3)} de {m.group(4)} cobertos em {m.group(2)} s, ninho sem mãe {m.group(5)}" if m else "sem medida")
    m = re.search(r"maia hatching: covered clutch out after (NEVER|\d+) random ticks, open clutch after (NEVER|\d+)", text)
    sec = lambda v: 1e9 if v == "NEVER" else float(v)
    check("maia: ovo coberto choca mais rápido", m is not None and sec(m.group(1)) < sec(m.group(2)),
          f"coberto {m.group(1)}, aberto {m.group(2)}" if m else "sem medida")
    m = re.search(r"maia nest calf after 30 s: ([\d.]+) blocks from the nest, grew (-?\d+) ticks, fed (\w+), still in the nest (\w+)", text)
    check("maia: filhote fica no ninho", m is not None and float(m.group(1)) <= 3.5 and m.group(4) == "true", m.group(0)[:110] if m else "sem medida")
    check("maia: a mãe alimenta o filhote", m is not None and m.group(3) == "true", "")
    m = re.search(r"maia calf alone in a nest, 20 s unfed: grew (-?\d+) ticks", text)
    check("maia: filhote sem comida não cresce", m is not None and int(m.group(1)) <= 40, f"{m.group(1) if m else '?'} tiques")
    m = re.search(r"maia calf fed by the player, 20 s later: grew (-?\d+) ticks, taming progress ([\d.]+)", text)
    check("maia: alimentado cresce e começa a doma", m is not None and int(m.group(1)) >= 300 and float(m.group(2)) > 0.0,
          f"cresceu {m.group(1)}, doma {m.group(2)}" if m else "sem medida")
    m = re.search(r"maia egg taken in the colony: (\d+) of (\d+) grown ones go for the player, (\d+) of them beyond 24 blocks", text)
    check("maia: a colônia toda defende o ovo", m is not None and int(m.group(1)) >= 3 and int(m.group(3)) >= 1,
          m.group(0)[24:] if m else "sem medida")
    m = re.search(r"maia calf hit by a velociraptor: (\d+) of (\d+)", text)
    check("maia: a colônia defende o filhote", m is not None and int(m.group(1)) >= 2, m.group(0)[2:] if m else "sem medida")
    m = re.search(r"maia night: egg thief (\w+), the colony goes for it (\w+)", text)
    check("maia: ladrão de ovo à noite", m is not None and m.group(1) == "CAME", m.group(0) if m else "sem medida")
    check("maia: a colônia expulsa o ladrão", m is not None and m.group(2) == "YES", "")

# 1.11.0, the Corythosaurus' voice and ear (docs/estudos/15; BehaviorTest phase "cory")
if "== Corythosaurus (1.11.0)" in text:
    for when in ("day", "night"):
        m = re.search(rf"cory naps {when}: max (\d+) of (\d+) napping at once, awake while napping at least (\S+), (\d+) napped in 60 s", text)
        check(f"cory: cochila em turnos ({when})", m is not None and int(m.group(4)) >= 2 and int(m.group(1)) >= 1,
              m.group(0)[2:] if m else "sem medida")
        check(f"cory: sempre um acordado ({when})", m is not None and m.group(3) != "-" and int(m.group(3)) >= 1,
              f"acordados no mínimo {m.group(3)}" if m else "sem medida")
    m = re.search(r"cory ear: heard without sight (\w+) \((\d+) of (\d+) heard blind, raptor visible (\w+)\), herd ran (\d+) of (\d+)", text)
    check("cory: ouve o predador sem linha de visão", m is not None and m.group(1) == "YES" and m.group(4) == "no",
          m.group(0)[2:] if m else "sem medida")
    check("cory: a manada foge junta", m is not None and int(m.group(5)) == int(m.group(6)), "")
    m = re.search(r"cory call at 50 blocks: the napping herd ran (\d+) of (\d+), awake (\d+) of (\d+)", text)
    check("cory: o chamado chega a 50 blocos e acorda", m is not None and int(m.group(1)) == int(m.group(2)) and int(m.group(3)) == int(m.group(4)),
          m.group(0)[2:] if m else "sem medida")
    m = re.search(r"cory regroup: the lost one from (\d+) to (-?\d+) blocks", text)
    check("cory: o perdido volta ao chamado", m is not None and int(m.group(2)) >= 0 and int(m.group(2)) <= int(m.group(1)) - 15,
          m.group(0)[2:] if m else "sem medida")
    m = re.search(r"cory calm: the frightened herbivore calmed (\w+), regeneration (\w+)", text)
    check("cory: o chamado acalma", m is not None and m.group(1) == "YES" and m.group(2) == "YES", m.group(0)[2:] if m else "sem medida")
    m = re.search(r"cory fruit: ripe bush plucked (\w+) after (\d+) s", text)
    check("cory: colhe bagas do arbusto", m is not None and m.group(1) == "YES", m.group(0)[2:] if m else "sem medida")
    m = re.search(r"cory display: both in profile (\w+) after (\d+) s; then one walks off: ([\d.-]+) to ([\d.-]+) blocks apart", text)
    check("cory: dois machos mostram o elmo", m is not None and m.group(1) == "YES", m.group(0)[2:] if m else "sem medida")
    check("cory: um baixa a cabeça e sai", m is not None and float(m.group(4)) >= float(m.group(3)) + 5.0, "")
# 1.11.0, the Pachyrhinosaurus' ring, boss bout and river crossing (docs/estudos/15; BehaviorTest phase "pachy")
if "== Pachyrhinosaurus (1.11.0)" in text:
    m = re.search(r"pachy ring: formed (\w+), (\d+) grown on the ring, calves inside (\d+) of (\d+), facing out or at the predator (\d+) of (\d+) \(mean off (-?\d+) deg\), braced (\d+) of (\d+)", text)
    check("pachy: a manada fecha a roda", m is not None and m.group(1) == "YES" and int(m.group(2)) >= 4, m.group(0)[2:] if m else "sem medida")
    check("pachy: filhotes no meio da roda", m is not None and int(m.group(4)) > 0 and int(m.group(3)) == int(m.group(4)), "")
    check("pachy: a parede virada para fora", m is not None and int(m.group(6)) > 0 and int(m.group(5)) >= int(m.group(6)) - 1, "")
    check("pachy: firmes em brace", m is not None and int(m.group(8)) >= int(m.group(9)) - 1, "")
    m = re.search(r"pachy ring sally: (\d+) sallies, (\d+) blows landed, (\d+) braced in place after", text)
    check("pachy: sai um da roda e dá a bossa", m is not None and int(m.group(1)) >= 1 and int(m.group(2)) >= 1, m.group(0)[2:] if m else "sem medida")
    m = re.search(r"pachy ring over: (\w+)", text)
    check("pachy: a roda desfaz com o predador longe", m is not None and m.group(1) == "YES", m.group(0)[2:] if m else "sem medida")
    m = re.search(r"pachy bout: butts (\d+), brow to brow (\w+), over (\w+) after (\d+) s, then ([\d.-]+) to ([\d.-]+) blocks apart, health (\d+)% and (\d+)%", text)
    check("pachy: dois machos batem bossa", m is not None and int(m.group(1)) >= 1, m.group(0)[2:] if m else "sem medida")
    check("pachy: empurram de testa colada", m is not None and m.group(2) == "YES", "")
    check("pachy: um cede e sai", m is not None and m.group(3) == "YES" and float(m.group(6)) >= float(m.group(5)) + 4.0, "")
    check("pachy: o duelo não mata", m is not None and int(m.group(7)) >= 60 and int(m.group(8)) >= 60, "")
    m = re.search(r"pachy river: waited on the bank (\S+) s, the leader in first (\S+), across (\d+) of (\d+)", text)
    check("pachy: a manada espera na margem", m is not None and m.group(1) != "-" and int(m.group(1)) >= 2, m.group(0)[2:] if m else "sem medida")
    check("pachy: o líder entra primeiro", m is not None and m.group(2) == "YES", "")
    check("pachy: todos atravessam", m is not None and int(m.group(3)) == int(m.group(4)), "")
    m = re.search(r"pachy snow: dug (\w+)", text)
    check("pachy: raspa a neve para pastar", m is not None and m.group(1) == "YES", m.group(0)[2:] if m else "sem medida")
# 1.11: the own eggs and nests of the four predators remade in 1.10 (phase "nests"): the three stages stand, a tamed
# pair lays an egg block, and it hatches (look at behavior_nest_<species>.png and _close.png too)
for sp in ("daspletosaurus", "albertosaurus", "carcharodontosaurus", "majungasaurus"):
    block = re.search(r"== Nest of the %s \(1\.11\)\n(.*?)(?=\n== |\Z)" % sp, text, re.S)
    body = block.group(1) if block else ""
    check(f"ninho {sp}: três estágios", "stages: hatch=0 hatch=1 hatch=2" in body, "sem a fase nests" if not block else "")
    laid = re.search(r"breeding: an egg block laid at .*", body)
    check(f"ninho {sp}: a fêmea põe o ovo", laid is not None, laid.group(0) if laid else "")
    hatched = re.search(r"hatching: .*", body)
    check(f"ninho {sp}: o ovo choca", hatched is not None and "HATCHED" in hatched.group(0), hatched.group(0) if hatched else "")

# 1.11.0, the Thescelosaurus' freeze, bolt and burrow (docs/estudos/15; BehaviorTest phase "thesc")
if "== Thescelosaurus (1.11.0)" in text:
    m = re.search(r"thesc size: hitbox \S+ x \S+, scale \S+, rideable (\w+)", text)
    check("thesc: não é montável", m is not None and m.group(1) == "no", m.group(0) if m else "sem medida")
    m = re.search(r"thesc freeze: froze (\w+) at (-?[\d.]+) blocks \((\d) of 3 froze\)", text)
    check("thesc: congela ao notar o predador (pelo faro, a 24 blocos ou menos)", m is not None and m.group(1) == "YES"
          and 0 < float(m.group(2)) <= 24.5, m.group(0) if m else "sem medida")
    m = re.search(r"thesc bolt: bolted (\w+) at (-?[\d.]+) blocks \((\d) of 3 bolted\)", text)
    check("thesc: dispara quando o perigo se aproxima (a 18 blocos ou menos)", m is not None and m.group(1) == "YES"
          and 0 < float(m.group(2)) <= 18.5, m.group(0) if m else "sem medida")
    check("thesc: os outros veem o lenço e disparam junto", m is not None and int(m.group(3)) == 3, "")
    m = re.search(r"thesc hide: (\d) of 3 hid, (\d) of 3 in the thicket", text)
    check("thesc: se esconde no mato", m is not None and int(m.group(1)) >= 2 and int(m.group(2)) >= 1,
          m.group(0) if m else "sem medida")
    m = re.search(r"thesc out of hiding: (\d) of 3", text)
    check("thesc: sai do esconderijo quando o perigo some", m is not None and int(m.group(1)) == 3, m.group(0) if m else "sem medida")
    m = re.search(r"thesc nose: smelled without sight (\w+) \(raptor visible (\w+)", text)
    check("thesc: fareja o predador sem linha de visão", m is not None and m.group(1) == "YES" and m.group(2) == "no",
          m.group(0) if m else "sem medida")
    m = re.search(r"thesc player: standing at 12 blocks, noticed (\w+)", text)
    check("thesc: nota o jogador em pé a 12 blocos", m is not None and m.group(1) == "YES", m.group(0) if m else "sem medida")
    m = re.search(r"thesc burrow: dug (\w+) after (\d+) s, the hole open (\w+)", text)
    check("thesc: cava a toca no barranco", m is not None and m.group(1) == "YES" and m.group(3) == "YES", m.group(0) if m else "sem medida")
    m = re.search(r"thesc burrow night: sleeps in its burrow (\w+)", text)
    check("thesc: dorme na toca à noite", m is not None and m.group(1) == "YES", m.group(0) if m else "sem medida")
    m = re.search(r"thesc eggs: (\d+) egg\(s\) within 3 blocks of the burrow", text)
    check("thesc: os ovos ficam na toca", m is not None and int(m.group(1)) >= 1, m.group(0) if m else "sem medida")
    m = re.search(r"thesc tame: follows its owner from ([\d.-]+) to ([\d.-]+) blocks, rideable (\w+), tame (\w+)", text)
    check("thesc: domado segue o dono", m is not None and m.group(4) == "YES" and float(m.group(2)) < float(m.group(1)) - 4,
          m.group(0) if m else "sem medida")
    m = re.search(r"thesc roots: (\d+) item", text)
    check("thesc: domado acha raízes", m is not None and int(m.group(1)) >= 1, m.group(0) if m else "sem medida")

# 1.11.1, the Modrinth report ("their attack animations play and they never do any damage"): every big predator bites
# a player in survival standing still, backing off, circling it, pressed in under its head and fighting it with a sword
# at its chest (BehaviorTest "playerbite"; before the fix the last two were never bitten by the bigger ones)
if "== Predators biting the player" in text:
    NEED = {"still": 0.8, "circle": 0.8, "close": 0.8, "back": 0.6}
    for sp, cs, started, resolved, landed, cut, taken in re.findall(
            r"playerbite (\w+) (\w+): (\d+) started, (\d+) resolved, (\d+) landed, (\d+) cut, (\d+) hits taken", text):
        resolved, landed, taken = int(resolved), int(landed), int(taken)
        need = NEED.get(cs, 0.8)
        # pressed in at the chest or fighting it at a sword's reach the old bite never started: there it must bite
        enough = resolved >= (2 if cs in ("close", "fight") else 1)
        check(f"mordida no jogador: {sp} {cs}", enough and landed >= need * resolved and (landed == 0 or taken > 0),
              f"{landed} de {resolved} golpes acertaram (mínimo {need:.0%}), {taken} danos sofridos")
    for sp, cs, taken in re.findall(r"playerhits (\w+) (\w+): (\d+) hits taken", text):
        if cs in ("still", "close"):
            check(f"golpe no jogador: {sp} {cs}", int(taken) >= 1, f"{taken} danos sofridos")

bad = [r for r in results if not r[1]]
for name, ok, detail in results:
    print(("OK    " if ok else "FALHA ") + name + (f"  ({detail})" if detail else ""))
print(f"\nREGRESSÃO: {len(results) - len(bad)} passaram, {len(bad)} falharam")
sys.exit(1 if bad else 0)
