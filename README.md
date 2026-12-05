![MONO — Clean-room B&W & IR RAW Processor](assets/social-preview.png)

# MONO-rebuild

**Clean-room black-and-white & infrared RAW processor with a Tkinter desktop UI and headless Python CLI.**

> **Status (`v1.0.0` release baseline):** Feature-complete standalone release for macOS, Linux, and Windows. `MONO-rebuild` is now in maintenance mode while active monochrome & IR development continues in LightCraft IR.

---

## Features

- **29 B&W Film Looks + 7 IR-Mono Recipes**
  - All 29 classic monochrome profiles (`Standard`, `Acro`, `High Contrast`, `Silver`, `TriX`, `Noir`, `Platinum`, `Soft Focus`, `Black Mist`, `Velvet`, etc.) plus **7 synced infrared monochrome channel-mixer presets** (`IR Mono Red Channel`, `IR Mono Swap BW`, `IR Mono Green/Blue/Yellow/Orange/IR Filter`).
  - IR channel mixes can be applied standalone or composed with any B&W film look.
- **Monochrome Sensor CFA Phase Equalization & Impulse Healing**
  - Direct-CFA grayscale RAW decode (`rawpy` / LibRaw) with **adaptive 2×2 sub-phase flat-field equalization** (`equalize_cfa_phases`) to remove spatially-varying microlens/aperture checkerboard (`maze`) on monochrome-converted sensors.
  - Post-metering **3×3 8-neighbor isolated hot/dead pixel impulse filter** (`fix_hot_dead_pixels`), toggleable in the UI (`Mono Phase Equalize`).
- **Darkroom & Film Pipeline**
  - Exact `dcraw` piecewise sRGB gamma + 6 additional gamma presets (`1.0`..`2.8`).
  - H&D characteristic curve with `1.8%` film-base fog (`0.018 + 0.982 * curve`), local `1/8`-scale highlight halation with bilinear upscale, and deterministic hash-based 2-layer silver grain (no RNG, identical between preview and export).
  - V2.10 edge-preserving denoise, local clarity, 8 simulated lighting modes (`Direct Flash`, `Left`, `Right`, `Rembrandt`, `Butterfly`, `Rim`, `Under`), sky gradient darkening, single-frame HDR, and warm sepia tint.
- **Interactive Desktop Tools & Export**
  - Dodge & burn gaussian brush, spot removal with TXT import/export and batch TIFF denoising (`MONO-DENOISED` tag guard), free/aspect crop, zoom (`Fit` / `1:1` / up to `400%`) & pan, Adams Zone System (`0`–`X`) histogram, EXIF panel, clip warnings, and pixel picker.
  - Batch or single-photo export to **16-bit TIFF**, **8-bit TIFF**, and **JPG** (with optional sharpening & white border).

---

## Downloads (Standalone Releases)

Prebuilt binaries for **macOS**, **Linux**, and **Windows** are published on [GitHub Releases](https://github.com/irchrome/MONO-rebuild/releases):

| Platform | Archive | Launch |
|---|---|---|
| **macOS (Apple Silicon `arm64`)** | `MONO-v1.0.0-macos-arm64.zip` | Unzip and open `MONO.app` *(ad-hoc signed: if Gatekeeper warns, run `xattr -cr MONO.app`)* |
| **Linux (`x64`)** | `MONO-v1.0.0-linux-x64.tar.gz` | Extract (`tar -xzf MONO-*.tar.gz`) and run `./MONO/MONO` |
| **Windows (`x64`)** | `MONO-v1.0.0-windows-x64.zip` | Extract and run `MONO\MONO.exe` |

Checksums are provided in `SHA256SUMS.txt` on each release.

---

## Run from Source

Requires **Python >= 3.11** with Tkinter (`python3-tk` on Debian/Ubuntu):

```bash
git clone https://github.com/irchrome/MONO-rebuild.git
cd MONO-rebuild
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
```

### Desktop GUI

```bash
python -m mono_ui [optional_raw_folder]
```

### Headless CLI

```bash
# List all 29 B&W looks and 7 IR-mono recipes
python -m mono_headless.cli --list-looks

# Convert a single RAW with a B&W look
python -m mono_headless.cli --look Acro photo.RW2 out.jpg

# Convert an IR RAW with an IR channel-mixer recipe (+ optional film look)
python -m mono_headless.cli --look Silver --ir-recipe core-mono-red photo.RAF out_ir.jpg

# Batch convert a folder
python -m mono_headless.cli --look Noir --dir ./raws --out-dir ./out
```

---

## Build Standalone Packages & Run Tests

```bash
# Run unit & headless UI test suite
pip install pytest
pytest tests/test_film.py tests/test_tone.py tests/test_ir_recipes.py tests/test_calibration.py tests/test_mono_equalize.py -v

# Build standalone bundle + release archive for the current OS
pip install pyinstaller
python tools/build_app.py --version v1.0.0
```

GitHub Actions (`.github/workflows/release.yml`) automatically runs the test suite and builds all three platform archives whenever a `v*` tag is pushed.

---

## Repository Layout

- [`mono_headless/`](mono_headless/) — Pure-NumPy/rawpy/Pillow processing engine (`look.py`, `core.py`, `pipeline.py`, `cli.py`).
- [`mono_ui/`](mono_ui/) — Tkinter desktop application (`app.py`, `model.py`, `launcher.py`).
- [`spec/`](spec/) — Recovered profile table (`profiles.json`), function contracts, and calibrated constants.
- [`ir_recipes/`](ir_recipes/) — Synced monochrome IR recipes (`mono_ir_recipes.json`) and sample metadata.
- [`tools/`](tools/) — Cross-platform PyInstaller bundler (`build_app.py`), calibration, and corpus utilities.
- [`tests/`](tests/) — Tone, film, IR-recipe, calibration, CFA phase-equalization, and UI acceptance tests.

---

## Continue Development on a New Machine

To resume work on `MONO-rebuild` on a new macOS, Linux, or Windows workstation, clone the repository and paste the prompt below into your AI coding agent:

### Copy-paste prompt for an AI coding agent

````markdown
You are working in `MONO-rebuild` (`https://github.com/irchrome/MONO-rebuild.git`), a clean-room B&W and infrared RAW processor with a Tkinter desktop UI (`mono_ui/`) and headless Python engine/CLI (`mono_headless/`).

### 1. Environment setup & baseline check
1. Clone `https://github.com/irchrome/MONO-rebuild.git` (branch `main`, release baseline `v1.0.0`) and `cd MONO-rebuild`.
2. Create a Python `>= 3.11` virtual environment and install dependencies:
   - `pip install -e . pytest pyinstaller`
   - On Debian/Ubuntu, also ensure Tkinter & Xvfb are installed: `sudo apt-get install -y python3-tk xvfb`
3. Read `spec.md`, `PROGRESS.md`, `BLOCKERS.md`, `AGENTS.md`, and `mono_headless/pipeline.py` to understand the architecture, calibrated parameters, and history.
4. Run the baseline verification before editing anything:
   - `pytest tests/test_film.py tests/test_tone.py tests/test_ir_recipes.py tests/test_calibration.py tests/test_mono_equalize.py -v`
   - `python -m mono_headless.cli --list-looks` (confirm 29 B&W looks + 7 IR-mono recipes are listed).

### 2. Project invariants (do not break)
- **Clean-room & separation of concerns:** `mono_headless/` must stay pure NumPy / `rawpy` / Pillow with zero Tkinter imports; UI state/render logic in `mono_ui/model.py` must also stay Tkinter-free.
- **SSOT contract with `ir-profiles-hub`:** Never edit `ir_recipes/mono_ir_recipes.json` or `ir_recipes/mono_ir_samples.json` by hand — they are generated from `ir-profiles-hub` (`ir_hub.py sync mono-rebuild`) and tracked by `ir-hub.lock.json`.
- **Look & UI compatibility:** Keep `len([k for k in load_profiles() if k.isdigit()]) == 29` and keep the left-column combobox order in `mono_ui/app.py` (`[0]=Lighting`, `[1]=Gamma`, `[2]=IR Channel Mix`).
- **Repository hygiene:** Never commit RAW files, secrets, or local machine paths.

### 3. Current status, open backlog & releasing
- Release `v1.0.0` is the standalone baseline (29 B&W looks, 7 IR-mono recipes, adaptive 2×2 CFA phase equalization `equalize_cfa_phases`, post-metering `fix_hot_dead_pixels`, and cross-platform PyInstaller bundles). Active monochrome & IR feature development continues in `lightcraft-ir`, while `MONO-rebuild` is in maintenance mode.
- Remaining open item in GitHub Issues: **#2** (`Black Mist` P3 tone-range calibration — investigate a clean-room tone-range / soft-focus bloom step without relaxing `tests/a_b_harness.py` thresholds).
- To publish a new release after changes: bump `version` in `pyproject.toml`, commit & push `main`, then push an annotated tag `vX.Y.Z` to trigger `.github/workflows/release.yml` (runs tests under Xvfb and builds macOS `arm64`, Linux `x64`, and Windows `x64` GitHub Release archives + `SHA256SUMS.txt`).
````

