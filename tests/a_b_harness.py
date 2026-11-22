"""A/B look-comparison harness (P0.2-2). The definition-of-done tool.

Compares a reference look (from the original app) against a candidate
(reimplementation) PERCEPTUALLY, not by exact pixels (spec §10). Produces:
  1. side-by-side.png  (reference | candidate, same scale, labels)
  2. report.txt        (luminance mean/std both, coarse 10-bin zone histogram
                        both, numpy SSIM, plain verdict line)

Verdict thresholds combine SSIM and histogram L1 distance:
  strong   : SSIM >= 0.90 and hist_l1 <= 0.15
  moderate : SSIM >= 0.80 and hist_l1 <= 0.30
  weak     : SSIM >= 0.65 and hist_l1 <= 0.50
  fail     : otherwise
Uses only stdlib + numpy + Pillow (no ML packages).
"""
import argparse
import sys

import numpy as np
from PIL import Image, ImageDraw


def load_lum(path):
    img = Image.open(path).convert("L")
    return img


def resize_to(ref_img, cand_img):
    """Scale candidate to reference size (cover/contain: match ref W,H)."""
    return cand_img.resize(ref_img.size, Image.LANCZOS)


def np_array(img):
    return np.asarray(img, dtype=np.float64)


def lum_stats(a):
    return float(a.mean()), float(a.std())


def zone_hist(a, bins=10):
    h, _ = np.histogram(a, bins=bins, range=(0.0, 255.0))
    h = h.astype(np.float64)
    s = h.sum()
    if s > 0:
        h /= s
    return h


def hist_l1(h1, h2):
    return float(np.abs(h1 - h2).sum())


def _box_filter(a, size):
    """Efficient separable box filter via cumsum, edge pad."""
    pad = size // 2
    H, W = a.shape
    ap = np.pad(a, pad, mode="edge")
    # vertical moving mean
    csum = np.cumsum(ap, axis=0)
    csum = np.insert(csum, 0, 0.0, axis=0)
    v = (csum[size:, :] - csum[:-size, :]) / size  # shape (H, W+2pad)
    # horizontal moving mean on v
    csum2 = np.cumsum(v, axis=1)
    csum2 = np.insert(csum2, 0, 0.0, axis=1)
    out = (csum2[:, size:] - csum2[:, :-size]) / size
    return out[:, :W] if out.shape[1] >= W else out


def ssim(img1, img2, win=8, K1=0.01, K2=0.03, L=255.0):
    """Wang-style SSIM with uniform (box) window via cumsum — numpy only."""
    a = img1
    b = img2
    C1 = (K1 * L) ** 2
    C2 = (K2 * L) ** 2
    mu_a = _box_filter(a, win)
    mu_b = _box_filter(b, win)
    aa = _box_filter(a * a, win)
    bb = _box_filter(b * b, win)
    ab = _box_filter(a * b, win)
    va = aa - mu_a * mu_a
    vb = bb - mu_b * mu_b
    vab = ab - mu_a * mu_b
    num = (2 * mu_a * mu_b + C1) * (2 * vab + C2)
    den = (mu_a ** 2 + mu_b ** 2 + C1) * (va + vb + C2)
    smap = num / den
    return float(smap.mean())


def verdict(s, hl1):
    if s >= 0.90 and hl1 <= 0.15:
        return "strong"
    if s >= 0.80 and hl1 <= 0.30:
        return "moderate"
    if s >= 0.65 and hl1 <= 0.50:
        return "weak"
    return "fail"


def make_side_by_side(ref, cand, out_path, max_w=1600):
    w, h = ref.size
    cand = cand.resize((w, h), Image.LANCZOS)
    if w > max_w:
        scale = max_w / w
        w2, h2 = max_w, max(1, int(h * scale))
        ref = ref.resize((w2, h2), Image.LANCZOS)
        cand = cand.resize((w2, h2), Image.LANCZOS)
    w, h = ref.size
    gap = 12
    canvas = Image.new("RGB", (w * 2 + gap, h + 28), (255, 255, 255))
    canvas.paste(ref.convert("RGB"), (0, 28))
    canvas.paste(cand.convert("RGB"), (w + gap, 28))
    d = ImageDraw.Draw(canvas)
    d.text((6, 8), "reference", fill=(0, 0, 0))
    d.text((w + gap + 6, 8), "candidate", fill=(0, 0, 0))
    canvas.save(out_path)


def run(ref_path, cand_path, out_dir):
    import os
    os.makedirs(out_dir, exist_ok=True)
    ref = load_lum(ref_path)
    cand = load_lum(cand_path)
    ref_a = np_array(ref)
    cand_a = np_array(resize_to(ref, cand))
    rmean, rstd = lum_stats(ref_a)
    cmean, cstd = lum_stats(cand_a)
    rh = zone_hist(ref_a)
    ch = zone_hist(cand_a)
    s = ssim(ref_a, cand_a)
    hl1 = hist_l1(rh, ch)
    vd = verdict(s, hl1)
    lines = []
    lines.append("reference : %s" % ref_path)
    lines.append("candidate : %s" % cand_path)
    lines.append("")
    lines.append("luminance reference : mean=%.3f std=%.3f" % (rmean, rstd))
    lines.append("luminance candidate : mean=%.3f std=%.3f" % (cmean, cstd))
    lines.append("")
    lines.append("zone histogram (10 bins, 0..255, normalized)")
    lines.append("reference : " + " ".join("%.3f" % x for x in rh))
    lines.append("candidate : " + " ".join("%.3f" % x for x in ch))
    lines.append("")
    lines.append("SSIM (numpy, box window=8): %.6f" % s)
    lines.append("histogram L1 distance     : %.6f" % hl1)
    lines.append("")
    lines.append("look-match: %s" % vd)
    report = "\n".join(lines) + "\n"
    with open(os.path.join(out_dir, "report.txt"), "w") as f:
        f.write(report)
    make_side_by_side(ref, cand, os.path.join(out_dir, "side-by-side.png"))
    print(report)
    print("wrote:", os.path.join(out_dir, "report.txt"))
    print("wrote:", os.path.join(out_dir, "side-by-side.png"))
    return vd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", required=True)
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--out", required=True)
    ns = ap.parse_args()
    run(ns.reference, ns.candidate, ns.out)


if __name__ == "__main__":
    main()
