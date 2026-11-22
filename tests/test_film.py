"""Film-path tests (P1.2): curve monotonicity, halation locality, sepia matrix,
double-layer grain determinism."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mono_headless import core, look as L


def test_film_curve_monotonic_and_has_toe():
    x = np.linspace(0, 1, 4096, dtype=np.float32)
    y = core.film_curve(x, S=1.25, gamma=1.0)
    assert np.all(np.diff(y) >= -1e-6), "film curve must be monotonic"
    assert y[0] >= 0.018 - 1e-3, "base fog must lift the black point (~1.8%)"


def test_halation_only_touches_highlights():
    # 512x512 so the 1/8-scale bloom stays local (at 64x64 the blur radius covers
    # the whole frame by design and the test would measure nothing meaningful)
    g = np.zeros((512, 512), dtype=np.float32)
    g[240:272, 240:272] = 1.0                  # small bright patch
    out = core.film_halation(g, threshold=0.86, amount=0.5)
    assert out[0, 0] <= 2e-3, "dark distant pixels must stay dark"
    assert out[240:272, 240:272].mean() >= 1.0 - 1e-6, "patch must not be darkened"
    assert out[256, 200] > 0.0, "halo must bleed around the bright patch"


def test_sepia_matrix():
    rgb = np.full((2, 2, 3), 0.5, dtype=np.float32)
    out = core.sepia_rgb(rgb)
    assert np.allclose(out[..., 0], 0.535, atol=1e-3)
    assert np.allclose(out[..., 1], 0.370, atol=1e-3)
    assert np.allclose(out[..., 2], 0.215, atol=1e-3)


def test_silver_look_is_deterministic_end_to_end():
    g = np.linspace(0, 1, 16384, dtype=np.float32).reshape(128, 128)
    a = L.apply_grain(L.apply_tone(L.apply_gamma(g), L.get_look("Silver")["params"]), 48)
    b = L.apply_grain(L.apply_tone(L.apply_gamma(g), L.get_look("Silver")["params"]), 48)
    assert np.array_equal(a, b)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn(); print("PASS", fn.__name__)
        except AssertionError as e:
            failed += 1; print("FAIL", fn.__name__, e)
    print(f"\n{len(fns)-failed}/{len(fns)} passed")
    raise SystemExit(1 if failed else 0)
