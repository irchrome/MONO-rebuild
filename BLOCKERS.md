# BLOCKERS

Per standing rules: missing data only, never invented. Each item names exactly what is missing.

## P0.1-2 (constants/profiles) — RESOLVED 06:00 (see bottom) / original note below

1. **Per-look parameter rows for ~27 of 29 looks.** The compiled module does NOT store the look
   table as a contiguous int/float data array (full 1.9 MB int8 + double step-8 scan found no
   coherent 29-row table). Cython builds the list at module-init via code. To read it we must
   import `MONO_PC` inside the bundled Python (`.../Contents/Frameworks/Python.framework/.../3.12`)
   and introspect the look list — that runs the original binary, outside read-only scope.
   → Needs owner OK to run a read-only introspection of the bundled interpreter, or accept
     look-matching-by-eye (spec §9/§10) instead.
2. **H&D S parameter, exact halo radius, denoise soft-gate weight, sky-gradient power,
   per-preset lighting-mask geometry** are computed from arguments in code; no standalone literal
   exists to recover. Only their recipes (spec §4 / changelog) are known.
3. The 8-int profile-row field order is INFERRED (see spec/constants.md §2), not confirmed.

## RESOLVED — look profile table recovered (owner, 2026-11-22 06:00)

The 29-look table WAS readable: it is built at module init, so it only needed a CPython 3.12
interpreter to import the compiled module in. Done with Homebrew python3.12 + a venv
(numpy, pillow, rawpy, exifread, piexif) and stubbed tkinter; the .so links only libSystem,
so no framework games were needed.

Recovered and now the authoritative data:
- `spec/profiles.md` — human-readable table of all 29 looks (zh + English name, the 8 tone
  params, denoise, special).
- `spec/profiles.json` — machine-readable (tone_param_order, looks[], gamma_presets,
  lighting_modes, zone_names, preview_ratio, raw_extensions).

Verified against the running app: 高反差 = exp 0 / black 10 / white 8 / contrast 35 /
vignette 25 / grain 12 and Acro = 0/6/4/22/8/10/12/15 — both match what the UI displays
when that look is applied. Parameter order = TONE_NAMES:
exposure, black_point, white_point, contrast, shadows, highlights, vignette, grain.

Only 银盐 (Silver, index 3) has `special = "film"`; the other 28 are pure tone-param rows.
Still unrecovered from binary literals (manually calibrated & unit-tested in `tests/test_calibration.py`, per spec §9/§10):
- **H&D `S` value**: calibrated to `FILM_HD_S = 2.0` (P3 `Silver` 4× macro SSIM ~0.96, `hist_l1 ~0.07`); `build_tone_lut` now uses the recovered `0.018` / `0.982` base-fog complement (`0.018 + 0.982 * curve`) so highlights reach `1.0` without flat-clipping above `0.982`.
- **Halation radius**: calibrated to local 1/8-scale radius `max(2, min(dh, dw) // 8)` (~12.5% of short side, replacing the overly wide `// 2`) with smooth `_bilinear_at` upscale (`threshold=0.86`, `amount=0.35`).
- **Denoise soft-gate weight**: P3 corpus-calibrated `NR_EDGE_THRESHOLD = 0.035`, quadratic gate `(1 - edge/0.035)^2`, dark weighting `(1 - g)^1.5` (`NR_DARK_EXP = 1.5`).
- **Sky-gradient power**: single-source `apply_sky_gradient()` in `mono_headless/look.py` with `SKY_GRADIENT_POWER = 1.6`, `SKY_GRADIENT_MAX_DARKEN = 0.55`.
- **Per-preset lighting-mask geometry**: `Butterfly` P3 corpus-calibrated (`SSIM 0.96+`); `Rembrandt` calibrated to key/shadow contrast ratio ~1.6× at default `strength=60` (matching spec/constants.md `×1.6`); `Left`/`Right` exact mirrors; `Under` bottom key + subtle top falloff; all 8 modes broadcast to full `(h, w)`.

## Not blockers (resolved)
- Algorithm numeric constants: recovered with offsets in spec/constants.md.
- Look names / categories / history: recovered from .so strings + changelog.
