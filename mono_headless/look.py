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

IR_RECIPES = os.path.join(ROOT, "ir_recipes", "mono_ir_recipes.json")
if not os.path.exists(IR_RECIPES):
    IR_RECIPES = os.path.join(_SRC_ROOT, "ir_recipes", "mono_ir_recipes.json")

GAMMA = 2.222          # sRGB-ish default from the recovered gamma presets
TS = 4.5               # dcraw sRGB toe slope (spec/profiles.json)
AUTO_LO, AUTO_HI = 0.5, 99.5   # percentile auto levels (pipeline.py)

# Calibrated derived constants (BLOCKERS #2, validated by P3 corpus + visual checks)
FILM_HD_S = 2.0                # H&D characteristic curve shape S for Silver (P3 calibrated)
FILM_HALATION_THRESHOLD = 0.86 # Silver highlight bloom threshold
FILM_HALATION_AMOUNT = 0.35    # Silver highlight bloom strength
NR_EDGE_THRESHOLD = 0.035      # V2.10 edge-preserving NR soft-gate threshold (P3 calibrated)
NR_DARK_EXP = 1.5              # NR dark-region weighting exponent (P3 calibrated)
SKY_GRADIENT_POWER = 1.6       # Top-down sky gradient falloff exponent
SKY_GRADIENT_MAX_DARKEN = 0.55 # Max top-edge attenuation (~-1.15 EV at strength=100)

_NEUTRAL_PARAMS = {
    "exposure": 0, "black_point": 0, "white_point": 0, "contrast": 0,
    "shadows": 0, "highlights": 0, "vignette": 0, "grain": 0,
}


# ---------------------------------------------------------------- profiles ---
_cache = {}
_ir_cache = None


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


def _extract_mono_weights(recipe):
    """Extract [wR, wG, wB] percentage weights from an ir-profiles-hub mono recipe."""
    for op in recipe.get("ops", []):
        if op.get("op") == "mono":
            w = op.get("weights", [])
            if len(w) == 3:
                return [float(w[0]), float(w[1]), float(w[2])]
    raise ValueError(f"IR mono recipe {recipe.get('id')!r} missing 3-channel mono weights")


def load_ir_recipes():
    """Load the synced IR-mono channel-mixer recipes from ir_recipes/mono_ir_recipes.json.

    Read-only: never modifies the SSOT file synced from ir-profiles-hub.
    Returns a list of normalized recipe dicts compatible with get_look().
    """
    global _ir_cache
    if _ir_cache is None:
        if not os.path.exists(IR_RECIPES):
            _ir_cache = []
        else:
            with open(IR_RECIPES, encoding="utf-8") as f:
                raw = json.load(f)
            items = []
            for rec in raw.get("recipes", []):
                weights = _extract_mono_weights(rec)
                items.append({
                    "id": rec["id"],
                    "ir_recipe_id": rec["id"],
                    "name": rec["name"],
                    "name_en": rec["name"],
                    "name_zh": rec["name"],
                    "description": rec.get("description", ""),
                    "filters": list(rec.get("filters", [])),
                    "ops": rec.get("ops", []),
                    "weights": weights,
                    "channel_weights": weights,
                    "params": dict(_NEUTRAL_PARAMS),
                    "denoise": 0,
                    "special": "ir_mono",
                })
            _ir_cache = items
    return list(_ir_cache)


def get_ir_recipe(name_or_id):
    """Lookup one IR-mono recipe by id (e.g. 'core-mono-red') or display name."""
    for rec in load_ir_recipes():
        if rec["id"] == name_or_id or rec["name"] == name_or_id:
            return rec
    known = ", ".join(r["id"] for r in load_ir_recipes())
    raise KeyError(f"unknown IR recipe {name_or_id!r}; known: {known}")


def ir_recipe_names():
    return [r["name"] for r in load_ir_recipes()]


def ir_recipe_ids():
    return [r["id"] for r in load_ir_recipes()]


def get_look(name):
    p = load_profiles()
    if name in p:
        return p[name]
    for rec in load_ir_recipes():
        if rec["id"] == name or rec["name"] == name:
            return rec
    known = [k for k in p if not k.isdigit()] + [r["name"] for r in load_ir_recipes()]
    raise KeyError("unknown look %r; known: %s" % (name, ", ".join(known)))


def look_names():
    return [k for k in load_profiles() if not k.isdigit()][:29]


def all_look_names():
    """All 29 base B&W looks followed by the synced IR-mono presets."""
    return look_names() + ir_recipe_names()


# ------------------------------------------------------------------ decode ---
def apply_channel_weights(rgb, weights, clip_upper=True):
    """Mix a linear RGB float32 array (H, W, 3) into grayscale using percentage weights.

    ``weights`` follows the ir-profiles-hub ``op: "mono"`` convention (percent,
    e.g. ``[100, 0, 0]`` or ``[-35, 25, 110]``). Negative sums clamp at 0.0.
    """
    arr = np.asarray(rgb, dtype=np.float32)
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError(f"expected HxWx3 RGB array, got shape {arr.shape}")
    if len(weights) != 3:
        raise ValueError(f"expected 3 RGB weights, got {weights!r}")
    wr, wg, wb = (float(weights[0]) / 100.0,
                  float(weights[1]) / 100.0,
                  float(weights[2]) / 100.0)
    g = arr[..., 0] * wr + arr[..., 1] * wg + arr[..., 2] * wb
    if clip_upper:
        return np.clip(g, 0.0, 1.0).astype(np.float32)
    return np.clip(g, 0.0, None).astype(np.float32)


def equalize_cfa_phases(arr, block=64, max_gain=1.35, min_val=0.005, max_val=0.95):
    """Spatially-varying 2x2 CFA phase flat-field equalizer (clean-room).

    Monochrome-converted Bayer sensors often retain microlens/aperture mismatch
    between the four 2x2 sub-phases (up to ~10% center-to-corner), creating a
    2x2 checkerboard (maze) in direct-CFA grayscale decode. This measures local
    valid-pixel means per sub-phase on ``block x block`` tiles (in sub-phase
    units), smooths the coarse gain map, bilinearly upsamples it, and scales
    each phase toward the local 4-phase average.
    """
    import importlib

    a = np.asarray(arr, dtype=np.float32)
    if a.ndim != 2:
        return a
    h, w = a.shape
    h2, w2 = (h // 2) * 2, (w // 2) * 2
    hh, ww = h2 // 2, w2 // 2
    if hh < 4 or ww < 4:
        return a

    p00 = a[0:h2:2, 0:w2:2]
    p01 = a[0:h2:2, 1:w2:2]
    p10 = a[1:h2:2, 0:w2:2]
    p11 = a[1:h2:2, 1:w2:2]
    phases = (p00, p01, p10, p11)

    valid = (
        (p00 > min_val) & (p00 < max_val)
        & (p01 > min_val) & (p01 < max_val)
        & (p10 > min_val) & (p10 < max_val)
        & (p11 > min_val) & (p11 < max_val)
    )
    if int(valid.sum()) < 16:
        return a

    g_means = [float(p[valid].mean()) for p in phases]

    blk = max(4, min(int(block), hh, ww))
    row_starts = np.arange(0, hh, blk)
    col_starts = np.arange(0, ww, blk)
    cnt = np.add.reduceat(
        np.add.reduceat(valid.astype(np.int64), row_starts, axis=0),
        col_starts, axis=1,
    )
    good = cnt >= 16

    tile_means = []
    for k, p in enumerate(phases):
        vp = np.where(valid, p, 0.0).astype(np.float64)
        s_p = np.add.reduceat(np.add.reduceat(vp, row_starts, axis=0), col_starts, axis=1)
        tm = np.where(good, s_p / np.maximum(cnt, 1), g_means[k])
        tile_means.append(tm)

    m_avg = 0.25 * (tile_means[0] + tile_means[1] + tile_means[2] + tile_means[3])
    gh, gw = m_avg.shape
    core = importlib.import_module("mono_headless.core")
    ys = np.linspace(0.0, gh - 1, hh, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, gw - 1, ww, dtype=np.float32)[None, :]

    out = np.array(a, dtype=np.float32, copy=True)
    slices = (
        (slice(0, h2, 2), slice(0, w2, 2)),
        (slice(0, h2, 2), slice(1, w2, 2)),
        (slice(1, h2, 2), slice(0, w2, 2)),
        (slice(1, h2, 2), slice(1, w2, 2)),
    )
    for tm, (rs, cs) in zip(tile_means, slices):
        gk = np.clip(m_avg / np.maximum(tm, 1e-6), 1.0 / max_gain, max_gain).astype(np.float32)
        if gh > 1 or gw > 1:
            pad = np.pad(gk, 1, mode="edge")
            gk = sum(pad[dy:dy + gh, dx:dx + gw] for dy in range(3) for dx in range(3)) / 9.0
        gain_full = core._bilinear_at(gk, xs, ys).astype(np.float32)
        out[rs, cs] *= gain_full
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def fix_hot_dead_pixels(arr, hot_delta=0.06, hot_ratio=1.35, dead_ratio=0.50, dead_min_nb=0.04):
    """3x3 8-neighbor isolated impulse filter for hot and dead sensor pixels."""
    a = np.asarray(arr, dtype=np.float32)
    if a.ndim != 2 or min(a.shape) < 3:
        return a
    h, w = a.shape
    pad = np.pad(a, 1, mode="edge")
    nbs = [pad[dy:dy + h, dx:dx + w]
           for dy in range(3) for dx in range(3) if not (dy == 1 and dx == 1)]
    stack8 = np.stack(nbs, axis=0)
    n_sum = stack8.sum(axis=0)
    n_min = stack8.min(axis=0)
    n_max = stack8.max(axis=0)
    trimmed6 = (n_sum - n_min - n_max) / 6.0

    hot = (a > n_max + hot_delta) & (a > n_max * hot_ratio + 0.02)
    dead = (n_min > dead_min_nb) & (a < n_min * dead_ratio)
    mask = hot | dead
    if not np.any(mask):
        return a
    out = np.where(mask, trimmed6, a)
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def decode_gray(path, half_size=False, channel_weights=None, ir_auto_wb=True,
                mono_equalize=True, fix_pixels=True):
    """RAW -> linear metered grayscale float32 0..1.

    When ``channel_weights`` is None (standard B&W looks), reads the visible
    sensor CFA directly with per-channel black/white normalization, optionally
    equalizes 2x2 CFA phase mismatch and heals isolated hot/dead pixels, and
    applies 99th-percentile auto-metering to target 0.600 linear. When
    ``channel_weights`` is provided (IR-mono recipes from ir-profiles-hub),
    demosaics to linear sRGB via LibRaw (handling both Bayer and X-Trans),
    mixes RGB channels with ``apply_channel_weights``, and applies the same
    99th-percentile auto-metering.
    """
    import rawpy

    if channel_weights is not None:
        with rawpy.imread(path) as raw:
            rgb16 = raw.postprocess(
                gamma=(1, 1),
                no_auto_bright=True,
                use_auto_wb=bool(ir_auto_wb),
                use_camera_wb=not bool(ir_auto_wb),
                output_bps=16,
                half_size=bool(half_size),
                output_color=rawpy.ColorSpace.sRGB,
            )
        rgb = rgb16.astype(np.float32) / 65535.0
        out = apply_channel_weights(rgb, channel_weights, clip_upper=False)
        p99 = float(np.percentile(out, 99))
        if p99 > 1e-6:
            out = np.clip(out * (0.600 / p99), 0.0, 1.0)
        else:
            out = np.clip(out, 0.0, 1.0)
        return out.astype(np.float32)

    with rawpy.imread(path) as raw:
        vis = raw.raw_image_visible.astype(np.float32)
        pat = np.asarray(raw.raw_pattern)
        bl = np.asarray(raw.black_level_per_channel, dtype=np.float32)
        wl = float(raw.white_level)
        is_2x2_cfa = (vis.ndim == 2 and pat.shape == (2, 2))
        if is_2x2_cfa and len(bl) >= 4:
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
    if not half_size and is_2x2_cfa and mono_equalize:
        out = equalize_cfa_phases(out)
    if half_size and min(out.shape) >= 2:
        h2, w2 = (out.shape[0] // 2) * 2, (out.shape[1] // 2) * 2
        out = out[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2).mean(axis=(1, 3))
    p99 = float(np.percentile(out, 99))
    if p99 > 1e-6:
        out = np.clip(out * (0.600 / p99), 0.0, 1.0)
    if not half_size and is_2x2_cfa and fix_pixels:
        out = fix_hot_dead_pixels(out)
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
    gate = np.clip(1.0 - edge / NR_EDGE_THRESHOLD, 0.0, 1.0) ** 2
    dark_w = np.clip(1.0 - g, 0.0, 1.0) ** NR_DARK_EXP
    w_eff = s * gate * dark_w
    out = g * (1.0 - w_eff) + trimmed7 * w_eff
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def apply_sky_gradient(g, amount=0.0, power=SKY_GRADIENT_POWER):
    """Top-down sky darkening with a power-curve falloff (spec §4, BLOCKERS #2).

    ``power`` (default 1.6) controls how rapidly attenuation fades from top (yy=0)
    to bottom (yy=1); max top-edge darkening is SKY_GRADIENT_MAX_DARKEN (0.55).
    """
    v = float(np.clip(amount, 0, 100)) / 100.0
    if v <= 0:
        return g
    arr = np.asarray(g, dtype=np.float32)
    h = arr.shape[0]
    yy = (np.arange(h, dtype=np.float32)[:, None]) / max(1, (h - 1))
    falloff = np.power(1.0 - yy, float(power))
    mask = 1.0 - v * SKY_GRADIENT_MAX_DARKEN * falloff
    return np.clip(arr * mask, 0.0, 1.0).astype(np.float32)


def apply_hdr(g, amount=0.0):
    """Single-frame HDR (spec §4): shadow-toe lift + highlight-shoulder roll."""
    v = float(np.clip(amount, 0, 100)) / 100.0
    if v <= 0:
        return g
    arr = np.asarray(g, dtype=np.float32)
    lifted = arr + v * 0.30 * (1.0 - arr) ** 2
    rolled = lifted - v * 0.22 * lifted ** 3
    return np.clip(rolled, 0.0, 1.0).astype(np.float32)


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
    elif m == "Rembrandt":                        # upper-left key, lower-right shadow falloff (~1.6x at s=0.6)
        field = 1.0 + 0.9 * s * (0.75 - (0.55 * xx + 0.45 * yy))
    elif m == "Butterfly":                        # top-centre key (P3 corpus-calibrated)
        field = 1.0 + s * (0.45 * (0.5 - yy) - 0.04 * (xx - 0.5) ** 2)
    elif m == "Rim":                              # edges lit, centre untouched
        r2 = ((xx - 0.5) * 2) ** 2 + ((yy - 0.5) * 2) ** 2
        field = 1.0 + 0.9 * s * np.clip(r2 - 0.35, 0.0, 1.0)
    else:                                          # Under: bottom key, subtle top falloff
        field = 1.0 + 0.8 * s * (yy - 0.35).clip(-0.35, 1.0)
    field = np.broadcast_to(field, (h, w))
    return np.clip(field, 0.0, 3.0).astype(np.float32)


def apply_lighting(g, mode="Off", strength=60.0):
    """Multiply the light field onto the image."""
    field = lighting_mask(mode, strength, g.shape[:2])
    return np.clip(g * field, 0.0, 1.0).astype(np.float32)


# ------------------------------------------------------------------- render ---
def render_gray(path, look="Standard", half_size=False, denoise=True, grain=True,
                lighting="Off", lighting_strength=60.0, auto_levels_on=False,
                ir_recipe=None, mono_equalize=True, fix_pixels=True):
    """Full look chain for one RAW -> float32 0..1 grayscale.

    ``look`` accepts any of the 29 B&W looks (English, Chinese, index) or any
    of the 7 synced IR-mono recipes (by id or name). Pass ``ir_recipe`` to
    combine an IR channel mix with any B&W look (e.g. Acro + core-mono-red).
    """
    prof = get_look(look)
    if ir_recipe and ir_recipe != "Off":
        channel_weights = get_ir_recipe(ir_recipe)["channel_weights"]
    else:
        channel_weights = prof.get("channel_weights")
    g = decode_gray(path, half_size=half_size, channel_weights=channel_weights,
                    mono_equalize=mono_equalize, fix_pixels=fix_pixels)
    if auto_levels_on:
        g = auto_levels(g)
    g = apply_gamma(g)
    if denoise and prof.get("denoise"):
        g = edge_preserving_nr(g, prof["denoise"])
    g = apply_tone(g, prof["params"])
    if prof.get("special") == "film":
        import importlib
        mono = importlib.import_module("mono_headless.core")
        g = mono.film_halation(g, threshold=FILM_HALATION_THRESHOLD,
                               amount=FILM_HALATION_AMOUNT)
        g = mono.film_curve(g, S=FILM_HD_S, gamma=1.0)
    if lighting and lighting != "Off":
        g = apply_lighting(g, lighting, lighting_strength)
    g = apply_vignette(g, prof["params"].get("vignette", 0))
    if grain:
        g = apply_grain(g, prof["params"].get("grain", 0))
    return np.clip(g, 0.0, 1.0).astype(np.float32)


def render_u8(path, look="Standard", **kw):
    return (render_gray(path, look, **kw) * 255.0).round().astype(np.uint8)
