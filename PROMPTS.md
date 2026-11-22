# MONO-rebuild — step prompts for Qwen 3.8 (in Orca)

How to use: run each prompt as its own Orca session with working directory
`~/Documents/MONO-rebuild`. Feed the prompt verbatim. Check the deliverable file
exists and passes the acceptance check before running the next prompt.

Constraints that apply to every prompt (tell Qwen once, it forgets):
- You are Qwen 3.8 with a small context window. Read the referenced files in
  chunks; do not paste whole files back into your answer.
- Never delete or modify anything outside `~/Documents/MONO-rebuild/` except the
  read-only original app at `/Applications/MONO专业版.app` (read-only).
- Every deliverable is a file under this project dir; print its path when done.
- If a step is impossible with the data present, write what is missing to
  `BLOCKERS.md` and stop — do not invent values.

---

## P0.1-1 — Function contract table

Context files (read them):
- `function-inventory.txt` (29 module functions + 75 MonoPC methods)
- `strings-inventory.txt` (91 recovered Chinese docstrings/literals)
- `spec.md` (already-written spec; do not rewrite it)

Task:
Produce `spec/functions.md` — a contract table covering every entry in
`function-inventory.txt`. For each function/method: `name | purpose | inputs ->
outputs | backing evidence (which docstring/line from strings-inventory) |
spec section`. For entries with no docstring evidence, write "inferred from name"
and keep the row short.

The docstrings are in Chinese; translate their meaning into English, do not paste
the Chinese. Group the table by the spec's §3.1 (module core) and §3.2 (UI/orch).

Deliverable: `spec/functions.md`
Acceptance check: the file contains one row for every name in
`function-inventory.txt`; a cheap `grep -c` cross-check against the inventory
should show zero missing names. Print the count of covered names.

---

## P0.1-2 — Recover the film-profile parameters & numeric constants from the .so

This is the highest-value, highest-uncertainty step. It is exploratory: partial
results are acceptable, but every number must carry a confidence tag.

Inputs:
- Original compiled module (READ-ONLY):
  `/Applications/MONO专业版.app/Contents/Resources/MONO_PC.cpython-312-darwin.so`
  (it is a symlink; the real file is under `Contents/Frameworks/`).
- The look-name literals to anchor on (UTF-8): 标准, 高反差, 银盐, 焦糖, 铂金,
  柔焦, 黑柔, plus ASCII: TriX, D100, D400, Acro, Noir.

Task (use Python 3, no extra packages beyond stdlib + numpy if available):
1. Dump the Cython string table: scan the file for the look-name byte sequences,
   print surrounding bytes (context ±160) so the per-profile parameter block can
   be located.
2. Around each profile anchor, scan for float32/float64 constants using
   `struct.unpack` on 4/8-byte aligned windows; collect plausible values in the
   ranges: exposure (-2..+2), contrast (0.5..2), grain (0..100), curve S (0..1),
   tone points (0..1), radius (0..64), strength (0..1).
3. Cross-reference with the recipes in `spec.md` §4 and list candidate constants
   for: H&D curve S, grain scale, halation radius, clarity radius, denoise strength,
   vignette/sky falloff.

Output `spec/constants.md` with a table: `profile/param | candidate value(s) |
how found (offset/context) | confidence (high/medium/low)`. Explicitly separate
"recovered" from "guessed".

Deliverable: `spec/constants.md`
Acceptance check: file exists and every row has a confidence tag; no value is
presented as fact without an offset. If the profiles are data tables, say so and
dump them as JSON into `spec/profiles.json` instead.

---

## P0.1-3 — Headless skeleton (bridge to implementation)

Context: `spec.md` §3.1 and §4, `spec/functions.md`.

Task:
Create `mono_headless/` with a Python package that has a stub function for each of
the 29 module-level functions from the inventory, in the exact same order of the
pipeline, wired together in `process_linear`. Stubs raise `NotImplementedError`
except the pure-math ones you can already implement from `spec.md` §4
(`build_gamma_lut`, `build_tone_lut`, `film_curve`, `sepia_rgb`, `_film_hash`,
`apply_grain`, `film_halation`, `apply_clarity`). Add a `mono_headless/pipeline.py`
docstring describing the call order (decode -> orient -> downsample -> tone ->
film -> lighting -> dodge/burn -> spots -> export).

Do NOT write the Tkinter UI yet.

Deliverable: `mono_headless/` (package importable as `mono_headless`)
Acceptance check: `python -c "import mono_headless"` succeeds; `mono_headless` has
one symbol per module function; `process_linear` exists.

---

## P0.2-1 — Build the reference corpus (no GUI driving needed)

The original app already produced outputs for most RAWs; reuse them as references.

Inputs: `~/Documents/!panasonic/119_PANA/` — contains `*.RW2`, plus original-app
outputs `*_Acro.jpg`, `*_黑柔.jpg`, `*_银盐.jpg`, `*_柔焦.jpg`, and neutral
`*.tiff`.

Task:
Produce `reference/corpus.json` mapping every `*_<look>.jpg` to its base RAW name,
the look name, and a settings record. For the look, record what is known; for the
other sliders record `{"value": "default", "confidence": "unknown"}` — do not
guess. Also write `reference/README.md` listing which (RAW, look) pairs are
covered and which looks are missing references.

Deliverable: `reference/corpus.json` + `reference/README.md`
Acceptance check: `corpus.json` is valid JSON, every entry's `raw` file exists on
disk, and the total count matches the number of `*_<look>.jpg` files found.

---

## P0.2-2 — A/B comparison harness (the definition of done)

Context: `spec.md` §10, `reference/corpus.json`.

Task:
Write `tests/a_b_harness.py`. Given `--reference <img> --candidate <img> --out <dir>`,
it must produce:
1. `side-by-side.png` (reference | candidate, same scale, labels).
2. `report.txt` with: luminance mean/std for both, a coarse zone histogram
   (10 bins) for both, a numpy structural-similarity (SSIM) value, and a plain
   verdict line: `look-match: strong | moderate | weak | fail` using the SSIM and
   histogram distance.

Use only stdlib + numpy + Pillow. No machine-learning packages.

Deliverable: `tests/a_b_harness.py`
Acceptance check: run it on two known-different images and confirm it prints a
report and writes both output files; then run it on a reference against itself
and confirm `strong` / SSIM ≈ 1.

---

## P0.2-3 — Smoke: decode one RAW and match one reference (bridge to P1)

This is the first real end-to-end check and validates the decoder choice.

Context: `spec.md` §2, `reference/corpus.json`.

Task:
Write `tools/smoke_decode.py` that:
1. Decodes one `.RW2` from the corpus with `rawpy` (pin `rawpy==0.27.1`,
   `numpy`, `Pillow`; install into a local venv if needed).
2. Runs the currently-implemented headless functions (`build_gamma_lut`,
   `build_tone_lut`, `film_curve`) to produce a neutral B&W JPG.
3. Invokes `tests/a_b_harness.py` against the matching `*_Acro.jpg` reference
   and prints the verdict.

Do not tune to "match" yet — the point is to confirm decode + harness run end to
end. Report the SSIM and verdict, and write any setup notes to `tools/SETUP.md`
(exact pip commands, Python version).

Deliverable: `tools/smoke_decode.py` + `tools/SETUP.md`
Acceptance check: the script runs without error, prints a verdict line, and
writes the harness outputs.

---

## What comes after (P1 onwards, not yet prompted)

Do not start these until P0 is accepted:
- P1.1 rawpy decode/color parity · P1.2 tone controls · P1.3 film engine (28 looks)
  · P1.4 lighting · P1.5 dodge/burn+spots · P1.6 crop/rotate/EXIF · P1.7 export.
- P2 Tkinter UI per `spec.md` §7.
- P3 iterate with the harness until `look-match: strong` on the corpus.

The prompts for those will be cut once `spec/functions.md` and
`spec/constants.md` are produced, because they depend on what P0.1-2 recovers.

---

# Phase P1 (cut 2026-11-22 06:00, after P0 accepted)

Profile data is no longer unknown: `spec/profiles.json` + `spec/profiles.md` hold all 29
looks with their 8 tone parameters, denoise value and the single `film` special case.
Parameter order is `TONE_NAMES`: exposure, black_point, white_point, contrast, shadows,
highlights, vignette, grain. Do not re-derive it, read it.

## P1.1 — Tone engine to spec

Implement in `mono_headless/` the full tone path for a look, driven by `spec/profiles.json`:
decode (`load_raw_linear`) → `_orient_linear` → `downsample_block` (preview) → `build_gamma_lut`
→ `build_tone_lut` → per-look tone params (`exposure, black_point, white_point, contrast,
shadows, highlights, vignette, grain`) → `apply_clarity` → `edge_preserving_nr` (value =
look's `denoise`).
Ranges: every tone slider is -100..100 on screen, except grain 0..100; internal math is 0..1
float. Pick ONE internal convention, document it at the top of `mono_headless/core.py`.
Deliverable: `mono_headless/core.py` implemented for the 28 non-film looks + `tests/test_tone.py`
(a tiny numeric test: ramp in → monotonic ramp out, no clipping of mid-greys).
Acceptance: `tests/test_tone.py` passes and `python -m mono_headless.cli --look Acro <raw> <out.jpg>`
writes an image whose mean luminance is within ±12 of the reference `*_Acro.jpg`.

## P1.2 — Film path (银盐) + grain + halation + sepia

Implement the `special="film"` path used by 银盐: `film_curve`, `film_grain` (double-layer,
deterministic hash, 55% fine + 45% clumps), `film_halation` (bright mask → 1/8 → blur →
upscale overlay), plus `apply_grain` for the plain looks and `sepia_rgb` (r79 matrix).
Deliverable: those functions implemented + `tests/test_film.py` (grain is deterministic:
same input twice → identical output; halation only touches pixels above the bright threshold).
Acceptance: tests pass; `tests/a_b_harness.py` on 银盐 vs the reference `*_银盐.jpg` reports at
least `look-match: moderate`.

## P1.3 — Harness sweep over three looks

Run the A/B harness for Acro, High Contrast and 银盐 on 3 different RAW files each.
Deliverable: `out/p1/sweep.md` — a table of SSIM + verdict per (file, look) + one sentence on
what still differs structurally.
Acceptance: 9 rows, no `fail` verdicts. If a look stays `weak`, log the numeric cause in
BLOCKERS.md instead of silently tuning thresholds.

## P1.4 — Lighting modes

Implement `apply_lighting` for the 8 recovered modes (Off, Direct Flash, Left, Right,
Rembrandt, Butterfly, Rim, Under) with a 0..100 strength; mask geometry may be eyeballed.
Deliverable: implemented + `out/p1/lighting.png` contact sheet (one tile per mode).
Acceptance: 8 visually distinct tiles, none identical to Off.

Stop after P1.4 and update PROGRESS.md. Do not start the Tkinter UI (P2) without the owner.
