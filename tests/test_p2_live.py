"""Live visible-window GUI test for mono_ui (no withdraw()).

Exercises the real mapped Tk window, real ``after(60, _poll)`` timer loop,
real button ``.invoke()``, combobox ``<<ComboboxSelected>>``, and synthetic
canvas mouse events (``<Button-1>``, ``<B1-Motion>``, ``<Motion>``).

Run: .venv/bin/python tests/test_p2_live.py
"""
import os
import sys
import time
import tkinter as tk
from tkinter import filedialog, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from mono_ui import app as A
from mono_ui import model as M

FOLDER = os.path.expanduser("~/Documents/!panasonic/119_PANA")
OUT = os.path.join(ROOT, "out", "p2_live")


def pump_real(app, cond=None, timeout=5.0):
    """Run real Tk event loop (including after() timers) until cond() or timeout."""
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if cond is not None and cond():
            return True
        time.sleep(0.02)
    return cond() if cond is not None else True


def find_widget(root, cls, text=None):
    for ch in root.winfo_children():
        if isinstance(ch, cls):
            if text is None or str(ch.cget("text")) == text:
                return ch
        found = find_widget(ch, cls, text)
        if found is not None:
            return found
    return None


def main():
    assert os.path.isdir(FOLDER), f"corpus folder missing: {FOLDER}"
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))

    app = A.MonoApp()
    try:
        pump_real(app, lambda: bool(app.winfo_viewable()), timeout=3.0)
        assert app.winfo_viewable() == 1, "window is not viewable"
        sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
        ww, wh = app.winfo_width(), app.winfo_height()
        print(f"[1] visible window: {ww}x{wh} on {sw}x{sh} screen, Tk={app.tk.call('info', 'patchlevel')}")
        assert ww <= sw and wh <= sh, f"window {ww}x{wh} overflows screen {sw}x{sh}"

        # Empty state check
        assert app.canvas.type(app.canvas.find_all()[0]) == "text", "expected empty-state hint text"
        assert "Select Folder" in app.status_lbl.cget("text")

        # Verify scrollable left column reaches bottom widgets
        lcan = find_widget(app, tk.Canvas)
        lcan.yview_moveto(1.0)
        app.update()
        conv_btn = find_widget(app, ttk.Button, "Start RAW Conversion")
        assert conv_btn is not None, "Start RAW Conversion button missing"
        lcan.yview_moveto(0.0)
        app.update()

        # Monkeypatch askdirectory and invoke Select Folder button
        orig_ask = filedialog.askdirectory
        filedialog.askdirectory = lambda **kw: FOLDER
        try:
            sel_btn = find_widget(app, ttk.Button, "Select Folder")
            assert sel_btn is not None
            sel_btn.invoke()
        finally:
            filedialog.askdirectory = orig_ask

        ok = pump_real(app, lambda: app._last_gray is not None and not app._busy, timeout=8.0)
        assert ok, "preview did not finish via real after() poll loop"
        assert app.count_lbl.cget("text") == "79 photos"
        assert len(app.canvas.find_all()) == 1
        assert app.canvas.type(app.canvas.find_all()[0]) == "image"
        x0, y0, x1, y1 = app._draw_box
        cw, ch = app.canvas.winfo_width(), app.canvas.winfo_height()
        assert 0 <= x0 < x1 <= cw and 0 <= y0 < y1 <= ch, f"Fit draw_box {app._draw_box} outside canvas {cw}x{ch}"
        assert len(app.hist.find_all()) >= 21, "histogram not drawn"
        exif_str = app.exif_text.get("1.0", "end")
        assert "ISO:" in exif_str and "6024x4016" in exif_str, f"EXIF missing: {exif_str}"
        assert "1/79" in app.status_lbl.cget("text")
        print(f"[2] Select Folder -> 79 photos, Fit draw_box={app._draw_box} inside {cw}x{ch}")

        # Next / Prev
        find_widget(app, ttk.Button, "Next").invoke()
        pump_real(app, lambda: not app._busy and "2/79" in app.status_lbl.cget("text"), timeout=6.0)
        assert "2/79" in app.status_lbl.cget("text"), app.status_lbl.cget("text")
        find_widget(app, ttk.Button, "Prev").invoke()
        pump_real(app, lambda: not app._busy and "1/79" in app.status_lbl.cget("text"), timeout=6.0)
        assert "1/79" in app.status_lbl.cget("text")
        print("[3] Next/Prev navigation ok")

        # Reco bar look change
        base_mean = M.analysis(app._last_gray)["mean"]
        noir_btn = find_widget(app, ttk.Button, "Noir")
        assert noir_btn is not None
        noir_btn.invoke()
        pump_real(app, lambda: not app._busy and "|  Noir  |" in app.status_lbl.cget("text"), timeout=6.0)
        noir_mean = M.analysis(app._last_gray)["mean"]
        assert abs(noir_mean - base_mean) > 5.0, f"Noir did not change mean ({base_mean} vs {noir_mean})"
        print(f"[4] Reco Noir applied: mean {base_mean:.1f} -> {noir_mean:.1f}")

        # Gamma combobox change
        app._gamma_var.set("线性 1.0")
        gcb = [c for w in app._left_col.winfo_children()
               for c in w.winfo_children() if isinstance(c, ttk.Combobox)][1]
        gcb.event_generate("<<ComboboxSelected>>")
        pump_real(app, lambda: not app._busy, timeout=6.0)
        pump_real(app, timeout=0.4)
        lin_mean = M.analysis(app._last_gray)["mean"]
        assert abs(lin_mean - noir_mean) > 5.0, f"Gamma combobox did not affect preview ({noir_mean} vs {lin_mean})"
        app._gamma_var.set("sRGB 标准")
        gcb.event_generate("<<ComboboxSelected>>")
        pump_real(app, lambda: not app._busy, timeout=6.0)
        pump_real(app, timeout=0.4)
        print(f"[5] Gamma combobox live change: {noir_mean:.1f} -> {lin_mean:.1f}")

        # Mouse motion picker + canvas spot click + dodge drag
        cx = int((app._draw_box[0] + app._draw_box[2]) // 2)
        cy = int((app._draw_box[1] + app._draw_box[3]) // 2)
        app.canvas.event_generate("<Motion>", x=cx, y=cy)
        app.update()
        assert app.pick_lbl.cget("text") != "picker: -", "picker did not update on <Motion>"

        find_widget(app, ttk.Button, "Add Spots").invoke()
        app.canvas.event_generate("<Button-1>", x=cx, y=cy)
        pump_real(app, lambda: not app._busy, timeout=6.0)
        assert app.spot_lbl.cget("text") == "1 spots", app.spot_lbl.cget("text")
        find_widget(app, ttk.Button, "Clear Spots").invoke()
        pump_real(app, lambda: not app._busy, timeout=6.0)
        assert app.spot_lbl.cget("text") == "0 spots"

        before_db = M.analysis(app._last_gray)["mean"]
        find_widget(app, ttk.Button, "Darken").invoke()
        app._db_strength.set(100)
        app.canvas.event_generate("<Button-1>", x=cx, y=cy)
        app.canvas.event_generate("<B1-Motion>", x=cx + 10, y=cy + 10)
        pump_real(app, lambda: not app._busy, timeout=6.0)
        pump_real(app, timeout=0.5)
        after_db = M.analysis(app._last_gray)["mean"]
        assert after_db < before_db - 0.1, f"Dodge/Burn drag did not darken ({before_db:.2f} -> {after_db:.2f})"
        find_widget(app, ttk.Button, "Clear").invoke()
        pump_real(app, lambda: not app._busy, timeout=6.0)
        print(f"[6] Picker + Spot click + Dodge/Burn drag ok ({before_db:.2f} -> {after_db:.2f})")

        # Zoom 1:1 and back to Fit
        find_widget(app, ttk.Button, "1:1").invoke()
        app.update()
        assert "|  1:1  " in app.status_lbl.cget("text")
        find_widget(app, ttk.Button, "Fit").invoke()
        app.update()
        assert "|  Fit  " in app.status_lbl.cget("text")

        # Start RAW Conversion (current photo only, JPG)
        app._cur.set(True); app._sync_jpg_subs()
        filedialog.askdirectory = lambda **kw: OUT
        try:
            conv_btn.invoke()
        finally:
            filedialog.askdirectory = orig_ask
        ok = pump_real(app, lambda: "converted" in app.status_lbl.cget("text"), timeout=30.0)
        assert ok, f"conversion did not complete: {app.status_lbl.cget('text')}"
        files = os.listdir(OUT)
        assert any(f.endswith(".jpg") for f in files), f"no jpg exported: {files}"
        print(f"[7] Start RAW Conversion wrote {files}")

        print("\n== P2 LIVE GUI TEST: ALL PASS ==")
    finally:
        app.destroy()


if __name__ == "__main__":
    main()
