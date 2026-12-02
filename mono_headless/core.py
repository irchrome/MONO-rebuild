"""Headless MONO core — pure-math / pipeline functions.

One stub per module-level function of the recovered MONO_PC core (the 29
functions in function-inventory.txt). Order below follows the pipeline stages
(see mono_headless/pipeline.py). Functions that need rawpy/PIL/exifread or are
not yet implemented raise NotImplementedError; the pure float-math ones are
implemented from spec.md §4 + spec/constants.md and import numpy lazily so the
package imports under a stdlib-only interpreter.
"""

__all__ = [
    # helpers
    "_bilinear_at", "_film_hash",
    # decode & spaces
    "load_raw_linear", "_orient_linear", "downsample_block",
    # tone & film engine
    "build_gamma_lut", "build_tone_lut", "film_curve", "film_halation",
    "film_grain", "apply_grain", "sepia_rgb", "apply_clarity",
    "edge_preserving_nr", "apply_hdr", "apply_lighting",
    # spots
    "apply_spots", "_spot_fill_v269",
    # master pipeline
    "process_linear",
    # preset/filter samples
    "_make_scenery_base", "make_filter_sample",
    # I/O & metadata
    "read_raw_info", "read_raw_exif", "read_shot_datetime",
    "extract_embedded_thumb", "save_jpg_with_exif", "save_tiff_with_exif",
    "tiff_is_denoised",
    # entry
    "main",
]


# --- helpers ---------------------------------------------------------------

def _bilinear_at(arr, xs, ys):
    """Bilinear-sample arr at float coords (xs, ys); any broadcast shape."""
    import numpy as np
    h, w = arr.shape[:2]
    x0 = np.floor(xs).astype(np.int64)
    y0 = np.floor(ys).astype(np.int64)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    x0 = np.clip(x0, 0, w - 1)
    y0 = np.clip(y0, 0, h - 1)
    wx = xs - x0
    wy = ys - y0
    top = arr[y0, x0] * (1 - wx) + arr[y0, x1] * wx
    bot = arr[y1, x0] * (1 - wx) + arr[y1, x1] * wx
    return top * (1 - wy) + bot * wy


_FILM_HASH_CACHE = {}


def _film_hash(shape, seed=0):
    """Deterministic integer-hash noise -> [-1,1] (no rand; reproducible),
    cached by size. spec §4 / constants: no RNG, cached per size."""
    import numpy as np
    key = (tuple(shape), int(seed))
    cached = _FILM_HASH_CACHE.get(key)
    if cached is not None:
        return cached
    n = int(np.prod(shape))
    idx = np.arange(n, dtype=np.uint64)
    # integer mixing (splitmix64-style) -> deterministic hash, no RNG
    x = (idx + np.uint64(0x9E3779B97F4A7C15) + np.uint64(seed)) & np.uint64(0xFFFFFFFFFFFFFFFF)
    x ^= x >> np.uint64(30)
    x = (x * np.uint64(0xBF58476D1CE4E5B9)) & np.uint64(0xFFFFFFFFFFFFFFFF)
    x ^= x >> np.uint64(27)
    x = (x * np.uint64(0x94D049BB133111EB)) & np.uint64(0xFFFFFFFFFFFFFFFF)
    x ^= x >> np.uint64(31)
    noise = (x.astype(np.float64) / np.uint64(0xFFFFFFFFFFFFFFFF).astype(np.float64)) * 2.0 - 1.0
    out = noise.reshape(shape).astype(np.float32)
    _FILM_HASH_CACHE[key] = out
    return out


# --- decode & spaces -------------------------------------------------------

def load_raw_linear(path):
    """rawpy decode to linear float at full resolution (raw space, unrotated)."""
    raise NotImplementedError("P0.1-3 stub: needs rawpy==0.27.1 (P1.1)")


def _orient_linear(img, colors, orientation):
    """Apply EXIF orientation 1..8 (rotate/flip) to image and colors array."""
    raise NotImplementedError("P0.1-3 stub: P1.6 crop/rotate/EXIF")


def downsample_block(arr, max_w=1600):
    """Block-mean downsample to ~max_w wide (preview); vectorized."""
    from . import look as _look
    return _look.downsample_block(arr, max_w=max_w)


# --- tone & film engine (pure math, implemented from spec §4 / constants) ---

def build_gamma_lut(gamma=2.222, size=65536):
    """Gamma curve LUT: out = (in) ** (1/gamma), default 2.222 (spec §4)."""
    import numpy as np
    x = np.linspace(0.0, 1.0, size, dtype=np.float64)
    return np.power(x, 1.0 / gamma).astype(np.float32)


def build_tone_lut(S, size=65536):
    """H&D characteristic curve LUT: 45% linear + 55% smoothstep(S),
    mapped with 1.8% film-base fog and its recovered complement 0.982
    (spec §4; constants: 0.45@H&D, 0.55, 0.018, 0.982)."""
    import numpy as np
    x = np.linspace(0.0, 1.0, size, dtype=np.float64)
    # smoothstep-like S-curve shaped by S (S>1 hardens contrast around mid)
    s = max(1e-6, float(S))
    t = np.power(x, s) / (np.power(x, s) + np.power(1.0 - x, s))  # smoothstep family
    curve = 0.45 * x + 0.55 * t
    curve = 0.018 + 0.982 * curve  # 1.8% base fog without clipping top highlights
    return np.clip(curve, 0.0, 1.0).astype(np.float32)


def film_curve(values, S=1.0, gamma=2.222):
    """Map 0..1 values through the film tone curve (H&D LUT after gamma)."""
    import numpy as np
    lut = build_tone_lut(S)
    g = build_gamma_lut(gamma)
    v = np.clip(np.asarray(values, dtype=np.float64), 0.0, 1.0)
    lin = np.interp(v, np.linspace(0, 1, len(g)), g)  # apply gamma
    out = np.interp(lin, np.linspace(0, 1, len(lut)), lut)
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def film_halation(img, threshold=0.9, amount=1.0, scale=8, radius=None):
    """Bloom: bright mask -> 1/8 scale -> gaussian blur -> bilinear upscale -> add.
    spec §4 (low-frequency, cheap). Default blur radius at 1/8 scale is
    max(2, min(dh, dw) // 8) (~12.5% of short side) so halation stays local."""
    import numpy as np
    arr = np.asarray(img, dtype=np.float32)
    h, w = arr.shape[:2]
    mask = np.clip((arr - threshold) / max(1e-6, 1.0 - threshold), 0.0, 1.0)
    dh, dw = max(1, h // scale), max(1, w // scale)
    small = mask[:dh * scale, :dw * scale].reshape(dh, scale, dw, scale).mean(axis=(1, 3))
    r = max(2, min(dh, dw) // 8) if radius is None else max(1, int(radius))
    small = _gaussian_blut(small, radius=r)
    ys = np.linspace(0.0, dh - 1, h, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, dw - 1, w, dtype=np.float32)[None, :]
    big = _bilinear_at(small, xs, ys)
    return np.clip(arr + big * amount, 0.0, 1.0).astype(np.float32)


def film_grain(img, grain=0.0):
    """r61 single-layer silver grain: deterministic integer-hash dither,
    +-15 quantization x grain/125 (spec §4)."""
    import numpy as np
    arr = np.asarray(img, dtype=np.float32)
    if grain == 0:
        return arr
    noise = _film_hash(arr.shape[:2])
    step = 1.0 / 127.5  # quantize to +-15 of 255 then scale
    quant = np.round(noise * 15.0) / 15.0
    delta = quant * (grain / 125.0)
    return np.clip(arr + delta * step * 15.0, 0.0, 1.0).astype(np.float32)


def apply_grain(img, grain=0.0):
    """Double-layer silver grain: 55% fine + 45% crystal clumps (coarse layer
    at 3x scale, bilinear upscale). spec §4 / constants 0.55/0.45/3.0."""
    import numpy as np
    arr = np.asarray(img, dtype=np.float32)
    if grain == 0:
        return arr
    fine = _film_hash(arr.shape[:2], seed=1)
    h, w = arr.shape[:2]
    ch, cw = max(1, h // 3), max(1, w // 3)
    coarse_small = _film_hash((ch, cw), seed=2)
    ys = np.linspace(0.0, ch - 1, h, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, cw - 1, w, dtype=np.float32)[None, :]
    coarse = _bilinear_at(coarse_small, xs, ys)
    layer = 0.55 * fine + 0.45 * coarse
    step = 1.0 / 255.0
    quant = np.round(layer * 15.0) / 15.0
    delta = quant * (grain / 125.0)
    return np.clip(arr + delta * step * 15.0, 0.0, 1.0).astype(np.float32)


def sepia_rgb(rgb):
    """Warm sepia tint 'r79': R*1.07, G*0.74, B*0.43 (spec §4 / constants)."""
    import numpy as np
    arr = np.asarray(rgb, dtype=np.float32)
    out = np.empty_like(arr)
    out[..., 0] = arr[..., 0] * 1.07
    out[..., 1] = arr[..., 1] * 0.74
    out[..., 2] = arr[..., 2] * 0.43
    return np.clip(out, 0.0, 1.0)


def apply_clarity(img, amount=0.0):
    """Local contrast (mid-tone detail): g + (g - large_blur) * amount *
    mid-tone weight; radius = short_side/50, 4x downsample for the big blur.
    spec §4 / constants (50.0, 4.0)."""
    import numpy as np
    arr = np.asarray(img, dtype=np.float32)
    if amount == 0:
        return arr
    h, w = arr.shape[:2]
    radius = max(1, min(h, w) // 50)
    dh, dw = max(1, h // 4), max(1, w // 4)
    small = arr[:dh * 4, :dw * 4].reshape(dh, 4, dw, 4).mean(axis=(1, 3))
    small = _gaussian_blut(small, radius=max(1, radius // 4))
    yy = (np.arange(h) * dh // h).astype(np.int64)
    xx = (np.arange(w) * dw // w).astype(np.int64)
    blur = small[np.ix_(yy, xx)]
    detail = arr - blur
    mid = np.exp(-((arr - 0.5) ** 2) / (2 * 0.25 ** 2))  # mid-tone weight
    out = arr + detail * (amount / 100.0) * mid
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def edge_preserving_nr(img, strength=0.0):
    """Edge-preserving denoise (3x3 trimmed mean + soft edge gate).

    Implemented once, in ``mono_headless.look`` (P1.1/P1.2); imported lazily to keep
    the module graph acyclic.
    """
    from . import look as _look
    return _look.edge_preserving_nr(img, strength)


def apply_hdr(img, amount=0.0):
    """Single-frame HDR: shadow toe lift + highlight shoulder compression."""
    from . import look as _look
    return _look.apply_hdr(img, amount)


def apply_sky_gradient(g, amount=0.0):
    """Top-down sky darkening with calibrated power falloff."""
    from . import look as _look
    return _look.apply_sky_gradient(g, amount)


# --- spots (P0.1-5) --------------------------------------------------------

def apply_spots(arr, spots):
    """Remove listed spots (x, y, radius)."""
    raise NotImplementedError("P0.1-3 stub: donor+Poisson healing, P0.1-5")


def _spot_fill_v269(arr, x, y, r):
    """V2.69 fallback: robust ring sampling + plane-fit fill + smoothstep."""
    raise NotImplementedError("P0.1-3 stub: P0.1-5")


# --- master pipeline -------------------------------------------------------

def process_linear(linear, settings=None):
    """Master pipeline raw->final. Call order documented in pipeline.py.

    Chains the above; not-yet-implemented stages raise NotImplementedError.
    """
    import numpy as np  # noqa: F401  (kept for when stages land)
    # 1 decode/orient/downsample -> linear already linear raw (caller decoded)
    # 2 tone: build_gamma_lut -> build_tone_lut -> film_curve (pure, available)
    # 3 film: film_halation -> film_grain/apply_grain -> sepia_rgb (available)
    # 4 clarity (available) -> 5 lighting (stub) -> 6 hdr (stub)
    # 7 dodge/burn mask -> 8 spots (stub) -> 9 export (stub)
    raise NotImplementedError("P0.1-3: pipeline wired; stages enabled as implemented")


# --- preset/filter samples (UI support) ------------------------------------

def _make_scenery_base(width, height):
    """Synthetic scenery base (sky gradient + mountains + water + sun) for
    filter sample thumbnails."""
    raise NotImplementedError("P0.1-3 stub: UI support (P2)")


def make_filter_sample(base, params):
    """Render one filter's sample thumbnail from a scenery base."""
    raise NotImplementedError("P0.1-3 stub: UI support (P2)")


# --- I/O & metadata --------------------------------------------------------

def read_raw_info(path):
    raise NotImplementedError("P0.1-3 stub: P1.6")


def read_raw_exif(path):
    raise NotImplementedError("P0.1-3 stub: exifread/piexif, P1.6")


def read_shot_datetime(path):
    raise NotImplementedError("P0.1-3 stub: P1.6")


def extract_embedded_thumb(path, max_w=1600):
    raise NotImplementedError("P0.1-3 stub: rawpy.extract_thumb, P1.1")


def save_jpg_with_exif(img, path, exif_dict=None):
    raise NotImplementedError("P0.1-3 stub: P1.7 export")


def save_tiff_with_exif(img, path, exif_dict=None):
    raise NotImplementedError("P0.1-3 stub: P1.7 export")


def tiff_is_denoised(path):
    raise NotImplementedError("P0.1-3 stub: TIFF tag270 check, P1.7")


# --- entry -----------------------------------------------------------------

def main(argv=None):
    raise NotImplementedError("P0.1-3 stub: CLI entry, P0.2-3+")


# --- internal gaussian helper (numpy separable) ----------------------------

def _gaussian_blut(arr, radius):
    import numpy as np
    radius = int(max(1, radius))
    sigma = max(0.8, radius / 2.0)
    k = np.arange(-radius, radius + 1, dtype=np.float64)
    ker = np.exp(-(k ** 2) / (2 * sigma ** 2))
    ker /= ker.sum()
    # pad + convolve separably via cumsum-free direct (small radius)
    def conv1d(a, axis):
        pad = [(0, 0)] * a.ndim
        pad[axis] = (radius, radius)
        ap = np.pad(a, pad, mode='edge')
        out = np.zeros_like(a, dtype=np.float64)
        n = a.shape[axis]
        for i, kwc in enumerate(ker):
            sl = [slice(None)] * a.ndim
            sl[axis] = slice(i, i + n)
            out += kwc * ap[tuple(sl)]
        return out
    out = conv1d(arr.astype(np.float64), 0)
    out = conv1d(out, 1)
    return out.astype(np.float32)


# --- look-engine delegation (P1) --------------------------------------------
# The look/tone engine lives in mono_headless.look (profiles + slider maths).
# These thin wrappers keep core.py the single import surface for the pipeline
# order documented in pipeline.py, so callers never have to know which module
# a stage happens to live in.

def apply_tone(g, params):
    """Apply the 8 recovered slider values (TONE_NAMES order) to a gamma-domain image."""
    from . import look as _look
    return _look.apply_tone(g, params)


def apply_vignette(g, amount=0.0):
    """Radial vignette darkening, amount 0..100."""
    from . import look as _look
    return _look.apply_vignette(g, amount)


def auto_exposure(g, raw_mean=None):
    """Median-targeted lift for dim frames; skipped for dark-room captures."""
    from . import look as _look
    return _look.auto_exposure(g, raw_mean)


def lighting_mask(mode, strength=60.0, shape=(3, 4)):
    """Smooth light field for one of the 8 recovered lighting modes."""
    from . import look as _look
    return _look.lighting_mask(mode, strength, shape)


def apply_lighting(g, mode="Off", strength=60.0):
    """Multiply a lighting field onto the image (replaces the P0 stub)."""
    from . import look as _look
    return _look.apply_lighting(g, mode, strength)


def render_gray(path, look="Standard", **kw):
    """Full look chain for one RAW file -> float32 0..1 grayscale."""
    from . import look as _look
    return _look.render_gray(path, look, **kw)
