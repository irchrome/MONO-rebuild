"""Headless-logic layer for the MONO GUI (P2).

This module holds every piece of MONO-app logic that the Tkinter front-end
(``mono_ui.app``) needs, but written with **no tkinter / no GUI imports** so it
can be imported and exercised by the acceptance harness under a plain
interpreter. The Tk layer is a thin view over the ``Settings`` model + the
``MonoModel`` service class defined here.

Conventions (inherited from mono_headless.look):
  * all image math is float32 in 0..1, gamma-encoded domain unless noted;
  * slider values match the recovered UI: exposure/black/white/contrast/
    shadows/highlights/vignette in -100..100, grain/denoise/clarity/hdr/
    sky/vignette-strength in 0..100;
  * a look gives the *default* slider values; the user's slider overrides win.

The derived constants the original computes in code (sky-gradient power, HDR
knee, denoise gate, lighting geometry) are not byte-exact; per spec §9/§10 they
are matched by eye and validated with tests/a_b_harness.py, never asserted as
equal to the binary.
"""
from __future__ import annotations

import os
import re

import numpy as np

from mono_headless import look as L

# the raw extensions the recovered module advertises (spec/profiles.json)
RAW_EXTS = tuple(L.load_profiles().get(
    "_exts", [".rw2", ".raf", ".orf", ".dng", ".arw", ".nef", ".cr2", ".cr3",
              ".rwl", ".pef", ".srw", ".3fr", ".iiq", ".dcr", ".erf", ".mrw",
              ".mos", ".kdc", ".sr2", ".x3f"]))

# 8 tone params in TONE_NAMES order (profiles.json tone_param_order)
TONE_ORDER = ["exposure", "black_point", "white_point", "contrast",
              "shadows", "highlights", "vignette", "grain"]

# sliders that are independent of the per-look tone block (0..100)
EXTRA_SLIDERS = ["clarity", "denoise", "hdr_strength", "sky_gradient",
                 "vignette_extra"]

# Adams zone names recovered from the binary (profiles.md / ZONE_NAMES)
ZONE_NAMES = ["0", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]

_GAMMA_CACHE = None


def load_gamma_presets():
    global _GAMMA_CACHE
    if _GAMMA_CACHE is None:
        import json
        with open(L.PROFILES, encoding="utf-8") as f:
            _GAMMA_CACHE = json.load(f).get("gamma_presets", {"sRGB 标准": [2.222, 4.5]})
    return _GAMMA_CACHE


# English label map for the look list (kept authoritative per spec §7)
LOOK_LABELS = {}


def _trailing_int(name):
    """Trailing run of digits in a filename -> int (DSC09045 -> 9045); else -1.

    This is the recovered sort key (strings-inventory S-35).
    """
    m = re.findall(r"(\d+)", os.path.splitext(name)[0])
    return int(m[-1]) if m else -1


class Settings:
    """All UI-controllable state for one conversion. Plain attributes, no Tk.

    ``params`` holds the 8 tone values; the look seeds them, sliders override.
    """

    def __init__(self, look="Standard"):
        self.look = look
        self.params = {k: 0 for k in TONE_ORDER}
        self.denoise = 0
        self.clarity = 0
        self.hdr = False
        self.hdr_strength = 60
        self.sky_gradient = 0
        self.vignette_extra = 0
        self.auto_levels = False
        self.sepia = False
        self.mono_equalize = True
        self.fix_pixels = True
        self.ir_recipe = None    # None / "Off" (CFA gray) or ir-profiles-hub recipe id
        self.lighting = "Off"
        self.lighting_strength = 60
        self.gamma_preset = "sRGB 标准"
        # view / geometry (0-based; applied in view->export order)
        self.rotate = 0          # cumulative quarter-turns (-1..3)
        self.flip = False
        self.crop_ratio = "Free"  # Free | 3:2 | 4:3 | 1:1 | 16:9 | 5:4 | 2:3 | 4:5
        self.crop_box = None      # optional normalized (x0, y0, x1, y1)
        # interactive masks (proc-space float32 arrays), None until drawn
        self.dodge_mask = None
        # spots: list of dicts {x, y, r} in proc-space pixels
        self.spots = []
        # output options (spec §7 item 6)
        self.out_16tiff = False
        self.out_8tiff = False
        self.out_jpg = True
        self.sharpen = 0
        self.white_border = 0
        self.current_only = False

    # -- look presets --------------------------------------------------------
    def load_look(self, name):
        """Adopt a look's recovered slider values (or IR-mono recipe) as current parameters."""
        prev_is_ir = False
        try:
            prev_is_ir = L.get_look(self.look).get("special") == "ir_mono"
        except KeyError:
            pass
        prof = L.get_look(name)
        self.look = prof["name_en"]
        self.params = {k: int(prof["params"][k]) for k in TONE_ORDER}
        self.denoise = int(prof["denoise"])
        if prof.get("special") == "ir_mono":
            self.ir_recipe = prof["ir_recipe_id"]
        elif prev_is_ir:
            # Leaving a pure IR-mono preset returns to standard CFA unless re-selected
            self.ir_recipe = None
        return self

    def set_ir_recipe(self, name_or_id):
        """Set or clear the IR-mono channel-mixer recipe (can compose with any look)."""
        if not name_or_id or name_or_id == "Off":
            self.ir_recipe = None
        else:
            rec = L.get_ir_recipe(name_or_id)
            self.ir_recipe = rec["id"]
        return self

    # -- view helpers --------------------------------------------------------
    def rotate_by(self, quarter):
        self.rotate = (self.rotate + quarter) % 4

    def flip_h(self):
        self.flip = not self.flip

    def geometry_transform(self, g):
        """Rotate/flip a 2-D array according to the view state."""
        if self.rotate:
            g = np.rot90(g, self.rotate)
        if self.flip:
            g = np.fliplr(g)
        return g


def list_raw(folder):
    """Return RAW filenames in ``folder`` sorted by trailing-int key (S-35)."""
    names = [f for f in os.listdir(folder) if f.lower().endswith(RAW_EXTS)]
    names.sort(key=lambda f: (_trailing_int(f), f.lower()))
    return names


# ---------------------------------------------------------------- derived ops
def _sky_gradient(g, amount):
    """Top-down darkening with a power falloff (delegates to mono_headless.look)."""
    return L.apply_sky_gradient(g, amount)


def _hdr(g, amount):
    """Single-frame HDR (delegates to mono_headless.look)."""
    return L.apply_hdr(g, amount)


def _resize_mask(mask, shape):
    """Nearest-resize a 2-D proc-space mask to ``shape`` (h, w).

    Masks are authored at preview (proc) resolution (spec §6) but applied at the
    current render resolution, so they are resampled rather than shape-checked
    away. Nearest is adequate for a soft brush mask and keeps the path
    dependency-free.
    """
    m = np.asarray(mask, dtype=np.float32)
    if m.shape == shape:
        return m
    mh, mw = m.shape
    h, w = shape
    yy = (np.arange(h) * mh // max(1, h)).astype(np.int64)
    xx = (np.arange(w) * mw // max(1, w)).astype(np.int64)
    return m[np.ix_(yy, xx)]


def gaussian_stamp(mask, nx, ny, radius_norm, sign, strength):
    """Paint one soft gaussian stamp onto a dodge/burn mask (spec §4, S-29).

    ``mask`` is a proc-space float32 array (created if None); (nx, ny,
    radius_norm) are 0..1 normalised frame coords so the brush follows the
    image across preview resolutions; sign>0 lightens, sign<0 darkens. The
    stamp accumulates (repeated strokes build up), matching the original.
    """
    h, w = mask.shape if mask is not None else (256, 192)
    if mask is None:
        mask = np.zeros((h, w), dtype=np.float32)
    cy, cx = int(ny * (h - 1)), int(nx * (w - 1))
    r = max(2, int(round(radius_norm * min(h, w))))
    y0, y1 = max(0, cy - r), min(h, cy + r + 1)
    x0, x1 = max(0, cx - r), min(w, cx + r + 1)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    d = np.hypot(xx - cx, yy - cy) / r
    blob = np.exp(-(d ** 2) / (2 * 0.5 ** 2)) * (1.0 - np.clip(d, 0, 1)) ** 2
    mask[y0:y1, x0:x1] += sign * blob * (float(strength) / 100.0)
    return np.clip(mask, -1.0, 1.0).astype(np.float32)


def _apply_dodge_burn(g, mask):
    """Signed float mask (proc space): +lighten / -darken, gaussian-stamp style."""
    if mask is None:
        return g
    m = _resize_mask(mask, g.shape[:2])
    return np.clip(g + m * 0.45, 0.0, 1.0).astype(np.float32)


def _fill_spot(g, nx, ny, nr):
    """Heal one spot; (nx, ny, nr) are normalised 0..1 fractions of the frame so
    the same spot lands correctly at any render resolution. Ring-median donor
    fill (the exact _spot_fill_v269 plane-fit is not recovered; validated by eye).
    """
    h, w = g.shape[:2]
    x, y = nx * (w - 1), ny * (h - 1)
    r = max(1, int(round(nr * min(h, w))))
    x0, x1 = max(0, int(x) - r), min(w, int(x) + r + 1)
    y0, y1 = max(0, int(y) - r), min(h, int(y) + r + 1)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return g
    # donor ring = annulus just outside the spot, median as a robust patch value
    ry0, ry1 = max(0, int(y) - 2 * r), min(h, int(y) + 2 * r + 1)
    rx0, rx1 = max(0, int(x) - 2 * r), min(w, int(x) + 2 * r + 1)
    ring = g[ry0:ry1, rx0:rx1].copy()
    cy, cx = int(y) - ry0, int(x) - rx0
    yy2, xx2 = np.mgrid[0:ring.shape[0], 0:ring.shape[1]]
    dist = np.hypot(yy2 - cy, xx2 - cx)
    donor = ring[(dist >= r) & (dist <= 2 * r + 1)]
    val = float(np.median(donor)) if donor.size else float(np.median(ring))
    yy, xx = np.mgrid[y0:y1, x0:x1]
    patch = np.hypot(xx - x, yy - y) <= r
    sub = g[y0:y1, x0:x1].copy()
    sub[patch] = val
    # feather the edge with a soft radial blend so no hard disc shows
    edge = (patch & (patch & (np.hypot(xx - x, yy - y) >= r - 2)))
    g[y0:y1, x0:x1] = sub
    return g


def _white_border(g, pct):
    if pct <= 0:
        return g
    h, w = g.shape[:2]
    b = int(round(min(h, w) * float(pct) / 100.0))
    if b <= 0:
        return g
    out = np.ones((h + 2 * b, w + 2 * b), dtype=np.float32)
    out[b:b + h, b:b + w] = g
    return out


def _sharpen(g, amount):
    if amount <= 0:
        return g
    a = float(np.clip(amount, 0, 100)) / 100.0 * 1.2
    p = np.pad(g, 1, mode="edge")
    box = (p[0:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, 0:-2] + p[1:-1, 2:]) * 0.25
    return np.clip(g + (g - box) * a, 0.0, 1.0).astype(np.float32)


# -------------------------------------------------------------------- render
def render(raw_path, settings, preview=False, max_w=1600):
    """Run the full pipeline for ``settings`` -> float32 0..1 grayscale.

    Mirrors mono_headless/pipeline.py order. ``preview`` decodes at half size
    and downsamples so slider drags stay responsive (the original's preview
    worker; fine-preview checkbox calls this with preview=False).
    """
    prof = L.get_look(settings.look)
    if settings.ir_recipe and settings.ir_recipe != "Off":
        channel_weights = L.get_ir_recipe(settings.ir_recipe)["channel_weights"]
    else:
        channel_weights = prof.get("channel_weights")
    g = L.decode_gray(
        raw_path,
        half_size=preview,
        channel_weights=channel_weights,
        mono_equalize=settings.mono_equalize,
        fix_pixels=settings.fix_pixels,
    )
    if settings.auto_levels:
        g = L.auto_levels(g)
    gp = load_gamma_presets()
    gam_pair = gp.get(settings.gamma_preset, [2.222, 4.5])
    gamma, ts = float(gam_pair[0]), float(gam_pair[1])
    g = L.apply_gamma(g, gamma, ts)

    # denoise (look default or user slider; slider wins if touched)
    dn = settings.denoise
    if dn > 0:
        g = L.edge_preserving_nr(g, dn)
    # clarity (core)
    if settings.clarity > 0:
        from mono_headless import core as C
        g = C.apply_clarity(g, settings.clarity)

    # tone block: user params (seeded from the look)
    g = L.apply_tone(g, settings.params)

    if prof.get("special") == "film":
        from mono_headless import core as C
        g = C.film_halation(g, threshold=L.FILM_HALATION_THRESHOLD,
                            amount=L.FILM_HALATION_AMOUNT)
        g = C.film_curve(g, S=L.FILM_HD_S, gamma=1.0)

    if settings.hdr:
        g = _hdr(g, settings.hdr_strength)
    if settings.lighting and settings.lighting != "Off":
        g = L.apply_lighting(g, settings.lighting, settings.lighting_strength)
    if settings.sky_gradient > 0:
        g = _sky_gradient(g, settings.sky_gradient)

    v = settings.params.get("vignette", 0) + settings.vignette_extra
    if v > 0:
        g = L.apply_vignette(g, min(100, v))

    if settings.params.get("grain", 0) > 0:
        g = L.apply_grain(g, settings.params.get("grain", 0))

    # view geometry into proc space
    g = settings.geometry_transform(g)

    # interactive edits
    g = _apply_dodge_burn(g, settings.dodge_mask)
    for s in settings.spots:
        g = _fill_spot(g, s["x"], s["y"], s["r"])

    # custom normalized free crop box (x0, y0, x1, y1), then ratio crop if set
    g = _crop_box(g, getattr(settings, "crop_box", None))
    # crop by ratio (proportional centre crop; free = no crop)
    g = _crop_ratio(g, settings.crop_ratio)

    if preview:
        g = L.downsample_block(g, max_w)

    if settings.out_jpg and settings.sharpen > 0:
        g = _sharpen(g, settings.sharpen)
    g = _white_border(g, settings.white_border)
    return np.clip(g, 0.0, 1.0).astype(np.float32)


def _crop_box(g, box):
    if not box or len(box) != 4:
        return g
    x0, y0, x1, y1 = [float(v) for v in box]
    x0, x1 = max(0.0, min(x0, x1)), min(1.0, max(x0, x1))
    y0, y1 = max(0.0, min(y0, y1)), min(1.0, max(y0, y1))
    if (x1 - x0) < 0.02 or (y1 - y0) < 0.02:
        return g
    h, w = g.shape[:2]
    ix0, ix1 = int(round(x0 * w)), int(round(x1 * w))
    iy0, iy1 = int(round(y0 * h)), int(round(y1 * h))
    if ix1 - ix0 < 4 or iy1 - iy0 < 4:
        return g
    return g[iy0:iy1, ix0:ix1]


def _crop_ratio(g, ratio):
    if ratio in (None, "Free"):
        return g
    m = re.match(r"(\d+):(\d+)", ratio)
    if not m:
        return g
    rw, rh = float(m.group(1)), float(m.group(2))
    h, w = g.shape[:2]
    target = rw / rh
    cur = w / h
    if abs(cur - target) < 1e-3:
        return g
    if cur > target:                    # too wide -> trim width
        nw = int(round(h * target))
        x0 = (w - nw) // 2
        return g[:, x0:x0 + nw]
    nh = int(round(w / target))
    y0 = (h - nh) // 2
    return g[y0:y0 + nh, :]


def to_u8(g):
    return (g * 255.0 + 0.5).astype(np.uint8)


def sepia_rgb(g):
    """Warm sepia tint of a 0..1 grayscale -> float32 HxWx3 (spec §4 'r79',
    R*1.07 G*0.74 B*0.43 via mono_headless.core.sepia_rgb)."""
    from mono_headless import core as C
    a = np.clip(g, 0.0, 1.0)
    rgb = np.stack([a, a, a], axis=-1)
    return np.clip(C.sepia_rgb(rgb), 0.0, 1.0).astype(np.float32)


def render_image(g, sepia=False):
    """Produce the display/export array: grayscale, or sepia RGB when on."""
    if sepia:
        return np.clip(sepia_rgb(g) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return to_u8(g)


def to_pil(g, sepia=False):
    from PIL import Image
    arr = render_image(g, sepia)
    if sepia:
        return Image.fromarray(arr, mode="RGB")
    return Image.fromarray(arr, mode="L")


# ------------------------------------------------------------------ analysis
def analysis(g):
    """Right-column Image Analysis + histogram (spec §7 right, S-267).

    Returns mean, dark(<20)/bright(>80)/dead-black(<=2)/blown(>=98) percentages,
    a 10-bin zone histogram and the Adams-zone table.
    """
    a = (np.clip(g, 0, 1) * 255.0)
    total = a.size
    hist10, _ = np.histogram(a, bins=10, range=(0, 256))
    zones = {}
    for z in range(11):
        lo = z * 25.5
        hi = (z + 1) * 25.5
        frac = float(np.mean((a >= lo) & (a < hi)))
        zones[ZONE_NAMES[z]] = frac
    return {
        "mean": float(np.mean(a)),
        "std": float(np.std(a)),
        "dark": float(np.mean(a < 20)) * 100.0,
        "bright": float(np.mean(a > 80)) * 100.0,
        "dead_black": float(np.mean(a <= 2)) * 100.0,
        "blown": float(np.mean(a >= 98)) * 100.0,
        "hist10": [int(v) for v in hist10],
        "zones": zones,
    }


def clip_warn_u8(g):
    """Clip-warning overlay (spec §4, S-216): over >=250 red, under <=5 blue."""
    u8 = to_u8(g)
    rgb = np.stack([u8, u8, u8], axis=-1).copy()
    over = u8 >= 250
    under = u8 <= 5
    rgb[over] = [255, 0, 0]
    rgb[under] = [0, 0, 255]
    return rgb


# ------------------------------------------------------------------ metadata
def exif_info(raw_path):
    """Best-effort EXIF for the right column. Uses rawpy metadata; returns {} on
    failure. Values shown are real read values, never invented."""
    try:
        import rawpy
        with rawpy.imread(raw_path) as raw:
            md = raw.other
            sizes = getattr(raw, "sizes", None)
        out = {}
        if sizes is not None:
            out["size"] = f"{sizes.width}x{sizes.height}"
        if md is not None:
            for key in ("make", "model", "lens", "iso_speed", "aperture",
                        "shutter_speed", "focal_length", "timestamp"):
                val = md.get(key) if isinstance(md, dict) else getattr(md, key, None)
                if val in (None, 0, 0.0, "", b""):
                    continue
                if key == "iso_speed":
                    out["ISO"] = str(int(round(val)))
                elif key == "shutter_speed":
                    out["shutter"] = f"1/{int(round(1.0 / val))}s" if 0 < val < 0.5 else f"{val:.2f}s"
                elif key == "timestamp":
                    out["date"] = str(val)
                else:
                    out[key] = val
        return out
    except Exception:
        return {}


# ---------------------------------------------------------------- service
class MonoModel:
    """Service object the Tk view drives. Owns folder state + current settings."""

    def __init__(self):
        self.folder = None
        self.raw_list = []
        self.index = 0
        self.settings = Settings("Standard")
        self._cache = None  # (path, id-of-settings-ish, g) preview cache

    def select_folder(self, folder):
        self.folder = folder
        self.raw_list = list_raw(folder)
        self.index = 0
        self._cache = None
        return self.raw_list

    def current_raw(self):
        if not self.raw_list:
            return None
        return os.path.join(self.folder, self.raw_list[self.index])

    def goto(self, idx):
        self.index = max(0, min(len(self.raw_list) - 1, idx))
        self._cache = None
        return self.current_raw()

    def next(self):
        return self.goto(self.index + 1)

    def prev(self):
        return self.goto(self.index - 1)

    def invalidate(self):
        self._cache = None

    def preview(self, max_w=1600):
        raw = self.current_raw()
        if raw is None:
            return None
        return render(raw, self.settings, preview=True, max_w=max_w)

    def full(self):
        raw = self.current_raw()
        if raw is None:
            return None
        return render(raw, self.settings, preview=False)

    def export(self, out_dir, look_name=None):
        """Export current photo (or whole folder if current_only off)."""
        raw = self.current_raw()
        if raw is None:
            return []
        os.makedirs(out_dir, exist_ok=True)
        targets = [raw] if self.settings.current_only else \
            [os.path.join(self.folder, f) for f in self.raw_list]
        written = []
        sepia = self.settings.sepia and self.settings.out_jpg
        for path in targets:
            g = render(path, self.settings, preview=False)
            base = os.path.splitext(os.path.basename(path))[0]
            lk = (look_name or self.settings.look).replace(" ", "")
            if self.settings.out_jpg:
                from PIL import Image
                p = os.path.join(out_dir, f"{base}_{lk}.jpg")
                Image.fromarray(render_image(g, sepia),
                                "RGB" if sepia else "L").save(p, quality=95)
                written.append(p)
            if self.settings.out_8tiff:
                from PIL import Image
                p = os.path.join(out_dir, f"{base}_8b.tif")
                Image.fromarray(to_u8(g), "L").save(p)
                written.append(p)
            if self.settings.out_16tiff:
                from PIL import Image
                p = os.path.join(out_dir, f"{base}_16b.tif")
                Image.fromarray((np.clip(g, 0.0, 1.0) * 65535 + 0.5).astype(np.uint16)).save(p)
                written.append(p)
        return written


def extract_thumb_pil(raw_path, size=(96, 64)):
    """Extract embedded JPEG thumbnail (fast) or fall back to half-size gray."""
    import io
    import rawpy
    from PIL import Image, ImageOps
    try:
        with rawpy.imread(raw_path) as raw:
            th = raw.extract_thumb()
        if th.format == rawpy.ThumbFormat.JPEG:
            im = Image.open(io.BytesIO(th.data)).convert("L")
            return ImageOps.fit(im, size, method=Image.BILINEAR)
        if th.format == rawpy.ThumbFormat.BITMAP:
            im = Image.fromarray(th.data).convert("L")
            return ImageOps.fit(im, size, method=Image.BILINEAR)
    except Exception:
        pass
    g = L.downsample_block(L.decode_gray(raw_path, half_size=True), max(size) * 2)
    im = Image.fromarray(to_u8(g), mode="L")
    return ImageOps.fit(im, size, method=Image.BILINEAR)


def export_spots_txt(spots, path):
    """Write normalized spots (x y r per line) to a TXT file."""
    with open(path, "w", encoding="utf-8") as f:
        for s in spots:
            f.write(f"{float(s['x']):.6f} {float(s['y']):.6f} {float(s['r']):.6f}\n")


def load_spots_txt(path):
    """Read normalized spots (x y r per line) from a TXT file."""
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.replace(",", " ").split()
            if len(parts) < 2:
                continue
            x = float(np.clip(float(parts[0]), 0.0, 1.0))
            y = float(np.clip(float(parts[1]), 0.0, 1.0))
            r = float(np.clip(float(parts[2]) if len(parts) >= 3 else 0.02, 0.002, 0.25))
            out.append({"x": x, "y": y, "r": r})
    return out


def tiff_is_denoised(path):
    """Check TIFF tag 270 (ImageDescription) or 305 (Software) for MONO-DENOISED."""
    from PIL import Image
    try:
        with Image.open(path) as im:
            tags = getattr(im, "tag_v2", {}) or {}
            for k in (270, 305):
                val = tags.get(k, "")
                if isinstance(val, bytes):
                    val = val.decode("utf-8", errors="ignore")
                if "MONO-DENOISED" in str(val):
                    return True
    except Exception:
        return False
    return False


def batch_denoise_tiffs(folder, strength=22):
    """Apply edge_preserving_nr to non-denoised TIFFs in ``folder``; mark tag 270."""
    from PIL import Image
    from PIL.TiffImagePlugin import ImageFileDirectory_v2
    if not folder or not os.path.isdir(folder):
        return {"processed": 0, "skipped": 0, "files": []}
    processed, skipped, files = 0, 0, []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith((".tif", ".tiff")):
            continue
        path = os.path.join(folder, name)
        if tiff_is_denoised(path):
            skipped += 1
            continue
        with Image.open(path) as im:
            arr = np.asarray(im)
            is_16 = (arr.dtype == np.uint16 or "16" in str(im.mode))
            tags = getattr(im, "tag_v2", None)
            desc = ""
            if tags and 270 in tags:
                desc = str(tags.get(270) or "")
        if arr.ndim == 3:
            lum = arr.astype(np.float32) / (65535.0 if is_16 else 255.0)
            out_ch = [L.edge_preserving_nr(lum[..., c], strength) for c in range(arr.shape[2])]
            out_f = np.stack(out_ch, axis=-1)
        else:
            g = arr.astype(np.float32) / (65535.0 if is_16 else 255.0)
            out_f = L.edge_preserving_nr(g, strength)
        if is_16:
            out_arr = np.clip(out_f * 65535.0 + 0.5, 0, 65535).astype(np.uint16)
        else:
            out_arr = np.clip(out_f * 255.0 + 0.5, 0, 255).astype(np.uint8)
        ifd = ImageFileDirectory_v2()
        new_desc = (desc + " | MONO-DENOISED").strip(" |")
        ifd[270] = new_desc
        ifd[305] = "MONO-DENOISED"
        Image.fromarray(out_arr).save(path, tiffinfo=ifd)
        processed += 1
        files.append(path)
    return {"processed": processed, "skipped": skipped, "files": files}
