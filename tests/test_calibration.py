"""Verification of the 5 manually calibrated BLOCKERS #2 parameters:
  1. H&D S curve + 0.018 / 0.982 base-fog complement
  2. Local halation radius + smooth bilinear upscale
  3. Denoise soft-gate edge preservation + dark weighting
  4. Sky-gradient top-down power falloff
  5. Per-preset lighting-mask geometry (8 modes)
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mono_headless import core, look as L  # noqa: E402


def test_hd_tone_lut_base_fog_and_no_highlight_plateau():
    lut_s1 = core.build_tone_lut(1.0, size=4096)
    lut_s2 = core.build_tone_lut(L.FILM_HD_S, size=4096)

    assert abs(float(lut_s2[0]) - 0.018) < 1e-4, "base fog must start at 0.018"
    assert abs(float(lut_s2[-1]) - 1.0) < 1e-4, "white point must reach 1.0"
    # With 0.018 + 0.982 * curve, top highlights remain strictly increasing (no 0.982 clip plateau)
    assert float(lut_s2[-1] - lut_s2[int(0.985 * 4096)]) > 1e-3
    assert np.all(np.diff(lut_s2) >= -1e-6)
    # S=2.0 must increase midtone contrast slope relative to S=1.0
    mid = 2048
    slope_s1 = float(lut_s1[mid + 64] - lut_s1[mid - 64])
    slope_s2 = float(lut_s2[mid + 64] - lut_s2[mid - 64])
    assert slope_s2 > slope_s1 * 1.2


def test_halation_is_local_and_smooth():
    g = np.zeros((512, 512), dtype=np.float32)
    g[240:272, 240:272] = 1.0
    out = core.film_halation(g, threshold=L.FILM_HALATION_THRESHOLD,
                             amount=L.FILM_HALATION_AMOUNT)
    # Distant dark corner stays dark
    assert float(out[0, 0]) <= 1e-4
    # Nearby pixels around the bright patch receive glow
    assert float(out[256, 210]) > 0.005
    # Bilinear upscale keeps the halo smooth without 8x8 step jumps
    halo_slice = out[256, 180:235]
    max_step = float(np.max(np.abs(np.diff(halo_slice))))
    assert max_step < 0.02, f"halation has blocky step {max_step}"


def test_denoise_soft_gate_preserves_edges_and_weights_shadows():
    rng = np.random.default_rng(42)
    # Noisy dark flat region (mean 0.15) + sharp high-contrast step edge to 0.85
    img = np.full((64, 64), 0.15, dtype=np.float32)
    img[:, 32:] = 0.85
    noisy = np.clip(img + rng.normal(0.0, 0.012, size=img.shape).astype(np.float32), 0.0, 1.0)

    out = L.edge_preserving_nr(noisy, strength=80.0)
    assert np.array_equal(L.edge_preserving_nr(noisy, 0.0), noisy)

    # Dark flat region std should drop meaningfully (V2.10 soft gate is gentle to keep texture)
    dark_std_before = float(noisy[8:56, 4:24].std())
    dark_std_after = float(out[8:56, 4:24].std())
    assert dark_std_after < dark_std_before * 0.90

    # Bright region should be smoothed less than dark region (dark_w = (1-g)^1.5)
    bright_delta = float(np.abs(out[8:56, 40:60] - noisy[8:56, 40:60]).mean())
    dark_delta = float(np.abs(out[8:56, 4:24] - noisy[8:56, 4:24]).mean())
    assert dark_delta > bright_delta * 3.0

    # Sharp step edge across columns 31->32 must stay sharp (gate ~ 0)
    edge_jump_before = float((noisy[:, 32] - noisy[:, 31]).mean())
    edge_jump_after = float((out[:, 32] - out[:, 31]).mean())
    assert abs(edge_jump_after - edge_jump_before) < 0.02


def test_sky_gradient_monotonic_power_falloff():
    g = np.full((100, 32), 0.8, dtype=np.float32)
    assert np.array_equal(L.apply_sky_gradient(g, 0), g)

    out = L.apply_sky_gradient(g, 100)
    col = out[:, 0]
    assert np.all(np.diff(col) >= -1e-6), "sky gradient must lighten monotonically top->bottom"
    # Top edge attenuated by SKY_GRADIENT_MAX_DARKEN (0.55), bottom edge untouched
    assert abs(float(col[0]) - 0.8 * (1.0 - L.SKY_GRADIENT_MAX_DARKEN)) < 1e-4
    assert abs(float(col[-1]) - 0.8) < 1e-4
    # Power=1.6 curves faster near the top than a linear ramp
    linear_mid = 0.5 * (float(col[0]) + float(col[-1]))
    assert float(col[50]) > linear_mid


def test_lighting_modes_distinct_and_geometrically_calibrated():
    shape = (64, 64)
    off = L.lighting_mask("Off", 60.0, shape)
    assert np.allclose(off, 1.0)

    masks = {m: L.lighting_mask(m, 60.0, shape) for m in L.LIGHTING_MODES}
    for m, arr in masks.items():
        assert arr.shape == shape, f"{m} returned shape {arr.shape} != {shape}"
    # All 7 active modes differ from Off and from each other
    active = [m for m in L.LIGHTING_MODES if m != "Off"]
    for i, m1 in enumerate(active):
        assert not np.allclose(masks[m1], off), f"{m1} identical to Off"
        for m2 in active[i + 1:]:
            assert not np.allclose(masks[m1], masks[m2]), f"{m1} identical to {m2}"

    # Left and Right are exact horizontal mirrors
    assert np.allclose(masks["Left"], masks["Right"][:, ::-1], atol=1e-5)

    # Rembrandt: upper-left key brighter than lower-right shadow, ~1.6x ratio at s=60
    rem = masks["Rembrandt"]
    assert rem[0, 0] > 1.25 and rem[-1, -1] < 0.95
    ratio = float(rem[0, 0] / rem[-1, -1])
    assert 1.4 <= ratio <= 1.85, f"Rembrandt key/shadow ratio {ratio:.2f} out of calibrated range"

    # Direct Flash peaks at centre; Rim peaks at edges; Under peaks at bottom; Butterfly peaks at top
    assert masks["Direct Flash"][32, 32] > masks["Direct Flash"][0, 0]
    assert masks["Rim"][0, 0] > masks["Rim"][32, 32]
    assert masks["Under"][-1, 32] > masks["Under"][0, 32]
    assert masks["Butterfly"][0, 32] > masks["Butterfly"][-1, 32]
