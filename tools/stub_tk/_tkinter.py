import sys, types

# Minimal _tkinter so `import tkinter` finishes module-load without a real Tk.
# Only module-level attributes that tkinter/__init__.py touches at import are
# faked. We never create widgets; we just let MONO_PC's module init complete
# (it imports tkinter) so the filter/profile table can be read.

m = sys.modules[__name__]
m.TK_VERSION = "8.6"
m.TCL_VERSION = "8.6"
m.TkinterVersion = "8.6"

class _Placeholder:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return _Placeholder()
    def __getattr__(self, name): return _Placeholder()

class TclError(Exception): pass

def __getattr__(name):
    # TkinterVersion etc. already set; everything else becomes a placeholder
    return _Placeholder

# tkinter/__init__ does: from _tkinter import *
m.TclInterp = _Placeholder
m.CallWrapper = _Placeholder
m.EventType = _Placeholder
m.StringVar = _Placeholder
m.IntVar = _Placeholder
m.DoubleVar = _Placeholder
m.BooleanVar = _Placeholder
m.Variable = _Placeholder
m.createcommand = lambda *a, **k: 0
m.deletecommand = lambda *a, **k: None
