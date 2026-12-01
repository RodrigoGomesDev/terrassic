#!/usr/bin/env python3
"""Folhas cheias: the built-in packs that make the Terrassic leaves work with Motschen's Better Leaves (1.11.3).

Better Leaves (Lite) is a resource pack: it swaps every leaf texture it knows for a round 32x32 one and gives the
block four bushy models. Leaves it doesn't know (ours) fall back to its old square model and look like cubes in a
bushy forest. Worse, the Cretaceous era pack repaints the vanilla leaves at 16x16; above Better Leaves it puts square
textures under the bushy models.

So this script writes two small packs inside the jar, in Better Leaves' own way (MIT, tools/compat/better_leaves):
  resourcepacks/folhas_cheias/           the nine Terrassic leaves, round, with their own copy of the models
  resourcepacks/folhas_cheias_cretaceo/  the ten vanilla leaves of the Cretaceous pack, round, same models
Both are self-contained (nothing points at the betterleaves namespace), so they also work without Better Leaves.
They are off by default; client/BushyLeavesPacks switches them on once when Better Leaves is selected.

Cull Leaves (Motschen) needs nothing: it works on every LeavesBlock, and all our leaves are LeavesBlock.

Run after the leaf textures change (tools/spritegen/blocks.py, tools/texpack/build.py):
    python3 tools/compat/folhas_cheias.py            (needs Pillow)
    python3 tools/compat/folhas_cheias.py --check    (only checks that the packs are up to date)
"""
import io
import json
import os
import random
import sys

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RES = os.path.join(ROOT, "common", "src", "main", "resources")
KIT = os.path.join(os.path.dirname(__file__), "better_leaves")
OURS = os.path.join(RES, "assets", "terrassic", "textures", "block")
ERA = os.path.join(RES, "resourcepacks", "cretaceo", "assets", "minecraft", "textures", "block")
SUB = "folhas_cheias"  # folder of the models and textures inside the terrassic namespace
# vanilla leaves that have no biome tint (Better Leaves' "noTint" list)
NO_TINT = {"azalea_leaves", "flowering_azalea_leaves"}


def round_texture(path):
    """Better Leaves Lite's texture: the 16x16 tile repeated 3x3 on a 32x32 canvas, the corners cut by a mask that
    is picked by the file name (so every leaf keeps its own outline from one run to the next)."""
    tile = Image.open(path).convert("RGBA")
    w, h = tile.size
    empty = Image.new("RGBA", (2 * w, 2 * h), (255, 255, 255, 0))
    out = empty.copy()
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            out.paste(tile, (w // 2 + w * x, h // 2 + h * y))
    masks = sorted(os.listdir(os.path.join(KIT, "masks")))
    random.seed(os.path.basename(path))
    mask = Image.open(os.path.join(KIT, "masks", random.choice(masks))).convert("L").resize(out.size, Image.NEAREST)
    return Image.composite(out, empty, mask)


def base_models(tint):
    """The five models (inventory + four bushy variants), with Better Leaves' credit kept."""
    name = "leaves" if tint else "leaves_notint"
    models = {}
    for suffix in ("", "1", "2", "3", "4"):
        with open(os.path.join(KIT, "models", f"{name}{suffix}.json")) as f:
            models[f"{name}{suffix}"] = json.load(f)
    return models


def leaf_files(ns, block, tex_path, tex_id, model_dir, tint):
    """Files of one leaf block: round texture, four models, the inventory model and the blockstate."""
    files = {}
    buf = io.BytesIO()
    round_texture(tex_path).save(buf, "PNG")
    files[f"assets/terrassic/textures/block/{tex_id}.png"] = buf.getvalue()
    base = "leaves" if tint else "leaves_notint"
    for i in range(1, 5):
        files[f"assets/terrassic/models/block/{model_dir}/{block}{i}.json"] = {
            "parent": f"terrassic:block/{SUB}/{base}{i}", "textures": {"all": f"terrassic:block/{tex_id}"}}
    # the item model's parent is <ns>:block/<block>: the leaf in the hand and in the inventory is bushy too
    files[f"assets/{ns}/models/block/{block}.json"] = {
        "parent": f"terrassic:block/{SUB}/{base}", "textures": {"all": f"terrassic:block/{tex_id}"}}
    variants = []
    for i in range(1, 5):
        for y in (0, 90, 180, 270):
            v = {"model": f"terrassic:block/{model_dir}/{block}{i}"}
            if y:
                v["y"] = y
            variants.append(v)
    files[f"assets/{ns}/blockstates/{block}.json"] = {"variants": {"": variants}}
    return files


def pack_format():
    """The same as the Cretaceous pack's: 15 on the main branch (1.20.1), 34 on mc/1.21.1."""
    with open(os.path.join(RES, "resourcepacks", "cretaceo", "pack.mcmeta")) as f:
        return json.load(f)["pack"]["pack_format"]


def pack(name, leaves, tints):
    files = {"pack.mcmeta": {"pack": {"pack_format": pack_format(),
                                      "description": {"translate": f"pack.terrassic.{name}.description"}}},
             f"assets/terrassic/{SUB}_CREDITS.txt":
                 "Leaf models and masks: Motschen's Better Leaves Lite (MIT), "
                 "https://github.com/TeamMidnightDust/BetterLeavesLite\n"}
    for tint in tints:
        for model, data in base_models(tint).items():
            files[f"assets/terrassic/models/block/{SUB}/{model}.json"] = data
    for ns, block, tex_path, tex_id, model_dir, tint in leaves:
        files.update(leaf_files(ns, block, tex_path, tex_id, model_dir, tint))
    with open(os.path.join(KIT, "LICENSE")) as f:
        files[f"assets/terrassic/{SUB}_LICENSE.txt"] = f.read()
    return files


def all_packs():
    ours = sorted(n[:-4] for n in os.listdir(OURS) if n.endswith("_leaves.png"))
    era = sorted(n[:-4] for n in os.listdir(ERA) if n.endswith("_leaves.png"))
    assert ours and era, "no leaf textures found"
    # our textures are already coloured and have no colour provider: the untinted models
    terrassic = pack(SUB, [("terrassic", b, os.path.join(OURS, b + ".png"), f"{SUB}/{b}", SUB, False) for b in ours],
                     (False,))
    # the vanilla ones are grey and tinted by the biome, as in the vanilla game (azaleas excepted)
    cretaceo = pack(f"{SUB}_cretaceo",
                    [("minecraft", b, os.path.join(ERA, b + ".png"), f"{SUB}/cretaceo/{b}", f"{SUB}/cretaceo",
                      b not in NO_TINT) for b in era], (False, True))
    return {SUB: terrassic, f"{SUB}_cretaceo": cretaceo}, ours, era


def encode(data):
    if isinstance(data, bytes):
        return data
    if isinstance(data, str):
        return data.encode()
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def main():
    check = "--check" in sys.argv
    packs, ours, era = all_packs()
    stale = []
    for name, files in packs.items():
        folder = os.path.join(RES, "resourcepacks", name)
        wanted = {os.path.normpath(os.path.join(folder, p)): encode(d) for p, d in files.items()}
        present = set()
        if os.path.isdir(folder):
            for root, _, names in os.walk(folder):
                present.update(os.path.normpath(os.path.join(root, n)) for n in names)
        for path, data in wanted.items():
            old = open(path, "rb").read() if os.path.exists(path) else None
            if old != data:
                stale.append(os.path.relpath(path, ROOT))
                if not check:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as f:
                        f.write(data)
        for path in sorted(present - set(wanted)):
            stale.append(os.path.relpath(path, ROOT) + " (extra)")
            if not check:
                os.remove(path)
    if check:
        if stale:
            raise SystemExit("folhas cheias out of date (run tools/compat/folhas_cheias.py):\n  " + "\n  ".join(stale))
        print(f"folhas cheias up to date: {len(ours)} Terrassic leaves, {len(era)} Cretaceous vanilla leaves")
        return
    print(f"folhas cheias: {len(ours)} Terrassic leaves, {len(era)} Cretaceous vanilla leaves, {len(stale)} files written")


if __name__ == "__main__":
    main()
