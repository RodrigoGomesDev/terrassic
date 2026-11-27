#!/usr/bin/env python3
"""Re-encodes the mod's PNG files without losing a single pixel (1.11.2, docs/DESEMPENHO_1_11.md, "Pacote de otimização
1.11.2: cliente").

The generators write PNGs with the encoder's defaults; zlib at its highest level, with the best filter per image,
makes them smaller. Each file is decoded again after the re-encode and compared pixel by pixel (mode, size and every
channel, the fully transparent pixels' colours included); it is replaced only if identical and smaller. Text chunks
(no use to the game) are dropped; the palette, the transparency and the colour mode stay.

    build/menu-render-venv/bin/python -B tools/validation/compress_png.py [--dry] [dir ...]

Default dirs: common/src/main/resources (assets and the era packs). Run again after regenerating textures.
"""
import io
import os
import sys
from concurrent.futures import ProcessPoolExecutor

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def recompress(args):
    path, dry = args
    with open(path, "rb") as f:
        raw = f.read()
    im = Image.open(io.BytesIO(raw))
    im.load()
    kw = {"optimize": True}
    if "transparency" in im.info:
        kw["transparency"] = im.info["transparency"]
    out = io.BytesIO()
    im.save(out, "PNG", **kw)
    new = out.getvalue()
    if len(new) >= len(raw):
        return path, len(raw), len(raw), "kept"
    back = Image.open(io.BytesIO(new))
    back.load()
    same = (back.mode == im.mode and back.size == im.size and back.tobytes() == im.tobytes()
            and (im.mode != "P" or back.getpalette() == im.getpalette())
            and back.info.get("transparency") == im.info.get("transparency"))
    if not same:
        return path, len(raw), len(raw), "DIFFERENT, kept"
    if not dry:
        with open(path, "wb") as f:
            f.write(new)
    return path, len(raw), len(new), "smaller"


def main(argv):
    dry = "--dry" in argv
    dirs = [a for a in argv if not a.startswith("--")] or [os.path.join(ROOT, "common", "src", "main", "resources")]
    files = [os.path.join(d, f) for top in dirs for d, _, fs in os.walk(top) for f in fs if f.endswith(".png")]
    before = after = 0
    odd = []
    with ProcessPoolExecutor() as ex:
        for path, a, b, msg in ex.map(recompress, [(f, dry) for f in files], chunksize=16):
            before += a
            after += b
            if msg.startswith("DIFF"):
                odd.append(path)
    print(f"{len(files)} PNG files: {before / 1e6:.2f} MB -> {after / 1e6:.2f} MB ({(1 - after / max(1, before)) * 100:.1f}% less)"
          + (" (dry run)" if dry else ""))
    for p in odd:
        print("not identical after re-encoding, left alone:", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main(sys.argv[1:])
