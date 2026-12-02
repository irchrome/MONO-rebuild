"""Integration tests for synced ir-profiles-hub mono recipes in look.py, CLI, and UI."""
import json
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mono_headless import cli, look as L  # noqa: E402
from mono_ui import model as M  # noqa: E402

IR_SAMPLE = os.path.expanduser("~/Documents/_IR-raw-corpus/DSCF5924.RAF")
EXPECTED_IR_IDS = [
    "core-mono-red",
    "course-mono-swap",
    "panel-bw-green",
    "panel-bw-blue",
    "panel-bw-yellow",
    "panel-bw-orange",
    "panel-bw-ir",
]


def test_ir_recipes_loaded_from_ssot_and_base_29_preserved():
    assert len([k for k in L.load_profiles() if k.isdigit()]) == 29
    recipes = L.load_ir_recipes()
    assert len(recipes) == 7
    assert [r["id"] for r in recipes] == EXPECTED_IR_IDS
    assert len(L.all_look_names()) == 36

    with open(os.path.join(ROOT, "ir_recipes", "mono_ir_recipes.json"), encoding="utf-8") as f:
        raw_ssot = json.load(f)["recipes"]
    for loaded, ssot in zip(recipes, raw_ssot):
        assert loaded["name"] == ssot["name"]
        assert loaded["channel_weights"] == [float(v) for v in ssot["ops"][0]["weights"]]
        assert L.get_look(loaded["id"])["ir_recipe_id"] == loaded["id"]
        assert L.get_look(loaded["name"])["ir_recipe_id"] == loaded["id"]


def test_apply_channel_weights_matches_all_7_recipes():
    rgb = np.zeros((4, 4, 3), dtype=np.float32)
    rgb[..., 0] = 0.60  # R
    rgb[..., 1] = 0.40  # G
    rgb[..., 2] = 0.20  # B

    expected = {
        "core-mono-red": 0.60,
        "course-mono-swap": max(0.0, -0.35 * 0.60 + 0.25 * 0.40 + 1.10 * 0.20),
        "panel-bw-green": 0.40,
        "panel-bw-blue": 0.20,
        "panel-bw-yellow": 0.34 * 0.60 + 0.66 * 0.40,
        "panel-bw-orange": 0.50 * 0.60 + 0.50 * 0.40,
        "panel-bw-ir": max(0.0, -0.70 * 0.60 + 2.00 * 0.40 - 0.30 * 0.20),
    }
    for rid, exp_val in expected.items():
        w = L.get_ir_recipe(rid)["channel_weights"]
        out = L.apply_channel_weights(rgb, w)
        assert out.shape == (4, 4) and out.dtype == np.float32
        assert np.allclose(out, exp_val, atol=1e-5), f"{rid}: got {out[0,0]}, want {exp_val}"


def test_cli_list_looks_includes_ir_recipes(capsys):
    rc = cli.main(["--list-looks"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Acro" in out
    assert "IR Mono Recipes" in out
    for rid in EXPECTED_IR_IDS:
        assert rid in out


def test_settings_ir_recipe_state_transitions():
    s = M.Settings("Standard")
    assert s.ir_recipe is None

    # Selecting an IR preset activates its channel mix and neutralises tone sliders
    s.load_look("core-mono-red")
    assert s.look == "IR Mono Red Channel"
    assert s.ir_recipe == "core-mono-red"
    assert all(v == 0 for v in s.params.values())

    # Switching from a pure IR preset back to a standard look clears ir_recipe
    s.load_look("Acro")
    assert s.look == "Acro"
    assert s.ir_recipe is None
    assert s.params["contrast"] == 22

    # Explicitly choosing an IR Channel Mix composes across B&W look switches
    s.set_ir_recipe("IR Mono Swap BW")
    assert s.ir_recipe == "course-mono-swap"
    s.load_look("Silver")
    assert s.look == "Silver"
    assert s.ir_recipe == "course-mono-swap"

    s.set_ir_recipe("Off")
    assert s.ir_recipe is None


@pytest.mark.skipif(not os.path.exists(IR_SAMPLE), reason="IR RAW sample not present")
def test_render_all_7_ir_recipes_on_real_ir_raw():
    means = {}
    for rid in EXPECTED_IR_IDS:
        g = L.render_gray(IR_SAMPLE, look=rid, half_size=True)
        assert g.ndim == 2 and g.dtype == np.float32
        assert np.isfinite(g).all()
        assert float(g.min()) >= 0.0 and float(g.max()) <= 1.0
        assert float(g.std()) > 0.05, f"{rid} collapsed to flat image"
        means[rid] = float(g.mean())

    # Recipes with different channel weights must produce distinct tonal results
    assert abs(means["core-mono-red"] - means["course-mono-swap"]) > 0.02
    assert abs(means["panel-bw-blue"] - means["panel-bw-ir"]) > 0.02

    # Composing a B&W look with an IR channel mix works end-to-end
    g_acro_ir = L.render_gray(IR_SAMPLE, look="Acro", half_size=True, ir_recipe="core-mono-red")
    g_red = L.render_gray(IR_SAMPLE, look="core-mono-red", half_size=True)
    assert g_acro_ir.shape == g_red.shape
    assert float(np.abs(g_acro_ir - g_red).mean()) > 0.02


def test_ui_wires_ir_recipes_and_preserves_combobox_order():
    import tkinter as tk
    from tkinter import ttk
    from mono_ui import app as A

    try:
        app = A.MonoApp()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    app.withdraw()
    try:
        assert app.look_list.size() == 36
        assert "IR  IR Mono Red Channel" in app.look_list.get(29)

        # Keep test_p2_live.py combobox indexing intact: [0]=Lighting, [1]=Gamma, [2]=IR Mix
        cbs = [c for w in app._left_col.winfo_children()
               for c in w.winfo_children() if isinstance(c, ttk.Combobox)]
        assert len(cbs) >= 3
        assert "Off" in cbs[0].cget("values")
        assert any("sRGB" in v for v in cbs[1].cget("values"))
        assert len(cbs[2].cget("values")) == 8

        # Applying an IR look syncs the IR combobox and info label
        app._apply_look("IR Mono Swap BW")
        assert app.model.settings.ir_recipe == "course-mono-swap"
        assert app._ir_var.get() == "IR Mono Swap BW"
        assert "-35/+25/+110%" in app._ir_info_lbl.cget("text")

        # Switching back to a standard look resets IR mix
        app._apply_look("Acro")
        assert app.model.settings.ir_recipe is None
        assert app._ir_var.get() == A._IR_MIX_OFF

        # Explicitly selecting an IR mix in combobox composes with Acro
        app._ir_var.set("IR Mono IR Filter")
        app._sync_ir_mix()
        assert app.model.settings.ir_recipe == "panel-bw-ir"
        assert app.model.settings.look == "Acro"
    finally:
        app.destroy()
