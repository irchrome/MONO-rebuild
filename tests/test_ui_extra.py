"""Verification for extra spec §7 UI controls (HDR, Crop, Zoom/Pan, List/Grid, Spots TXT, Batch Denoise)."""
import os
import sys
import tempfile
import time
import numpy as np
from PIL import Image
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from mono_ui import app as A
from mono_ui import model as M

FOLDER = os.path.expanduser("~/Documents/!panasonic/119_PANA")


def pump(app, cond=None, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if cond is not None and cond():
            return True
        time.sleep(0.02)
    return cond() if cond is not None else True


def main():
    assert os.path.isdir(FOLDER), f"corpus missing: {FOLDER}"
    app = A.MonoApp()
    app.withdraw()
    try:
        app.load_folder(FOLDER)
        assert pump(app, lambda: app._last_gray is not None and not app._busy), "initial preview failed"
        base_shape = app._last_gray.shape
        base_mean = M.analysis(app._last_gray)["mean"]

        # 1. Single-frame HDR
        app._hdr_var.set(True)
        app._sync_hdr()
        pump(app, lambda: not app._busy)
        pump(app, timeout=0.3)
        hdr_mean = M.analysis(app._last_gray)["mean"]
        assert abs(hdr_mean - base_mean) > 1.0, f"HDR did not change preview ({base_mean:.2f} -> {hdr_mean:.2f})"
        app._hdr_var.set(False)
        app._sync_hdr()
        pump(app, lambda: not app._busy)

        # 2. Crop ratio + free crop_box + Reset Crop
        app._crop_var.set("1:1")
        app._sync_crop_ratio()
        pump(app, lambda: not app._busy)
        pump(app, timeout=0.3)
        sq = app._last_gray.shape
        assert abs(sq[0] - sq[1]) <= 2, f"1:1 crop failed: {sq}"

        app._crop_var.set("Free"); app._sync_crop_ratio()
        app.model.settings.crop_box = (0.2, 0.2, 0.4, 0.4)
        app._schedule_preview()
        pump(app, lambda: not app._busy)
        pump(app, timeout=0.3)
        assert app._last_gray.shape[0] < sq[0], "crop_box did not shrink image"

        app._reset_crop()
        pump(app, lambda: not app._busy)
        pump(app, timeout=0.3)
        assert app._last_gray.shape == base_shape, f"Reset Crop failed: {app._last_gray.shape} vs {base_shape}"

        # 3. Zoom +/- and Pan
        app._zoom_step(1.25)
        app.update()
        assert "%" in app.status_lbl.cget("text"), app.status_lbl.cget("text")
        bx0 = app._draw_box
        app._pan_start(type("E", (), {"x": 100, "y": 100})())
        app._pan_drag(type("E", (), {"x": 140, "y": 120})())
        app._pan_end(None)
        app.update()
        assert app._draw_box[0] == bx0[0] + 40 and app._draw_box[1] == bx0[1] + 20, "Pan did not move image"
        app._fit()
        app.update()
        assert app._pan_x == 0.0 and "|  Fit  " in app.status_lbl.cget("text")

        # 4. List/Grid browser cycle
        app._cycle_browser()
        assert app._browse_mode == "list" and hasattr(app, "_file_lb")
        app._cycle_browser()
        assert app._browse_mode == "grid" and len(app._thumb_refs) > 0
        app._cycle_browser()
        assert app._browse_mode == "off"

        # 5. Spot TXT export/load + undo
        with tempfile.TemporaryDirectory() as td:
            txt_p = os.path.join(td, "spots.txt")
            app.model.settings.spots = [{"x": 0.25, "y": 0.5, "r": 0.03}, {"x": 0.75, "y": 0.5, "r": 0.02}]
            M.export_spots_txt(app.model.settings.spots, txt_p)
            loaded = M.load_spots_txt(txt_p)
            assert len(loaded) == 2 and abs(loaded[0]["x"] - 0.25) < 1e-4
            app._undo_spot()
            assert len(app.model.settings.spots) == 1

            # 6. Batch denoise TIFFs (and skip already denoised)
            tif_p = os.path.join(td, "sample.tif")
            arr = (np.random.default_rng(0).random((64, 64)) * 255).astype(np.uint8)
            Image.fromarray(arr, mode="L").save(tif_p)
            r1 = M.batch_denoise_tiffs(td, strength=25)
            r2 = M.batch_denoise_tiffs(td, strength=25)
            assert r1["processed"] == 1 and r1["skipped"] == 0, r1
            assert r2["processed"] == 0 and r2["skipped"] == 1, r2
            assert M.tiff_is_denoised(tif_p) is True

        print("== EXTRA UI CONTROLS TEST: ALL PASS ==")
    finally:
        app.destroy()


if __name__ == "__main__":
    main()
