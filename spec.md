# MONO (English) — Reimplementation Specification

Target: a from-scratch, English-language reimplementation of the Chinese app
"MONO 专业版" (by 镜头小灰), a batch black-and-white RAW converter with film-look
rendering. Fidelity goal: **works correctly and looks good** — NOT pixel-identical
to the original. Source goes on GitHub; no binary distribution is in scope.

## 1. Goals / non-goals

Goals:
- Same workflow and feature set as the original (see §7 UI).
- Same visual character: film profiles, tone, grain, halation, dodging/burning,
  spot removal, lighting masks.
- English UI, clean maintainable source.
- Headless processing core is separable from the UI (so a CLI / future Rust port
  is possible).

Non-goals (explicitly):
- Pixel-identical output to the original binary.
- Reproducing LibRaw's exact demosaic/color math in a different decoder.
- Binary installers for macOS/Windows/Linux (GitHub source only).

## 2. Language decision

**v1 in Python** (strongly recommended). The original's color science lives in
LibRaw via `rawpy`; to look right with minimal effort, reuse the same decoder.
Pin: Python 3.12, `rawpy==0.27.1`, `numpy`, `Pillow`, `piexif`, `exifread`,
Tkinter (stdlib, cross-platform).

**Rust is an allowed v2**, not v1:
- The film/tone/grain engine is pure float math and ports 1:1 to Rust
  (`image` + `imageproc`, or ndarray).
- RAW decode is the blocker: there is no rawpy equivalent. `rawloader` (dcraw-based)
  produces different demosaic/color than LibRaw, so output will diverge visually.
  A LibRaw FFI (`libraw-rs`) is the faithful path but adds real build cost.
- Recommendation: keep the Python core as the reference implementation, then port
  the engine functions (`build_*_lut`, `film_*`, `apply_*`, `sepia_rgb`, `process_linear`)
  to Rust one-for-one later. Do not block v1 on Rust.

## 3. Recovered architecture (ground truth)

The original is one Cython-compiled module `MONO_PC` with a class `MonoPC`.
Full symbol inventory: `function-inventory.txt`. Docstrings/literals:
`strings-inventory.txt`. Both are the authoritative references; this spec
summarizes them.

### 3.1 Module-level functions = the headless core (29)

I/O & metadata:
- `read_raw_info`, `read_raw_exif`, `read_shot_datetime`, `extract_embedded_thumb`
- `save_jpg_with_exif`, `save_tiff_with_exif`, `tiff_is_denoised`

Decode & spaces:
- `load_raw_linear` — rawpy decode to linear float (full resolution)
- `_orient_linear` — apply EXIF orientation (1..8) rotate/flip
- `downsample_block` — block-mean downsample to ~max_w for preview

Tone & film engine:
- `build_gamma_lut` — gamma curve LUT (sRGB presets + fine value, default 2.222)
- `build_tone_lut` — H&D characteristic curve LUT
- `film_curve`, `film_halation`, `film_grain`, `apply_grain`, `_film_hash`
- `sepia_rgb` — warm sepia tint
- `apply_clarity`, `edge_preserving_nr` — clarity + edge-preserving denoise
- `apply_hdr` — single-frame HDR (highlight lift)
- `apply_lighting` — simulated lighting mask (Rembrandt / low-key / side light…)
- `apply_spots`, `_spot_fill_v269`, `_bilinear_at` — spot removal
- `process_linear` — the master pipeline (raw → final) that chains the above
- `_make_scenery_base`, `make_filter_sample` — preset/filter sample rendering
- `main` — entry point

### 3.2 MonoPC class = UI + orchestration (75 methods)

Read from `function-inventory.txt` for the full list. Groups:

- Construction/style: `__init__`, `_apply_mac_style`, `_build_ui`, `_build_ui__tone_cell`,
  `_build_ui_2_slider_cell`, `_build_sidebar`, `_build_reco_buttons`, `_layout_reco`
- Folder/listing: `select_folder`, `list_raw`, `_scan_default_and_thumbs(_worker)`,
  `_poll_thumb`, `_build_thumb_strip`, `_clear_thumb_strip`, `_render_thumb_strip`,
  `_render_name_list`, `_on_thumb_click`, `_highlight_current_thumb`
- Load/decode in background: `_spawn_load`, `_load_worker`, `_poll_load`
- Preview: `_start_preview_job`, `_preview_worker`, `_poll_preview`,
  `_start_fullres_job`, `_fullres_worker`, `_poll_fullres`, `_show_preview`
- Coordinate transforms: `_proc_unrot_size`, `_proc_to_raw`, `_raw_to_proc`,
  `_canvas_to_raw`, `_raw_to_canvas`, `_view_crop_off`, `_event_to_full_image`
- Crop: `_apply_crop`, `_crop_pil`, `_crop_mask_full`, `_crop_mask_np`,
  `_draw_crop_overlay`, `_crop_release`
- Dodge/burn: `_db_ensure_mask`, `_db_radius`, `_db_to_view`, `_db_stamp`,
  `_db_press`, `_db_drag`, `_db_render`, `_apply_db_to_pil`
- Spots: `_spot_radius_in_proc`, `_view_spots`, `_spots_rotated`,
  `_apply_spots_to_view`, `_export_spots`, `_draw_spot_markers`
- Analysis/overlays: `_draw_histogram`, `_apply_clip_warn`, `_constrained_box`
- View: `_zoom_steps`, `_do_pan`, `_paste_view`, `_on_canvas_motion`
- Presets/filter: `apply_preset`, `_current_filter_idx`, `_on_gamma_preset`
- Conversion: `start_convert`, `_convert_worker`, `_convert_done`, `_finish_jpg`,
  `load_noise`, `denoise_folder`, `_apply_denoise`, `_sync_hdr_state`, `_sync_jpg_subs`

## 4. Recovered algorithm recipes (verified from docstrings)

These are the behavioral contracts. Implement exactly; do not invent alternatives.

- **H&D characteristic curve** (`build_tone_lut`): 45% linear + 55% smoothstep(S),
  then add 1.8% film-base fog. (S = the curve shape parameter.)
- **Silver grain** (`apply_grain`, `_film_hash`): deterministic integer-hash noise
  (no RNG; reproducible for preview and batch), quantization ±15 × grain/125.
  Double-layer: 55% fine grain + 45% crystal clumps (coarse layer at 3× scale,
  bilinear upscale).
- **Sepia** (`sepia_rgb`, "r79"): R×1.07, G×0.74, B×0.43.
- **Halation/bloom** (`film_halation`): bright-pixel mask → downscale to 1/8 →
  Gaussian blur → upscale → overlay (low-frequency, cheap).
- **Crop/clip warnings** (`_apply_clip_warn`): overexposed ≥250 → red,
  underexposed ≤5 → blue; no-op when disabled.
- **Histogram** (`_draw_histogram`): luminance histogram with 0–X zone ticks
  (Adams zones), V = middle gray.
- **Clarity** (`apply_clarity`): local contrast (mid-tone detail); **denoise**
  (`edge_preserving_nr`): edge-preserving (avoid blurring edges).
- **Lighting** (`apply_lighting`): grayscale mask (0..1) applied to g, presets
  include Rembrandt, low-key, side light; intensity slider; "off" disables.
- **Dodge/burn + spots**: float masks at proc-space resolution; positive =
  lighten, negative = darken; spots fill with surrounding (bilinear `_bilinear_at`,
  inpainting `_spot_fill_v269`); both applied at convert time.
- **Exposure/levels**: 曝光 (exposure), 白场/黑场 (white/black point), 阴影 (shadows),
  高光 (highlights), 对比 (contrast), 颗粒 (grain), 降噪 (denoise), 暗角 (vignette),
  天空渐蓝 (sky gradient darkening), 单张 HDR (single-frame HDR with 强度 intensity).
- **Gamma presets**: sRGB standard + fine value (default 2.222).
- **EXIF**: read via `exifread`, re-inject via `piexif` on JPG/TIFF save.

## 5. Film profile system (28 look presets)

The app exposes 28 black-and-white looks in a list (default 标准 Standard), plus a
"filter recommendation" bar. Recovered look names (partial): 标准 Standard,
高反差 High Contrast, 银盐 Silver Salt, 焦糖 Caramel, 铂金 Platinum, TriX, D100,
D400, Acro, Noir, 柔焦 Soft Focus, 黑柔 Black Mist. The exact per-profile parameter
sets (exposure/tone/grain/curve values) are **not yet extracted** — this is the
single biggest remaining unknown. The profile parameters are data in the compiled
.so, not in the docstrings; they must be recovered in P0.1-step-2 (see prompts)
by dumping the preset table or, failing that, matched by eye.

## 6. Data model (spaces)

- **raw space**: full-resolution linear float from `load_raw_linear`, unrotated.
- **proc space**: preview resolution, rotated/flipped (post-orientation).
- **view space**: what's visible in the crop (post-crop).
- Coordinate transforms between the three are explicit methods (see §3.2) and must
  be preserved 1:1 in name so the math stays auditable.
- **Masks**: float32, same shape as proc image. Dodge/burn = one signed mask;
  spots = a separate mask/list with (x, y, radius).
- **Thumbnails**: two view modes — thumbnail grid and filename list (Treeview).

## 7. UI spec (English)

One window, left control column + center preview + right analysis column, matching
the original layout.

Left column (top→bottom):
1. **Folder** — "Select Folder" button; right side shows thumbnail/filename toggle
   and photo count.
2. **B&W Look & Fine-tune (28)** — look list; checkboxes "Auto exposure/levels",
   "Sepia tint"; sliders: Exposure, White point, Black point, Shadows, Highlights,
   Contrast, Clarity, Grain, Denoise, Vignette, Sky gradient, plus "Single-frame HDR"
   toggle + Strength.
3. **Simulated Lighting** — Off + modes (Rembrandt, Low-key, Side light…), Strength.
4. **Gamma Curve** — preset (sRGB standard) + fine value.
5. **Dodge & Burn** — Off / Lighten / Darken / Clear / Apply; brush size, strength.
6. **Output Options** — checkboxes: 16-bit TIFF, 8-bit TIFF, JPG (with look),
   Sharpen (strength), White border (%); "Current photo only" checkbox;
   "Start RAW Conversion" button.
7. **Spot Removal** — enable/undo/clear/apply, radius, "Export TXT…" / "Load TXT…",
   "Batch denoise TIFFs in folder" button.

Bottom: **Filter recommendations** bar (10 one-click looks + "Next batch").

Center: prev/next, rotate CCW/CW, flip, crop (free / box), zoom −/fit/+, 1:1,
pan (space or middle-drag), "Fine preview".

Right: **EXIF** info; **Histogram** (Adams zones); **Image Analysis** numbers:
mean luminance, dark <20, bright >80, dead black ≤2, blown ≥98; **Tools**:
clip warnings (red over / blue under), color picker with coordinates.

English label mapping (authoritative, keep these exact):
标准→Standard, 高反差→High Contrast, 银盐→Silver, 焦糖→Caramel, 铂金→Platinum,
柔焦→Soft Focus, 黑柔→Black Mist, 自动曝光/色阶→Auto Levels, 棕调→Sepia,
曝光→Exposure, 白场→White Point, 黑场→Black Point, 阴影→Shadows, 高光→Highlights,
对比→Contrast, 清晰→Clarity, 颗粒→Grain, 降噪→Denoise, 暗角→Vignette,
天空渐蓝→Sky Gradient, 模拟布光→Simulated Lighting, 强度→Strength,
伽马曲线→Gamma Curve, 减淡加深→Dodge & Burn, 污点修复→Spot Removal,
仅当前照片→Current Photo Only, 开始 RAW 转换→Start Conversion,
滤镜推荐→Filter Presets, 上一张→Prev, 下一张→Next, 精细预览→Fine Preview,
裁切警告→Clip Warnings, 影象分析→Image Analysis, 拍摄信息→EXIF, 选择目录→Select Folder.

## 8. Acceptance criteria

Functional:
- Open a folder of RAW files; thumbnails and filename list both work.
- Decode and preview a RAW; zoom/pan/rotate/flip/crop work.
- Every tone/film/lighting control changes the preview and the export.
- 28 looks apply; recommendation bar applies the same look.
- Dodge/burn and spot removal visibly affect preview and final output.
- Batch export: with "Current photo only" off, all RAWs convert; on, only one.
- Export formats: 16-bit TIFF, 8-bit TIFF, JPG (with look name in filename),
  sharpen, white border. EXIF preserved.
- CLI entry (`python -m mono_headless ...`) runs the same pipeline with no GUI.

Visual (looks good):
- Film looks read as black-and-white film, grain is plausible, halation/bloom
  touches highlights, sepia is warm, vignette/sky gradient are smooth.
- No color cast in neutral B&W, no posterization in gradients, no broken edges
  from spot removal or denoise.

## 9. What remains to reverse-engineer (the open items)

1. The 28 profile parameter tables (biggest unknown) — see prompts step P0.1-2.
2. Exact values for H&D S-parameter, grain scale, halation radius, clarity radius,
   denoise strength defaults, vignette/sky-gradient falloff.
3. rawpy `postprocess()` options used (demosaic algo, output bps, no-auto-brightness…).
4. The lighting-mask geometry per preset.

Recover these by (a) reading the .so constants, (b) matching reference outputs by
eye (§10). Per the non-goal, "close enough visually" closes an item.

## 10. Reference corpus (for look-matching, not exact-match)

A small corpus: the Panasonic DC-S5 set `~/Documents/!panasonic/119_PANA/*.RW2`,
plus a few representative look presets. For each: save the original app's output
JPG/TIFF and a JSON of the settings. The harness compares the reimplementation's
output **perceptually** (side-by-side, not PSNR): structure, tone spread, grain
character, halation. See `reference/` and prompts P0.2.
