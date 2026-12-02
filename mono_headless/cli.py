"""Command-line entry for the headless look engine (P1.1).

    python -m mono_headless.cli --look Acro photo.RW2 out.jpg
    python -m mono_headless.cli --list-looks
    python -m mono_headless.cli --look Silver --dir ~/photos --out-dir ~/photos/out

Look names accept the English name, the original Chinese name, or the index.
"""
from __future__ import annotations

import argparse
import os
import sys

from PIL import Image

from . import look as L


def render_file(raw, out, look_name, quality=95, half_size=False, ir_recipe=None):
    g8 = L.render_u8(raw, look_name, half_size=half_size, ir_recipe=ir_recipe)
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    Image.fromarray(g8).save(out, quality=quality)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mono_headless.cli", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("raw", nargs="?", help="input RAW file")
    ap.add_argument("out", nargs="?", help="output JPG path")
    ap.add_argument("--look", default="Standard",
                    help="look name (English, Chinese, index, or IR recipe id/name)")
    ap.add_argument("--ir-recipe", default=None,
                    help="optional IR-mono channel-mixer recipe id or name (combines with any --look)")
    ap.add_argument("--dir", help="convert every matching RAW in this folder")
    ap.add_argument("--out-dir", help="output folder for --dir mode")
    ap.add_argument("--quality", type=int, default=95)
    ap.add_argument("--half", action="store_true", help="decode at half resolution (fast preview)")
    ap.add_argument("--list-looks", action="store_true")
    ns = ap.parse_args(argv)

    if ns.list_looks:
        data = L.load_profiles()
        seen = set()
        for i in range(len([k for k in data if k.isdigit()])):
            r = data[str(i)]
            if r["name_en"] in seen:
                continue
            seen.add(r["name_en"])
            flags = []
            if r["special"]:
                flags.append(r["special"])
            if not any(r["params"].values()) and not r["denoise"]:
                flags.append("neutral")
            print(f"{i:2d}  {r['name_en']:16s} {r['name_zh']:6s} "
                  f"grain={r['params']['grain']:3d} denoise={r['denoise']:3d} "
                  f"{' '.join(flags)}")
        ir_list = L.load_ir_recipes()
        if ir_list:
            print("\nIR Mono Recipes (synced from ir-profiles-hub):")
            for rec in ir_list:
                w = [int(round(v)) for v in rec["channel_weights"]]
                flt = ",".join(rec["filters"]) if rec["filters"] else "all"
                print(f"IR  {rec['id']:18s} {rec['name']:24s} "
                      f"RGB={w[0]:+4d}/{w[1]:+4d}/{w[2]:+4d}  filters={flt}")
        return 0

    if ns.dir:
        if not ns.out_dir:
            ap.error("--dir needs --out-dir")
        exts = (".rw2", ".raf", ".orf", ".dng", ".arw", ".nef", ".cr2", ".cr3",
                ".rwl", ".pef", ".srw", ".3fr", ".iiq")
        files = sorted(f for f in os.listdir(ns.dir) if f.lower().endswith(exts))
        if not files:
            print("no RAW files in", ns.dir, file=sys.stderr)
            return 2
        for f in files:
            base = os.path.splitext(f)[0]
            tag = ns.look.replace(" ", "")
            if ns.ir_recipe:
                tag = f"{tag}_{ns.ir_recipe.replace(' ', '')}"
            out = os.path.join(ns.out_dir, f"{base}_{tag}.jpg")
            render_file(os.path.join(ns.dir, f), out, ns.look, ns.quality, ns.half,
                        ir_recipe=ns.ir_recipe)
            print("wrote", out)
        return 0

    if not (ns.raw and ns.out):
        ap.error("give RAW and OUT, or --dir/--out-dir, or --list-looks")
    print("wrote", render_file(ns.raw, ns.out, ns.look, ns.quality, ns.half,
                               ir_recipe=ns.ir_recipe))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
