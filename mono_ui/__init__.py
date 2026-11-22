"""mono_ui — Tkinter front-end for the MONO reimplementation (P2, spec §7).

The conversion logic lives in ``mono_ui.model`` (importable without tkinter);
``mono_ui.app`` is the Tk view that drives it. Launch with ``python -m mono_ui``.
"""
from . import model

__all__ = ["model", "main"]


def main():
    from .app import main as _main
    _main()
