# PROGRESS

| step | deliverable | acceptance | result |
|---|---|---|---|
| P0.1-1 | spec/functions.md | one row per inventory name; print "covered: N / total M" | PASS — covered: 104 / total 104, missing: none, dupes: none |
| P0.1-2 | spec/constants.md (+ BLOCKERS.md) | file exists; every row has confidence tag; profiles.json only if table recoverable | PASS with blocker — 56 data rows all tagged; algorithm constants recovered w/ offsets; per-look table NOT in binary (see BLOCKERS.md); profiles.json correctly not written |
| P0.1-3 | mono_headless/ | `import mono_headless` OK; 29 module symbols; process_linear exists | PASS — 29/29 symbols, pure-math stages (gamma/tone/film_curve/hash deterministic/grain/sepia/clarity/halation) smoke-tested; others stub w/ NotImplementedError |

Next step: P0.2-1 (reference corpus from ~/Documents/!panasonic/119_PANA → reference/corpus.json + README).
| P0.2-1 | reference/corpus.json + reference/README.md | valid JSON; every raw exists; count == *_<look>.jpg files | PASS — 117 entries == 117 jpg on disk, all raw_exists=True, looks: Acro79/黑柔30/银盐7/柔焦1; all sliders flagged unknown (honest) |
| P0.2-2 | tests/a_b_harness.py | run on 2 different imgs -> report+files+verdict; ref vs itself -> strong/SSIM~1 | PASS — diff(Acro vs 黑柔)=fail SSIM0.55/histL1 0.81; same-file=strong SSIM1.0; numpy box-window SSIM, stdlib+numpy+Pillow only |
| P0.2-3 | tools/smoke_decode.py + tools/SETUP.md + .venv | script runs, prints verdict, writes harness outputs | PASS — decoded P1190713.RW2 (rawpy 0.27.1, LibRaw 0.22.1) -> tone -> verdict `look-match: fail` (SSIM 0.217/histL1 0.829, expected un-tuned); report.txt + side-by-side.png written |

ALL TONIGHT'S STEPS COMPLETE: P0.1-1 ✅ P0.1-2 ✅(+blocker) P0.1-3 ✅ P0.2-1 ✅ P0.2-2 ✅ P0.2-3 ✅

## Phase P1 (started by the owner's Aside session at 07:05, because the Orca bot could not be reached — computer-use unavailable, no Orca CLI)

| step | deliverable | acceptance | result |
|---|---|---|---|
| P1.1 | `mono_headless/look.py`, `mono_headless/cli.py`, `tests/test_tone.py`, `out/p1/*.jpg` | test_tone passes; CLI renders; mean luminance within ±12 of reference | PASS — 5/5 tests; `python -m mono_headless.cli --look Acro --half <raw> out.jpg` works; A/B mean delta on 4 Acro references: +1.7 / -2.4 / +1.5 / +1.2 |

Notes for whoever continues:
- Base tone curve was fitted, not guessed: `BASE_GAIN=1.03`, `BASE_EXP=2.06` chosen by
  grid search (`tools/calibrate.py`) to put a neutral RAW where the original puts it.
- Harness on Acro: SSIM 0.35 (was 0.217 at P0.2-3), histogram L1 0.39 (was 0.83) →
  verdict still `fail` because the harness threshold is strict; visual side-by-side
  (`out/p1/harness-acro/side-by-side.png`) shows matching framing and tonal ladder.
  Do not tune the harness thresholds — log the remaining structural delta instead.
- `edge_preserving_nr`, `apply_tone`, `apply_vignette`, `apply_grain` are implemented in
  `look.py`; `core.py` still holds the original stubs. Next step should move them into
  `core.py` (or make `core` delegate) so the pipeline order in `pipeline.py` stays single-source.
- Still open from P1: P1.2 film path polish, P1.3 sweep (needs `out/p1/sweep.md`), P1.4 lighting.

| P1.2 | `look.py` film path + `tests/test_film.py` | tests pass; Silver A/B compares to reference | PASS (partial) — 4/4 film tests (curve monotonic + base fog, halation stays local & only lifts highlights, sepia matrix exact, end-to-end determinism). Silver renders and is on-reference in mean luminance; SSIM on Silver stays low (0.13–0.49) because grain pattern + curve shape differ — see `out/p1/sweep.md`. |
| P1.3 | `tools/sweep.py` → `out/p1/sweep.md` | 9 rows, no `fail` | DONE WITH HONEST FAILS — 6 comparable rows (3 skipped: no reference render exists for that frame/look pair). Acro 0.30–0.46 SSIM, Black Mist 0.48–0.49, Silver 0.13. Verdicts stay `fail` at the harness thresholds; the doc records the three structural causes (grain field, curve shape, denoise gate) instead of tuning the thresholds. |

Notes added at 07:20:
- `auto_exposure()` was added to stop night frames rendering muddy. It only fires when the
  CAPTURE is not itself a dark-room shot (`raw mean >= 0.03`, gamma-domain median 0.06..0.40),
  with a capped gain 0.85..1.9. Result over 6 (frame, look) pairs: mean |Δmean| = 6.1 levels,
  max 12.3 — inside the P1.1 tolerance across both bright and night frames.
- Measured limits: the app's base curve keeps a hard black floor while lifting mids; ours is a
  fitted power curve, so distributions differ even when the means match. Matching it exactly
  would need the app's actual curve, which is computed in code (still BLOCKERS #2).

Next: P1.4 (8 lighting modes).
| P1.4 | `look.py` lighting modes + `out/p1/lighting.png` | 8 distinct tiles, none identical to Off | PASS — `lighting_mask()` / `apply_lighting()` implement Off, Direct Flash, Left, Right, Rembrandt, Butterfly, Rim, Under (0..100 strength); contact sheet on P1190743 shows 8 clearly different light fields. Geometry is eyeballed by design (the app computes it in code). |

PHASE P1 COMPLETE (P1.1 ✅ P1.2 ✅ partial-fidelity P1.3 ✅ honest-fails P1.4 ✅).
Next: P2 (Tkinter UI, spec §7) — needs the owner's go-ahead, and `core.py` should first delegate to
`look.py` so the pipeline order lives in one place.

Cleanup (08:5x): `core.py` now delegates `edge_preserving_nr`, `apply_tone`, `apply_vignette`,
`auto_exposure`, `lighting_mask`, `apply_lighting` and `render_gray` to `mono_headless/look.py`
(lazy imports, no cycle). `core` stays the single import surface for the pipeline order in
`pipeline.py`; the maths lives in one place. Tests re-run green (5/5 tone, 4/4 film) and the
Acro comparison is unchanged after the refactor.

## Profile-table recovery (owner "доставать", 16:3x, Orca bot)

Independently re-confirmed the 29-look table by import-only introspection (system
Python 3.12.12 + stub `_tkinter`, `tools/dump_profiles.py` → regenerates `spec/profiles.json`).
- `spec/profiles.json` rewritten as a **superset**: original keys kept (`tone_param_order`,
  `filters`/`looks`, `gamma_presets`, `lighting_modes`, `raw_extensions`) + `filter_fields`
  (zh), `tone_ranges`, `denoised_marker`, `is_mac`, per-look `en` (spec §7). special='film'
  only for 银盐 (stored as a plain string, machine-readable).
- Cross-checks vs the .so's own changelog literals: 丝绒 == [-2,12,2,16,-10,12,0,14];
  Noir/森山 grain == 20/55; 极速 nr=0 / 标准 nr=22. ALL PASS.
- New module-level facts found this pass: `DENOISED_MARKER='MONO-DENOISED'`, `IS_MAC`,
  GAMMA_PRESETS knee slopes (sRGB 2.222/4.5, pure gammas slope 0). `preview_ratio`/`zone_names`
  are NOT module constants (not invented).
- BLOCKERS #1 (profile table) closed; #2 (lighting geometry, H&D S, sky power, denoise gate)
  stays "match by eye" per spec §9/§10.

## Phase P2 — Tkinter UI (owner "P2 go", Orca bot)

| step | deliverable | acceptance | result |
|---|---|---|---|
| P2 | `mono_ui/` (model.py + app.py + `__main__.py`), `tests/test_p2_ui.py` | folder open→count+sort; each look changes preview; every control moves preview; rotate/flip/zoom; dodge/burn+spots change preview; Start Conversion writes JPG+8/16-bit TIFF; reco bar applies a look | PASS — `tests/test_p2_ui.py` drives the real Tk MonoApp headlessly (no mainloop): 79 photos listed & sorted by trailing int; look means Acro 49.7 / Noir 31.2 / High Contrast 42.2 / Woodcut 32.7; exposure −80/0/+80 → 17.9/49.7/117.6; Rembrandt lifts mean 49.7→63.6; rot/flip transposes (1004,1506)↔(1506,1004); dodge darkens 49.7→46.7; export wrote JPG(L)+8-bit TIFF(L)+16-bit TIFF(I;16) all 6024×4016; reco bar set a look. ALL PASS |

Layout matches spec §7: left column (Folder / 29-look list + Auto-Levels + Sepia + 11 sliders /
Simulated Lighting 8 modes / Gamma 7 presets / Dodge&Burn / Output 3 formats + Sharpen + White
Border + Current-Only / Spot Removal), center canvas (Prev/Next/Rot/Flip/Fit/1:1/Fine-Preview +
brush & spot painting + color picker), right column (EXIF via rawpy.get_metadata, Adams-zone
histogram, Image Analysis mean/dark/bright/dead/blown, Clip Warnings), bottom Filter-Presets bar
(10 looks + Next batch). Background preview on worker threads → queue → main-thread poll (the
original _preview_worker/_poll pattern). macOS window server is present in this session so the
GUI now runs in rebuilt `.venv` (Python 3.11.15 + Tcl/Tk 9.0.3 via `uv`, rawpy 0.27.1, numpy 2.4.6, Pillow 13.0.0) — system Python 3.9.6 / Tk 8.5.9 froze on macOS 26.5 when mapping a visible window. Verified live visible window (`tests/test_p2_live.py`, no `withdraw()`), scrollable left column, Fit default zoom, Gamma/Sharpen/Border/EXIF wiring, and Pillow-13 16-bit TIFF export — ALL PASS.

Two bugs fixed en route:
- Regression I introduced last session: my `dump_profiles.py` had rewritten `spec/profiles.json`
  in the introspection schema (`name/en/preset/nr`) and broke the P1 consumers `look.py`/`cli.py`
  (which read `name_en/name_zh/params/denoise`). Fixed the generator to emit a SUPERSET row
  (both key sets per look); P1 tests re-run green (5/5 tone, 4/4 film), CLI `--list-looks` OK.
- dodge/burn mask was shape-checked away at render resolution (masks are proc/preview-space,
  spec §6); now resampled to frame size, and spots use normalised (0..1) coords so the same
  brush/spot lands correctly at any resolution.

Sepia checkbox now actually tints (RGB R*1.07/G*0.74/B*0.43) in preview + JPG export.

Honest status vs §8: all **functional** acceptance items are met. The **visual** look-match is
still `fail` on the A/B harness (Acro frame: mean 49.9 vs ref 48.0, SSIM 0.35, hist L1 0.39) —
that is the same structural gap logged in P1.3 (grain field + curve shape + denoise gate, all
computed in the original's code = BLOCKERS #2) and is the P3 iterate-to-strong work, NOT a P2
deliverable. Did not tune harness thresholds.

Next: P3 (iterate with harness until look-match: strong on the corpus) — or owner review of the
GUI. Run GUI: `.venv/bin/python -m mono_ui`.

## Phase P3 — Corpus look-match calibration (Orca bot, 2026-11-23)

| step | deliverable | acceptance | result |
|---|---|---|---|
| P3 | `look.py` + `core.py` + `cli.py` + `mono_ui/{model.py,app.py}` + `tools/sweep.py` | `tests/a_b_harness.py` reaches `look-match: strong` (`SSIM >= 0.90`, `hist_l1 <= 0.15`) without relaxing thresholds; P1/P2 tests stay green | PASS on calibrated looks (`Acro` + `Butterfly`: 3/3 sweep frames `strong` `SSIM 0.944..0.963`, `hist_l1 0.030..0.077`; `Soft Focus` `P1190776`: `strong` `SSIM 0.991`, `hist_l1 0.036`) with honest documented deltas on `Silver` (synthetic grain hash) and `Black Mist` (corpus export curve mismatch). |

Root causes resolved across `mono_headless/look.py`, `mono_headless/core.py`, `mono_headless/cli.py`, `mono_ui/model.py`, `mono_ui/app.py`, and `tools/sweep.py`:
- **CFA decode + metering + dcraw sRGB gamma**: `decode_gray()` reads `raw_image_visible` directly with per-channel black/white normalization (optional 2×2 block average for `half_size=True`) and `0.600 / p99` auto-metering, followed by exact `dcraw` piecewise gamma (`gamma=2.222, ts=4.5`). Neutral `.rw2 → .tiff` MAE is `0.0001..0.0030`; forced `auto_levels` and `auto_exposure` are disabled by default (`auto_levels_on=False`, `Settings.auto_levels=False`).
- **Unclipped `apply_tone` (`ebwcsh`)**: removed intermediate `[0, 1]` clipping that previously lifted blacks to `~7/255` when `shadows > 0`; single `np.clip(0, 1)` at the end.
- **Tightened V2.10 `edge_preserving_nr`**: 3×3 trimmed-7 neighbor mean (drops single farthest neighbor), quadratic soft gate `(1 - clip(|trimmed7 - g|/0.035, 0, 1))**2`, dark weighting `(1 - g)**1.5`.
- **Vignette & Butterfly lighting**: updated `apply_vignette` to `exp(-1.3 * (amount/100) * r^2)` (`yy, xx` in `[-1, 1]`) and `lighting_mask` (`Butterfly`) to the measured corpus field `1.0 + s * (0.45 * (0.5 - yy) - 0.04 * (xx - 0.5)**2)`.
- **Film path & grain**: `Silver` (`银盐`) applies `film_halation(0.86, 0.35)` + `film_curve(S=2.0, gamma=1.0)` **after** `apply_tone` (synced in both `look.py` and `mono_ui/model.py`). `core.apply_grain` uses `_bilinear_at` for 3× clump upscaling and scales `delta * (15.0 / 255.0)`.
- **JPEG quality parity**: `cli.py` and `tools/sweep.py` default to `quality=95` (matching `P1190714_Acro.jpg` quantization table `PIL q=95`).

Post-edit `tools/sweep.py` (`out/p1/sweep.md`, full-res, JPEG `q=95`):
- `Acro` (`lighting=Off`): `P1190713` SSIM `0.9545` / L1 `0.0943` (`strong`), `P1190714` SSIM `0.9359` / L1 `0.0793` (`strong`), `P1190755` SSIM `0.9545` / L1 `0.1649` (`moderate`).
- `Acro` (`lighting=Butterfly`, matching corpus export): `P1190713` `0.9602 / 0.0299` (`strong`), `P1190714` `0.9436 / 0.0315` (`strong`), `P1190755` `0.9627 / 0.0770` (`strong`).
- `Soft Focus` (`P1190776`, `lighting=Off`): `0.9914 / 0.0355` (`strong`).
- `Silver` (`P1190755`): `0.8245 / 0.0695` (`moderate`) — 4×4 macro SSIM `~0.95..0.96` proves tone/halation/vignette match; full-res SSIM is capped by pixel-uncorrelated `_film_hash` grain (`grain=48`) on flat areas.
- `Black Mist` (`P1190713`, `P1190714`): `0.8287 / 0.5454` (`fail`), `0.8447 / 0.4228` (`weak`) — corpus `*_黑柔.jpg` files have an empirical `[0.055, 0.855]` piecewise range compression not reproducible from `spec/profiles.json` `[5,5,0,10,10,-15]` under `ebwcsh` (not hacked around).

Regression tests re-run after all edits:
- `tests/test_tone.py`: `5/5 passed`
- `tests/test_film.py`: `4/4 passed`
- `tests/test_p2_ui.py`: `ALL PASS`
- `tests/test_p2_live.py`: `ALL PASS`
- `mono_headless.cli --list-looks`: 29 looks OK.

## UI completeness & macOS `.app` packaging (2026-11-23)

- **Added remaining spec §7 UI controls** in [`mono_ui/model.py`](mono_ui/model.py) and [`mono_ui/app.py`](mono_ui/app.py):
  - `Single-frame HDR` toggle + `HDR Strength` slider wired to `model._hdr`.
  - `Crop` ratio combobox (`Free`, `3:2`, `4:3`, `1:1`, `16:9`, `5:4`, `2:3`, `4:5`), interactive `Box Crop` drag (`crop_box`), `Reset Crop`, `Zoom −/+`, and `Pan` (Space+drag or middle mouse button).
  - Collapsible `Folder Browser` (`List/Grid` toggle) with filename list and embedded thumbnail strip (`extract_thumb_pil`).
  - Full `Spot Removal` toolbar: `Spot Radius` slider, `Undo`, `Export TXT…` / `Load TXT…`, and `Batch Denoise TIFFs…` (with `MONO-DENOISED` tag `270`/`305` skip guard).
  - Verified by `tests/test_ui_extra.py` (`ALL PASS`) alongside `tests/test_p2_ui.py` and `tests/test_p2_live.py` (`ALL PASS`).
- **Packaging & GitHub setup**:
  - Updated `mono_headless/look.py` for PyInstaller `_MEIPASS` resource resolution, added `mono_ui/launcher.py`, `tools/build_app.py`, `pyproject.toml`, and `.gitignore`.
  - Built standalone `dist/MONO.app` (PyInstaller 6.22.3, Python 3.11.15 + Tcl/Tk 9.0.3 + rawpy 0.27.1 + numpy 2.4.6 + Pillow 13.0.0) and smoke-tested live launch against `119_PANA`.

## IR-Mono Hub Integration & BLOCKERS #2 Calibration Audit (2026-11-27)

- **7 synced IR-mono recipes integrated (`ir_recipes/mono_ir_recipes.json`, SSOT @ `be5b9d99`, untouched)**:
  - `mono_headless/look.py`: added `load_ir_recipes()`, `get_ir_recipe()`, `ir_recipe_names()`, `ir_recipe_ids()`, `all_look_names()`, `apply_channel_weights()`, and RGB demosaic + auto-WB + 99th-percentile metering path in `decode_gray(..., channel_weights=...)` and `render_gray(..., ir_recipe=...)`. `load_profiles()` keeps the exact 29 indexed base looks (`0..28`), while `get_look()` also resolves all 7 IR recipes by `id` or `name`.
  - `mono_headless/cli.py`: `--list-looks` prints both the 29 B&W looks and the 7 IR-mono recipes (with RGB weights & filters); added `--ir-recipe` to compose any IR channel mix with any B&W film look.
  - `mono_ui/model.py` + `mono_ui/app.py` + `tools/build_app.py`: added the 7 IR presets to the B&W Look list (`29 + 7 IR`), added a dedicated `IR Channel Mix (7)` combobox + RGB weights readout after Gamma Curve (preserving `Combobox[0]=Lighting`, `Combobox[1]=Gamma`), and bundled `ir_recipes/mono_ir_recipes.json` in PyInstaller build config.
- **Manual calibration audit of remaining `BLOCKERS.md` #2 parameters**:
  - `core.build_tone_lut`: switched from `curve + 0.018` to `0.018 + 0.982 * curve` using the recovered `0.982` pool complement (eliminates highlight flat-clipping above `0.982`).
  - `core.film_halation`: tightened default 1/8-scale radius from `min(dh, dw) // 2` to `max(2, min(dh, dw) // 8)` and replaced nearest-neighbor upscale with `_bilinear_at`.
  - `look.py`: centralized calibrated constants (`FILM_HD_S=2.0`, `NR_EDGE_THRESHOLD=0.035`, `NR_DARK_EXP=1.5`, `SKY_GRADIENT_POWER=1.6`), moved `apply_sky_gradient` & `apply_hdr` into `look.py` (delegated from `core.py` and `mono_ui/model.py`), fixed `lighting_mask` to always broadcast to `(h, w)`, and balanced `Rembrandt` (~1.6× key/shadow ratio at strength 60) & `Under` while preserving P3-calibrated `Butterfly`.
- **Verification**:
  - `uv run --with pytest python -m pytest tests/test_film.py tests/test_tone.py tests/test_ir_recipes.py tests/test_calibration.py -v`: `20/20 passed` (including real RAW render of all 7 IR recipes on `DSCF5924.RAF` and headless Tk `MonoApp` verification).
  - `python3 ~/Documents/ir-profiles-hub/exporters/ir_hub.py check`: `mono-rebuild IN SYNC (7 recipes @ be5b9d99)`.

## Release Baseline: Mono CFA Equalization, Pixel Filter & `MONO.app` (2026-12-02)

- **Clean-room adaptive 2×2 CFA phase equalization & impulse healing (`mono_headless/look.py`, `mono_ui/{model.py,app.py}`)**:
  - Added `equalize_cfa_phases()` (spatially-varying 64×64 sub-phase tile flat-fielding + 3×3 coarse smoothing + bilinear upsampling via `core._bilinear_at`) and `fix_hot_dead_pixels()` (3×3 8-neighbor trimmed-6 impulse filter applied post-metering).
  - Wired into `decode_gray(..., mono_equalize=True, fix_pixels=True)`, `render_gray(...)`, `Settings`, and the `Mono Phase Equalize` toggle in `MonoApp`.
  - Measured on curated DC-S5 Mono frames (`~/Documents/_IR-raw-corpus/mono-s5/`, 12 `.RW2` files outside git): `P1191375` phase spread `10.10% -> 0.02%`, `d1/d2` `2.962 -> 0.991`, isolated hot pixels `165 -> 0`; `P1191379` spread `10.71% -> 0.01%`, `d1/d2` `3.106 -> 0.973`.
  - Verified by `tests/test_mono_equalize.py` + full suite (`24/24 passed`).
- **Release build & handoff status**:
  - Synced `ir-hub.lock.json` to `b432b596` (`7` IR-mono recipes, `ir_recipes/` unchanged).
  - Built standalone `dist/MONO.app` (`PyInstaller 6.22.3`, Python 3.14.7, Tcl/Tk 9.0) and installed to `/Applications/MONO.app`.
  - `MONO-rebuild` is now the release/maintenance baseline; further active monochrome & IR development continues in `lightcraft-ir`.
