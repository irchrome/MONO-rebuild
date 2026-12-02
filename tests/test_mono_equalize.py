"""Tests for adaptive 2x2 CFA phase equalization and hot/dead pixel impulse filter."""
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mono_headless import look as L  # noqa: E402

MONO_S5_DIR = os.path.expanduser("~/Documents/_IR-raw-corpus/mono-s5")
P1191375 = os.path.join(MONO_S5_DIR, "P1191375.RW2")
P1191379 = os.path.join(MONO_S5_DIR, "P1191379.RW2")


def _phase_metrics(g):
    h, w = g.shape
    h2, w2 = (h // 2) * 2, (w // 2) * 2
    g = g[:h2, :w2]
    means = [
        float(g[0::2, 0::2].mean()),
        float(g[0::2, 1::2].mean()),
        float(g[1::2, 0::2].mean()),
        float(g[1::2, 1::2].mean()),
    ]
    avg = max(1e-6, sum(means) / 4.0)
    spread = (max(means) - min(means)) / avg * 100.0
    cy, cx = h2 // 2, w2 // 2
    r = min(256, h2 // 4, w2 // 4)
    cb = g[cy - r:cy + r, cx - r:cx + r]
    d1 = 0.5 * float(np.abs(cb[:, 1:] - cb[:, :-1]).mean() + np.abs(cb[1:, :] - cb[:-1, :]).mean())
    d2 = 0.5 * float(np.abs(cb[:, 2:] - cb[:, :-2]).mean() + np.abs(cb[2:, :] - cb[:-2, :]).mean())
    return spread, d1 / max(1e-6, d2)


def _count_hot_dead(g, delta=0.15):
    h, w = g.shape
    pad = np.pad(g, 1, mode="edge")
    nbs = np.stack(
        [pad[dy:dy + h, dx:dx + w] for dy in range(3) for dx in range(3) if not (dy == 1 and dx == 1)],
        axis=0,
    )
    hot = int((g > nbs.max(axis=0) + delta).sum())
    dead = int((g < nbs.min(axis=0) - delta).sum())
    return hot, dead


def test_equalize_cfa_phases_removes_spatially_varying_checkerboard():
    h = w = 512
    yy = np.linspace(0.25, 0.55, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 0.15, w, dtype=np.float32)[None, :]
    clean = np.broadcast_to(yy + xx, (h, w)).copy()

    # Radial spatially-varying 2x2 phase bias: center ~±5%, corners ~±10%
    cy = (np.arange(h, dtype=np.float32)[:, None] - (h - 1) / 2.0) / ((h - 1) / 2.0)
    cx = (np.arange(w, dtype=np.float32)[None, :] - (w - 1) / 2.0) / ((w - 1) / 2.0)
    r2 = np.clip((cy ** 2 + cx ** 2) * 0.5, 0.0, 1.0)
    bias = np.ones((h, w), dtype=np.float32)
    amp = 0.05 + 0.05 * r2
    bias[0::2, 0::2] = 1.0 - amp[0::2, 0::2]
    bias[0::2, 1::2] = 1.0 + amp[0::2, 1::2]
    bias[1::2, 0::2] = 1.0 + amp[1::2, 0::2]
    bias[1::2, 1::2] = 1.0 - amp[1::2, 1::2]

    biased = np.clip(clean * bias, 0.0, 1.0).astype(np.float32)
    spread_before, ratio_before = _phase_metrics(biased)
    assert spread_before > 8.0
    assert ratio_before > 2.5

    eq = L.equalize_cfa_phases(biased, block=16)
    spread_after, ratio_after = _phase_metrics(eq)
    assert spread_after < 0.5, f"phase spread remained {spread_after:.3f}%"
    assert ratio_after < 1.0, f"checkerboard ratio remained {ratio_after:.3f}"
    assert abs(float(eq.mean()) - float(biased.mean())) < 0.005


def test_equalize_cfa_phases_handles_all_white_and_all_black():
    for val in (0.0, 1.0):
        arr = np.full((64, 64), val, dtype=np.float32)
        out = L.equalize_cfa_phases(arr)
        assert np.isfinite(out).all()
        assert np.array_equal(out, arr)


def test_fix_hot_dead_pixels_heals_impulses_and_preserves_step_edge():
    img = np.full((128, 128), 0.35, dtype=np.float32)
    img[:, 64:] = 0.75  # sharp vertical step edge at column 64

    noisy = img.copy()
    hot_coords = [(10 + i * 5, 12 + (i % 5) * 9) for i in range(20)]
    dead_coords = [(14 + i * 5, 72 + (i % 5) * 9) for i in range(20)]
    for y, x in hot_coords:
        noisy[y, x] = min(1.0, noisy[y, x] + 0.50)
    for y, x in dead_coords:
        noisy[y, x] = 0.0

    healed = L.fix_hot_dead_pixels(noisy)
    for y, x in hot_coords + dead_coords:
        assert abs(float(healed[y, x] - img[y, x])) < 1e-4, f"spike at {(y, x)} not healed"

    # Sharp step edge across columns 63 and 64 must remain completely untouched
    assert np.allclose(healed[:, 63], 0.35, atol=1e-6)
    assert np.allclose(healed[:, 64], 0.75, atol=1e-6)


@pytest.mark.skipif(
    not (os.path.exists(P1191375) and os.path.exists(P1191379)),
    reason="mono-s5 real RW2 corpus not present",
)
def test_real_mono_s5_phase_equalization_and_pixel_fix():
    for fp in (P1191375, P1191379):
        raw_plain = L.decode_gray(fp, half_size=False, mono_equalize=False, fix_pixels=False)
        raw_eq = L.decode_gray(fp, half_size=False, mono_equalize=True, fix_pixels=True)

        sp0, r0 = _phase_metrics(raw_plain)
        sp1, r1 = _phase_metrics(raw_eq)
        hot0, _ = _count_hot_dead(raw_plain)
        hot1, _ = _count_hot_dead(raw_eq)

        assert sp0 > 8.0 and r0 > 2.5
        assert sp1 < 0.5, f"{os.path.basename(fp)} spread {sp1:.3f}% >= 0.5%"
        assert r1 < 1.1, f"{os.path.basename(fp)} d1/d2 {r1:.3f} >= 1.1"
        assert hot1 <= hot0 * 0.10, f"{os.path.basename(fp)} hot {hot0}->{hot1}"
