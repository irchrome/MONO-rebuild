"""Calibration probe for the look engine (P1.1).

Renders each requested RAW with a look and prints candidate vs reference
statistics (mean/std) so the tone constants can be tuned before running the
full A/B harness.
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from mono_headless import look  # noqa: E402


def stats(a):
    a = a.astype(np.float32)
    return float(a.mean()), float(a.std())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--look", default="Acro")
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--half", action="store_true", default=True)
    ns = ap.parse_args()

    corpus = json.load(open(os.path.join(ROOT, "reference", "corpus.json"), encoding="utf-8"))
    src = corpus["source"]
    pairs = [e for e in corpus["entries"] if e["look"] == ns.look and e["raw_exists"]][:ns.n]
    print(f"look={ns.look}  pairs={len(pairs)}")
    print(f"{'file':12s} {'ref mean':>8s} {'ref std':>8s} {'our mean':>9s} {'our std':>8s} {'dMean':>7s}")
    for e in pairs:
        ref = np.array(Image.open(os.path.join(src, e["jpg"])).convert("L"))
        cand = look.render_u8(os.path.join(src, e["raw"]), ns.look, half_size=ns.half)
        rm, rs = stats(ref); cm, cs = stats(cand)
        print(f"{e['raw'][:12]:12s} {rm:8.1f} {rs:8.1f} {cm:9.1f} {cs:8.1f} {cm-rm:+7.1f}")


if __name__ == "__main__":
    main()
