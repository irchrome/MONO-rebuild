# Recovered constants & profile parameters (P0.1-2)

Source: READ-ONLY `/Applications/MONO专业版.app/Contents/Frameworks/MONO_PC.cpython-312-darwin.so`
(Mach-O arm64, Cython 3.3.0, Python 3.12.10). Working dumps: `tools/work/*.txt`.

Two evidence classes:
- **POOL** = offset in the Cython double-literal pool (0x1AE ... ≈ file 1761600–1762240). A value
  present here is a float literal that actually exists in the compiled code (dedup'd pool). High.
- **LOG** = offset of the Chinese changelog/docstring string that names the value. The number is
  stated by the author's own comment. High for semantics, the exact float may be a *different*
  literal in the pool — tagged accordingly.

`confidence` = how sure we are the *number* is the real one used.

## 1. Algorithm constants (recovered — every value has an offset)

| param | candidate value(s) | how found (offset / context) | confidence |
|---|---|---|---|
| H&D curve linear mix | 0.45 | POOL 1761944; LOG "45% linear" 1764?/H&D docstring | high |
| H&D smoothstep mix | 0.55 | POOL 1761968; LOG "55% smoothstep(S)" | high |
| film-base fog | 0.018 (=1.8%) | POOL 1762144; complement 0.982 POOL 1762152; LOG "1.8% 片基灰雾" | high |
| H&D S (shape) | not a pool constant | S is a per-profile argument, no fixed literal — see §3 | low (unknown) |
| grain quantization | ±15 | POOL 15.0 @1762080; LOG "±15 量化" | high |
| grain divisor (/125) | 0.008 (=1/125) | POOL 0.008 @1762136; LOG "× grain/125" | high |
| grain double-layer fine | 0.55 (55%) | POOL 0.55 @1761968; LOG "55% 细颗粒" | high |
| grain double-layer coarse | 0.45 (45%) | POOL 0.45 @1761944; LOG "45% 晶体团聚" | high |
| grain coarse scale | 3.0 (3×) | POOL 3.0 @1761800; LOG "3x 尺度双线性放大" | high |
| sepia r79 R | 1.07 | LOG "R*1.07" (pool literal not uniquely isolated) | high |
| sepia r79 G | 0.74 | LOG "G*0.74" | high |
| sepia r79 B | 0.43 | LOG "B*0.43" | high |
| halation downscale | 0.125 (=1/8) | POOL f32 0.125 (several); LOG "降到 1/8 尺度" | high |
| clarity radius | short-side / 50 | POOL 50.0 @1762104; LOG "半径随画幅缩放（短边 1/50）" | high |
| clarity downsample | 4.0 (4×) | POOL 4.0 @1761816; LOG "4x 降采样做大半径" | high |
| auto levels black/white | 0.5% .. 99.5% percentile | POOL 0.5 @1761664, 99.5 @1762128; LOG "0.5%~99.5% 百分位" | high |
| clip-warn over | ≥250 (uint8) | LOG "过曝(≥250)染红"; POOL 255/256 present | high |
| clip-warn under | ≤5 (uint8) | LOG "欠曝(≤5)染蓝" | high |
| gamma presets | 1.0 / 1.5 / 1.8 / 2.2 / 2.4 / 2.8 | POOL: 1.0@1761704, 1.5@1761728, 1.8@1761744, 2.2@1761768, 2.4@1761776, 2.8@1761792 | high |
| gamma fine default | 2.222 | POOL 2.222 @1762208 | high |
| gamma slider range | 1.0 .. 3.5 | POOL 1.0/3.5 @1761808; LOG "主伽马 1.0~3.5" | high |
| knee-slope range | 0 .. 10 (hidden slider) | POOL 10.0 @1762072; LOG "膝点斜率 0~10" | medium (removed from UI V2.50) |
| lighting contrast boost | ×1.6 (≈+60%) | POOL 1.6 @1761736; LOG "明暗反差增强约 60%" | high |
| lighting modes (8) | Off/直闪/左侧光/右侧光/伦勃朗/蝴蝶光/轮廓光/底光 | LOG V2.42 @1692?; geometry not recovered | high (names) / none (geometry) |
| spot radius default | 8 (range 1..50, low-res px) | LOG V2.60 "默认半径 8，可调 1~50" | high |
| spot radius proc scale | ×rs (≈4 at full res: 8→32) | LOG V2.83 | high |
| spot fill ring (V2.69 fb) | 1.15r → 2.7r | POOL 1.15@1762048, 2.7@1761784; LOG V2.69 | high |
| spot hard core / feather | 0.85r core, feather→1.9r | POOL 0.85@1762016, 1.9 (f32); LOG V2.69 | high |
| spot grain inject | 0.25 (25% of surround std) | POOL 0.25@1761904; LOG V2.69/V2.68 "40%幅度" V2.68 | medium (V2.72 uses donor) |
| donor ring | r+1.5, 32 angular samples | POOL 1.5@1761728; LOG V2.72 | high |
| donor annulus search | [2.2r, 5r], step ≤4px | POOL 2.2@1761768 (2.2r); "5r" only in LOG V2.72 (no pool double for 5.0 — coded as int) | high (2.2) / medium (5.0) |
| Poisson Jacobi iters | max(80, 2r) | LOG V2.72 (80 = POOL? 80 not isolated) | high |
| denoise (edge-preserving) | 3×3 trimmed-mean + soft gate + dark weighting; 512-row chunks | LOG V0.34 docstring @funcs_doc | high (recipe) / medium (gate const) |
| single HDR range | amount 0..100, gamma-domain | LOG V2.59 | high |
| preview low-res width | ~1600 px | POOL 2000@1762240? LOG "max_w=1600","~1600px" | high |
| full-res settle delay | 800 ms | POOL 0.8 @1761680/1762000; LOG "延迟 800ms" | high |
| full-res timing | ~3 s @6000×4000 | LOG V2.65 | medium (perf, not a constant) |
| white border default | 2% (range 1..10%) | POOL 0.02 @1761840; LOG V2.59/V2.53 | high |
| sky gradient | top-darken, power curve | LOG V2.52/V2.54 | high (behavior) / none (power) |
| max zoom | 300% (3.0) | POOL 3.0; LOG V2.59 "最大 300%" | high |
| real 100% basis | _v_zoom=1.0 ⇒ scale=rs | LOG V2.64/V2.66 | high |
| denoised marker | TIFF tag270 "MONO-DENOISED"; skip denoised_ prefix | LOG V2.77 | high |
| wheel delta | Win ±120 / macOS ±1 | POOL 120.0@1762184; LOG V2.41 | high |
| canvas aspect | 4:3 (ratio 1.333) | LOG V2.45 | high |

## 2. Film-profile system — structural facts (recovered from changelog)

| fact | value | how found | confidence |
|---|---|---|---|
| total looks | 29 = 1 hidden (极速 Turbo) + 28 visible | LOG V2.74 "现共 29 款（极速 + 28 款可见）" | high |
| profile format | 8-int param row + separate `nr` (denoise) + `special` flag | CONFIRMED via introspection: MONO_PC.FILTER_PRESETS/FILTER_NR/FILTER_SPECIAL, all len 29 | high |
| velvet params | [-2,12,2,16,-10,12,0,14] | introspection == LOG V2.74 @1692797 literal (byte-for-byte) | high (verified) |
| velvet↔D100 distance | 7.9 (V2.73 dup) → ≥22 after redo | LOG V2.74 | medium |
| Noir grain | 20 | LOG V2.74 "颗粒 20 vs 55" | high |
| 森山 (Moriyama) grain | 55 | LOG V2.74 | high |
| Noir↔森山 distance | 35.9 | LOG V2.74 | medium |
| sepia linkage | decoupled V2.73 (independent checkbox) | LOG V2.73 | high |
| categories | 5 (通用基础/胶片模拟/柔调高光/强反差艺术/人像), 4–7 each | LOG V2.51 | high |
| look names seen | 极速,标准,高反差,银盐,水云,铂金,人像,白柔,奶润,暗人像, TriX, D100, Acro, Noir, 森山, 莱卡, 丝绒, 版画, 建筑(,红外 removed V2.74) | string scan of .so cstrings | high (names) |
| removed/added | 红外 removed (V2.74); 棕调 removed→铂金 (V2.73); 水云 added V2.20; 人像/白柔/奶润/暗人像 added V2.31 | LOG | high |

## 3. Recovered by introspection 2026-11-22 (owner-approved, import-only)

Method: system Python 3.12.12 imports the .so directly (ABI match) with a stub
`_tkinter` so module init finishes without GUI (tools/stub_tk/, .venv312/,
tools/dump_profiles.py). Module-level tables found: FILTER_NAMES/PRESETS/NR/SPECIAL
(29 each), GAMMA_PRESETS, LIGHTING_NAMES, TONE_NAMES/RANGE, RAW_EXTENSIONS.

Full data: **spec/profiles.json** (the former blocker). Field order = TONE_NAMES:
[exposure, black_point, white_point, contrast, shadows, highlights, vignette, grain],
plus `nr` (0..100 edge-preserving denoise) and `special` (only 银盐='film' →
H&D/halation chain active). All ints on the TONE_RANGE scales (±100, grain 0..100).
Notable: 极速 = zero preset + nr=0 (fast, no NR); 标准 = zero + nr=22 — matches
the V2.74 audit note. GAMMA_PRESETS now known WITH knee slope: sRGB(2.222, 4.5),
pure gammas slope 0; LIGHTING_NAMES = off/directFlash/left/right/Rembrandt/
butterfly/rim/uplight. Cross-verified: 丝绒 literal == V2.74 changelog;
Noir/森山 grain 20/55 == audit note.

Still not recovered: numeric lighting-mask geometry (names only), sky-gradient
power, H&D S constant used when special='film'.

## 4. History: the profile blocker (resolved)

Originally (P0.1-2) the per-look table was flagged as a blocker: it is NOT a
contiguous int/float data array in the binary (int8 + double step-8 scan over
the whole 1.9 MB found no coherent 29-row table). Cython builds the look list
at module-init via code. RESOLVED 2026-11-22 by import-only introspection (§3)
— owner approved; the bundled "Python" is a dylib, so system Python 3.12.12
(ABI-matched) imports the .so with a stub `_tkinter`. profiles.json now written.
