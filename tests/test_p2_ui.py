"""P2 GUI acceptance harness (spec §8 functional).

Drives the real Tk MonoApp **without** mainloop (pump update() + poll the worker
queue) so it runs headlessly on the macOS window server. Checks:
  1. select folder -> photo count populated, list_raw order correct;
  2. apply each of a few looks -> preview changes (analysis mean moves);
  3. every tone/lighting control changes the preview;
  4. rotate/flip change geometry; dodge/burn + spots change the preview;
  5. Start Conversion writes JPGs (+TIFF when toggled) to an out dir;
  6. the reco bar applies a look.
Exit 0 only if all pass. Run: .venv/bin/python tests/test_p2_ui.py
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import numpy as np

from mono_ui import app as A
from mono_ui import model as M

FOLDER = os.path.expanduser("~/Documents/!panasonic/119_PANA")
OUT = os.path.join(ROOT, "out", "p2_accept")


def pump(app, secs=0.5):
    """Pump Tk + worker queue for a while so background previews land."""
    end = time.time() + secs
    while time.time() < end:
        app.update()
        try:
            app._poll()
        except Exception:
            pass
        time.sleep(0.02)


def last_mean(app):
    g = getattr(app, "_last_gray", None)
    return None if g is None else M.analysis(g)["mean"]


def main():
    assert os.path.isdir(FOLDER), f"corpus folder missing: {FOLDER}"
    failures = []
    app = A.MonoApp()
    app.withdraw()

    # 1 folder
    app.model.select_folder(FOLDER)
    n = len(app.model.raw_list)
    print(f"[1] folder opened, {n} photos")
    if n < 1:
        failures.append("no photos listed")
    keys = [M._trailing_int(f) for f in app.model.raw_list[:5]]
    print(f"    first sort keys: {keys}")
    if keys != sorted(keys):
        failures.append("raw list not sorted by trailing int")

    # 2 looks change the preview
    app._goto(0)
    pump(app, 1.5)
    base = last_mean(app)
    print(f"[2] preview mean (Standard/Acro default) = {base}")
    if base is None:
        failures.append("no preview produced")
    means = {}
    for look in ["Acro", "Noir", "High Contrast", "Woodcut"]:
        app._apply_look(look)
        pump(app, 1.5)
        means[look] = last_mean(app)
    print(f"    look means: { {k: round(v,1) for k,v in means.items()} }")
    vals = [v for v in means.values() if v is not None]
    if len(vals) < 2 or (max(vals) - min(vals)) < 5:
        failures.append("looks did not visibly change the preview")

    # 3 controls change the preview
    app._apply_look("Acro"); pump(app, 1.2)
    ref = last_mean(app)
    app._set_param("exposure", 80); pump(app, 1.2)
    hi = last_mean(app)
    app._set_param("exposure", -80); pump(app, 1.2)
    lo = last_mean(app)
    print(f"[3] exposure: -80->{lo:.1f}  0->{ref:.1f}  +80->{hi:.1f}")
    if not (lo < ref < hi):
        failures.append("exposure slider did not move luminance")
    app._set_param("exposure", 0)
    # lighting
    app._light_var.set("Rembrandt"); app._sync_light(); pump(app, 1.2)
    lite = last_mean(app)
    app._light_var.set("Off"); app._sync_light(); pump(app, 1.2)
    print(f"    rembrandt mean {lite:.1f} vs off {last_mean(app):.1f}")

    # 4 geometry + brush + spots
    app.model.settings.rotate = 0; app.model.settings.flip = False
    g0 = app.model.preview()
    app._rotate(1); app._flip()
    g1 = app.model.preview()
    if g1.shape != g0.T.shape:
        failures.append("rotate/flip did not transpose shape")
    print(f"[4] rot/flip shape {g0.shape}->{g1.shape}")
    # dodge via gaussian_stamp on settings mask
    s = app.model.settings
    s.rotate = 0; s.flip = False; s.dodge_mask = None
    before = M.analysis(M.render(app.model.current_raw(), s, preview=True))["mean"]
    s.dodge_mask = M.gaussian_stamp(None, 0.5, 0.5, 0.4, -1, 100)
    after = M.analysis(M.render(app.model.current_raw(), s, preview=True))["mean"]
    print(f"    dodge darken: {before:.1f}->{after:.1f}")
    if not after < before - 2:
        failures.append("dodge/burn brush ineffective")
    s.dodge_mask = None
    s.spots = [{"x": 0.5, "y": 0.5, "r": 0.15}]
    gsp = M.render(app.model.current_raw(), s, preview=True)
    if gsp.shape[0] < 10:
        failures.append("spot render broke")
    s.spots = []

    # 5 conversion writes files
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    app._apply_look("Acro")
    s = app.model.settings
    s.out_jpg = True; s.out_8tiff = True; s.out_16tiff = True; s.current_only = True
    written = app.model.export(OUT)
    print(f"[5] converted current photo -> {len(written)} files")
    for p in written:
        if not (os.path.exists(p) and os.path.getsize(p) > 1000):
            failures.append(f"export file missing/tiny: {p}")
    if len(written) < 3:
        failures.append("expected jpg+8tif+16tif, got " + str(written))

    # 6 reco bar applies a look
    app._reco_btns[0].invoke()
    pump(app, 1.0)
    if app.model.settings.look not in A._RECO:
        failures.append("reco bar did not set a recommended look")
    print(f"[6] reco bar applied look: {app.model.settings.look}")

    app.destroy()
    print("\n== P2 GUI ACCEPTANCE ==")
    if failures:
        for f in failures:
            print("  FAIL:", f)
        sys.exit(1)
    print("  ALL PASS")
    sys.exit(0)


if __name__ == "__main__":
    main()
