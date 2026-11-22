# Setup (updated for macOS 26.5 + Tk 9.0)

- macOS (arm64, tested on macOS 26.5): Apple's system Python 3.9.6 ships Tcl/Tk
  8.5.9 which is deprecated and hangs when mapping a visible Tk window.
  Use Python 3.11+ with Tcl/Tk 9.0 (e.g. `uv` CPython 3.11.15) for `.venv`.
- Commands, run from `~/Documents/MONO-rebuild`:

```sh
uv venv --python ~/.local/bin/python3.11 --seed .venv
uv pip install --python .venv/bin/python rawpy==0.27.1 numpy pillow
./.venv/bin/python tools/smoke_decode.py
./.venv/bin/python -m mono_ui
```

- Pinned versions actually installed: rawpy 0.27.1, numpy 2.4.6, Pillow 13.0.0
  (venv Python 3.11.15, Tcl/Tk 9.0.3).
- Note: `.venv312` (Homebrew python@3.12) has no `_tkinter` and is only used by
  `tools/dump_profiles.py` for `.so` introspection with `tools/stub_tk`.
