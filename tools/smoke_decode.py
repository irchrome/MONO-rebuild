"""Smoke: decode one RW2 and run the implemented headless tone stages, then
invoke tests/a_b_harness.py against the matching *_Acro.jpg reference (P0.2-3).

This validates the DECODER CHOICE + harness end-to-end. It is NOT tuned to
match: only build_gamma_lut / build_tone_lut / film_curve are run, so the
verdict is expected to be weak/fail. The point is "decode + pipeline + harness
all run" (spec §10, PROMPTS P0.2-3).
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import rawpy
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import mono_headless as mono  # noqa: E402

HARNESS = os.path.join(ROOT, "tests", "a_b_harness.py")


def decode_visible_gray(raw_path):
    """LibRaw via rawpy: read raw_image_visible (CFA, dcraw -d doc mode, no
    demosaic/white-balance) and average the 2x2 mosaic to a soft grayscale.
    This mirrors the original's 'direct CFA gray' decode choice."""
    with rawpy.imread(raw_path) as raw:
        vis = raw.raw_image_visible.astype(np.float32)
        black = float(np.mean(raw.black_level_per_channel))
        white = float(raw.white_level)
    vis = np.clip((vis - black) / max(1.0, white - black), 0.0, 1.0)
    h, w = vis.shape
    h2, w2 = h // 2 * 2, w // 2 * 2
    vis = vis[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2).mean(axis=(1, 3))
    return vis.astype(np.float32)


def tone(gray):
    """Neutral B&W through the implemented stages: gamma -> tone LUT."""
    # gamma via build_gamma_lut (interp)
    g_lut = mono.build_gamma_lut(2.222, 65536)
    xs = np.linspace(0, 1, len(g_lut))
    lin = np.interp(gray, xs, g_lut)
    # H&D tone LUT (S=1.0 baseline) via film_curve
    out = mono.film_curve(lin, S=1.0, gamma=1.0)
    return np.clip(out, 0.0, 1.0)


def pick_pair(corpus_path, want_look="Acro"):
    data = json.load(open(corpus_path, encoding="utf-8"))
    src = data["source"]
    for e in data["entries"]:
        if e["look"] == want_look and e["raw_exists"]:
            return os.path.join(src, e["raw"]), os.path.join(src, e["jpg"])
    raise SystemExit("no %s reference in corpus" % want_look)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=os.path.join(ROOT, "reference", "corpus.json"))
    ap.add_argument("--raw")
    ap.add_argument("--ref")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "smoke"))
    ns = ap.parse_args()

    if ns.raw and ns.ref:
        raw_path, ref_path = ns.raw, ns.ref
    else:
        raw_path, ref_path = pick_pair(ns.corpus)
    print("raw      :", raw_path)
    print("reference:", ref_path)

    gray = decode_visible_gray(raw_path)
    print("decoded grayscale (downsampled):", gray.shape, "range",
          float(gray.min()), float(gray.max()))
    final = tone(gray)
    img8 = (final * 255.0).round().astype(np.uint8)

    os.makedirs(ns.out, exist_ok=True)
    cand = os.path.join(ns.out, "candidate_Acro_neutral.jpg")
    Image.fromarray(img8).save(cand)
    print("candidate:", cand)

    # invoke the harness
    print("\n--- harness ---")
    subprocess.run([sys.executable, HARNESS,
                    "--reference", ref_path,
                    "--candidate", cand,
                    "--out", ns.out], check=True)


if __name__ == "__main__":
    main()
