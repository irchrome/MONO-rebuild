"""Look engine (P1.1) — tone + film path driven by the recovered profile table.

The 29 looks live in ``spec/profiles.json``; parameter order is TONE_NAMES:
exposure, black_point, white_point, contrast, shadows, highlights, vignette, grain
(all -100..100 on screen except grain 0..100), plus a per-look ``denoise`` value and
``special`` (only Silver/银盐 uses the "film" path).

Internal conventions (documented once, used everywhere):
  * all image math is float32 in 0..1, gamma-encoded domain unless a function says
    "linear";
  * slider -> internal: exposure is EV = value/50 (so +100 = +2 EV); every other
    slider is value/100 in -1..1 (grain 0..1);
  * the tone chain order follows mono_headless/pipeline.py.

Nothing here is a byte-exact port: the original computes several derived constants in
code (H&D S, halation radius, denoise gate). Per spec §9/§10 those are matched by eye
and validated with the A/B harness, not by equality.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
_SRC_ROOT = os.path.dirname(HERE)
ROOT = getattr(sys, "_MEIPASS", _SRC_ROOT)
PROFILES = os.path.join(ROOT, "spec", "profiles.json")
if not os.path.exists(PROFILES):
    ROOT = _SRC_ROOT
    PROFILES = os.path.join(ROOT, "spec", "profiles.json")

GAMMA = 2.222          # sRGB-ish default from the recovered gamma presets
TS = 4.5               # dcraw sRGB toe slope (spec/profiles.json)
AUTO_LO, AUTO_HI = 0.5, 99.5   # percentile auto levels (pipeline.py)


# ---------------------------------------------------------------- profiles ---
_cache = {}


def load_profiles():
    global _cache
    if not _cache:
        with open(PROFILES, encoding="utf-8") as f:
            data = json.load(f)
        _cache = {r["name_en"]: r for r in data["looks"]}
        _cache.update({r["name_zh"]: r for r in data["looks"]})
        for i, r in enumerate(data["looks"]):
            _cache[str(i)] = r
    return _cache


def get_look(name):
    p = load_profiles()
    if name not in p:
        raise KeyError("unknown look %r; known: %s" % (name, ", ".join(k for k in p if not k.isdigit())))
    return p[name]


def look_names():
    return [k for k in load_profiles() if not k.isdigit()][:29]


# ------------------------------------------------------------------ decode ---
def decode_gray(path, half_size=False):
    """RAW -> linear metered grayscale float32 0..1 from raw_image_visible CFA.

    Reads the visible sensor CFA directly, subtracts per-channel black levels,
    normalises by white_level, optionally 2x2-downsamples for fast preview, and
    applies 99th-percentile auto-metering to target 0.600 linear.
    """
    import rawpy

    with rawpy.imread(path) as raw:
        vis = raw.raw_image_visible.astype(np.float32)
        pat = np.asarray(raw.raw_pattern)
        bl = np.asarray(raw.black_level_per_channel, dtype=np.float32)
        wl = float(raw.white_level)
        if vis.ndim == 2 and pat.shape == (2, 2) and len(bl) >= 4:
            out = vis.copy()
            for r in range(2):
                for c in range(2):
                    ch = int(pat[r, c])
                    b = float(bl[ch]) if ch < len(bl) else float(bl[0])
                    out[r::2, c::2] = (vis[r::2, c::2] - b) / max(1.0, wl - b)
        else:
            if vis.ndim == 3:
                vis = vis.mean(axis=2)
            b = float(bl[0]) if len(bl) else 0.0
            out = (vis - b) / max(1.0, wl - b)
    out = np.clip(out, 0.0, 1.0)
    if half_size and min(out.shape) >= 2:
        h2, w2 = (out.shape[0] // 2) * 2, (out.shape[1] // 2) * 2
        out = out[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2).mean(axis=(1, 3))
    p99 = float(np.percentile(out, 99))
    if p99 > 1e-6:
        out = np.clip(out * (0.600 / p99), 0.0, 1.0)
    return out.astype(np.float32)


def downsample_block(arr, max_w=1600):
    """Block-mean downsample to <= max_w wide (preview), vectorized."""
    h, w = arr.shape[:2]
    if w <= max_w:
        return arr.astype(np.float32, copy=False)
    k = int(np.ceil(w / float(max_w)))
    h2, w2 = (h // k) * k, (w // k) * k
    v = arr[:h2, :w2].reshape(h2 // k, k, w2 // k, k).mean(axis=(1, 3))
    return v.astype(np.float32, copy=False)


# ------------------------------------------------------------------- stages ---
def auto_levels(g, lo=AUTO_LO, hi=AUTO_HI):
    """Percentile stretch (linear domain) — the app's 自动曝光/色阶."""
    a, b = np.percentile(g, [lo, hi])
    if b - a < 1e-5:
        return g
    return np.clip((g - a) / (b - a), 0.0, 1.0)


TARGET_MEDIAN = 0.24      # gamma-domain median the auto exposure aims for
MEDIAN_GAIN_RANGE = (0.55, 2.6)


def auto_exposure(g, linear_mean=None):
    """Gentle median-targeted lift/compress (gamma domain).

    Percentile stretching alone leaves dim frames muddy (night scenes) and blows
    nothing on bright ones; this nudges the median toward TARGET_MEDIAN with a
    capped gain so the look stays stable across very different frames.
    """
    med = float(np.median(g))
    # A frame that is deliberately mostly black (a lit screen in a dark room) must be
    # left alone: its look IS the black. Night scenes with real mid-tones (lit walls,
    # snow, facades) do get the gentle lift.
    # A very dark capture (a lit screen in a dark room, mean linear < 0.03) already
    # carries its look in the blacks; lifting it would wash the frame out.
    if linear_mean is not None and linear_mean < 0.03:
        return g
    if med < 0.06 or med > 0.40:
        return g
    gain = TARGET_MEDIAN / med
    gain = float(np.clip(gain, 0.85, 1.9))
    return np.clip(g * gain, 0.0, 1.0).astype(np.float32)


def apply_gamma(g, gamma=GAMMA, ts=TS):
    """Linear -> display: exact dcraw piecewise curve (gamma, toe slope ts)."""
    x = np.clip(g, 0.0, 1.0).astype(np.float64)
    gam = max(1e-4, float(gamma))
    ts_val = float(ts)
    if ts_val <= 0.0 or abs(gam - 1.0) < 1e-6:
        return np.clip(np.power(x, 1.0 / gam), 0.0, 1.0).astype(np.float32)
    lo, hi = 1e-9, 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if 1.0 + (gam - 1.0) * ts_val * mid < gam * ts_val * (mid ** (1.0 - 1.0 / gam)):
            hi = mid
        else:
            lo = mid
    x0 = 0.5 * (lo + hi)
    a = (gam - 1.0) * ts_val * x0
    out = np.where(
        x <= x0,
        ts_val * x,
        (1.0 + a) * np.power(np.maximum(x, 1e-12), 1.0 / gam) - a,
    )
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def edge_preserving_nr(g, strength=0.0):
    """3x3 trimmed-mean denoise (drop farthest neighbor) + quadratic soft gate + dark weighting."""
    s = float(np.clip(strength, 0, 100)) / 100.0
    if s <= 0:
        return g
    g = np.asarray(g, dtype=np.float32)
    h, w = g.shape[:2]
    p = np.pad(g, 1, mode="edge")
    nbs = [p[dy:dy + h, dx:dx + w]
           for dy in range(3) for dx in range(3) if not (dy == 1 and dx == 1)]
    stack8 = np.stack(nbs, axis=0)
    n_sum = stack8.sum(axis=0)
    n_min = stack8.min(axis=0)
    n_max = stack8.max(axis=0)
    far = np.where(np.abs(n_max - g) >= np.abs(n_min - g), n_max, n_min)
    trimmed7 = (n_sum - far) / 7.0
    edge = np.abs(trimmed7 - g)
    gate = np.clip(1.0 - edge / 0.035, 0.0, 1.0) ** 2
    dark_w = np.clip(1.0 - g, 0.0, 1.0) ** 1.5
    w_eff = s * gate * dark_w
    out = g * (1.0 - w_eff) + trimmed7 * w_eff
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def _smoothstep(x):
    return x * x * (3.0 - 2.0 * x)


def apply_tone(g, params):
    """The 8 slider values, in TONE_NAMES order, applied unclipped until final clip."""
    p = params
    out = np.asarray(g, dtype=np.float32)
    ev = float(p.get("exposure", 0)) * 0.02
    if ev:
        out = out * np.float32(2.0 ** ev)

    bp = float(p.get("black_point", 0)) * 0.005
    wp = 1.0 - float(p.get("white_point", 0)) * 0.004
    if bp != 0.0 or wp != 1.0:
        out = (out - bp) / max(1e-4, wp - bp)

    con = float(p.get("contrast", 0)) * 0.022
    if con:
        out = 0.5 + (out - 0.5) * (1.0 + con)

    sh = float(p.get("shadows", 0)) * 0.009
    hi = float(p.get("highlights", 0)) * 0.009
    if sh or hi:
        out = np.where(out < 0.5, out + sh * (0.5 - out), out - hi * (out - 0.5))

    return np.clip(out, 0.0, 1.0).astype(np.float32)


def apply_vignette(g, amount=0.0):
    v = float(amount) / 100.0
    if v <= 0:
        return g
    h, w = g.shape[:2]
    yy = (np.arange(h, dtype=np.float32) - (h - 1) / 2.0) / ((h - 1) / 2.0 or 1.0)
    xx = (np.arange(w, dtype=np.float32) - (w - 1) / 2.0) / ((w - 1) / 2.0 or 1.0)
    r2 = yy[:, None] ** 2 + xx[None, :] ** 2
    mask = np.exp(-1.3 * v * r2)
    return np.clip(g * mask, 0.0, 1.0).astype(np.float32)


def apply_grain(g, grain=0.0, seed=0):
    """Deterministic double-layer grain (55% fine + 45% clumps) scaled by grain/100."""
    import importlib
    mono = importlib.import_module("mono_headless.core")
    if grain <= 0:
        return g
    return mono.apply_grain(g, float(grain))




# ------------------------------------------------------------- lighting (P1.4)
# The 8 modes recovered in spec/profiles.json: Off, Direct Flash, Left, Right,
# Rembrandt, Butterfly, Rim, Under. Geometry is eyeballed (the app computes it in
# code) — each mask is a smooth multiplicative light field in 0..1.
LIGHTING_MODES = ["Off", "Direct Flash", "Left", "Right",
                  "Rembrandt", "Butterfly", "Rim", "Under"]
_LIGHTING_ALIASES = {"off": "Off", "关闭": "Off", "直闪": "Direct Flash",
                     "左侧光": "Left", "右侧光": "Right", "伦勃朗": "Rembrandt",
                     "蝴蝶光": "Butterfly", "轮廓光": "Rim", "底光": "Under"}


def lighting_mask(mode, strength=60.0, shape=(3, 4)):
    """Smooth 0..1 light field for a mode; 1.0 everywhere for Off."""
    m = _LIGHTING_ALIASES.get(mode, mode)
    if m not in LIGHTING_MODES:
        raise KeyError(f"unknown lighting mode {mode!r}")
    h, w = shape
    s = float(np.clip(strength, 0, 100)) / 100.0
    yy = (np.arange(h, dtype=np.float32)[:, None] + 0.5) / h        # 0 top .. 1 bottom
    xx = (np.arange(w, dtype=np.float32)[None, :] + 0.5) / w        # 0 left .. 1 right
    one = np.ones((h, w), dtype=np.float32)
    if m == "Off" or s <= 0:
        return one
    if m == "Direct Flash":                       # centre hot spot, falls off outwards
        r2 = ((xx - 0.5) * 2) ** 2 + ((yy - 0.5) * 2) ** 2
        field = 1.0 + 0.85 * s * (1.0 - np.clip(r2, 0, 1)) ** 1.6
    elif m == "Left":
        field = 1.0 + 0.8 * s * (1.0 - xx * 1.4).clip(-0.5, 1.0)
    elif m == "Right":
        field = 1.0 + 0.8 * s * (1.0 - (1.0 - xx) * 1.4).clip(-0.5, 1.0)
    elif m == "Rembrandt":                        # upper-left key, shadow wedge right
        field = 1.0 + 0.9 * s * (1.0 - (0.55 * xx + 0.45 * yy))
    elif m == "Butterfly":                        # top-centre key
        field = 1.0 + s * (0.45 * (0.5 - yy) - 0.04 * (xx - 0.5) ** 2)
    elif m == "Rim":                              # edges lit, centre untouched
        r2 = ((xx - 0.5) * 2) ** 2 + ((yy - 0.5) * 2) ** 2
        field = 1.0 + 0.9 * s * np.clip(r2 - 0.35, 0.0, 1.0)
    else:                                          # Under
        field = 1.0 + 0.8 * s * (yy - 0.35).clip(0.0, 1.0)
    return np.clip(field, 0.0, 3.0).astype(np.float32)


def apply_lighting(g, mode="Off", strength=60.0):
    """Multiply the light field onto the image."""
    field = lighting_mask(mode, strength, g.shape[:2])
    return np.clip(g * field, 0.0, 1.0).astype(np.float32)


# ------------------------------------------------------------------- render ---
def render_gray(path, look="Standard", half_size=False, denoise=True, grain=True,
                lighting="Off", lighting_strength=60.0, auto_levels_on=False):
    """Full look chain for one RAW -> float32 0..1 grayscale."""
    prof = get_look(look)
    g = decode_gray(path, half_size=half_size)
    if auto_levels_on:
        g = auto_levels(g)
    g = apply_gamma(g)
    if denoise and prof.get("denoise"):
        g = edge_preserving_nr(g, prof["denoise"])
    g = apply_tone(g, prof["params"])
    if prof.get("special") == "film":
        import importlib
        mono = importlib.import_module("mono_headless.core")
        g = mono.film_halation(g, threshold=0.86, amount=0.35)
        g = mono.film_curve(g, S=2.0, gamma=1.0)
    if lighting and lighting != "Off":
        g = apply_lighting(g, lighting, lighting_strength)
    g = apply_vignette(g, prof["params"].get("vignette", 0))
    if grain:
        g = apply_grain(g, prof["params"].get("grain", 0))
    return np.clip(g, 0.0, 1.0).astype(np.float32)


def render_u8(path, look="Standard", **kw):
    return (render_gray(path, look, **kw) * 255.0).round().astype(np.uint8)
