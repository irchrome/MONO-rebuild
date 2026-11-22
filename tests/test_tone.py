"""Numeric tests for the tone chain (P1.1 acceptance).

Run:  .venv/bin/python -m pytest tests/test_tone.py -q
  or: .venv/bin/python tests/test_tone.py       (no pytest needed)
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mono_headless import look as L  # noqa: E402


def test_gamma_is_monotonic_and_bounded():
    x = np.linspace(0.0, 1.0, 1024, dtype=np.float32)
    y = L.apply_gamma(x)
    assert y[0] == 0.0 or y[0] < 1e-6, "black must stay black"
    assert abs(float(y[-1]) - 1.0) < 0.02, "white must stay white"
    assert np.all(np.diff(y) >= -1e-6), "curve must be monotonic"


def test_tone_keeps_order_and_does_not_clip_midgreys():
    ramp = np.linspace(0.0, 1.0, 4096, dtype=np.float32)
    prof = L.get_look("Acro")
    y = L.apply_tone(ramp, prof["params"])
    assert np.all(np.diff(y) >= -1e-5), "tone must be monotonic"
    mid = y[(ramp > 0.45) & (ramp < 0.55)]
    assert mid.min() > 0.05 and mid.max() < 0.95, "mid-greys must not clip"
    # every look must keep the ramp monotonic and inside 0..1
    for name in ("Standard", "High Contrast", "Silver", "TriX", "Noir"):
        y = L.apply_tone(ramp, L.get_look(name)["params"])
        assert np.all(np.diff(y) >= -1e-5), f"look {name} broke monotonicity"
        assert float(y.min()) >= 0.0 and float(y.max()) <= 1.0


def test_grain_is_deterministic():
    g = np.linspace(0, 1, 4096, dtype=np.float32).reshape(64, 64)
    a = L.apply_grain(g, 50)
    b = L.apply_grain(g, 50)
    assert np.array_equal(a, b), "grain must be reproducible (no RNG)"
    assert not np.array_equal(a, L.apply_grain(g, 0)), "grain=50 must change pixels"


def test_vignette_darkens_only_corners():
    g = np.ones((64, 64), dtype=np.float32)
    v = L.apply_vignette(g, 60)
    assert v[32, 32] > 0.99, "centre must stay untouched"
    assert v[0, 0] < v[32, 32], "corner must darken"


def test_look_table_matches_spec():
    """The 29 looks and their param order must match spec/profiles.json."""
    assert len([k for k in L.load_profiles() if k.isdigit()]) == 29
    acro = L.get_look("Acro")
    assert acro["params"] == {"exposure": 0, "black_point": 6, "white_point": 4,
                             "contrast": 22, "shadows": 8, "highlights": 10,
                             "vignette": 12, "grain": 15}
    assert L.get_look("Silver")["special"] == "film"
    assert L.get_look("银盐")["name_en"] == "Silver"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    raise SystemExit(1 if failed else 0)
