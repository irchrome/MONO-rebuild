"""Build macOS standalone MONO.app using PyInstaller in .venv."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = os.path.join(ROOT, "mono_ui", "launcher.py")
PROFILES = os.path.join(ROOT, "spec", "profiles.json")


def main():
    dist = os.path.join(ROOT, "dist")
    build = os.path.join(ROOT, "build")
    spec_file = os.path.join(ROOT, "MONO.spec")
    for path in (os.path.join(dist, "MONO.app"), os.path.join(dist, "MONO"), build):
        if os.path.exists(path):
            shutil.rmtree(path)
    if os.path.exists(spec_file):
        os.remove(spec_file)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir",
        "--name", "MONO",
        "--paths", ROOT,
        "--add-data", f"{PROFILES}{os.pathsep}spec",
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "mono_headless.core",
        "--hidden-import", "mono_headless.look",
        "--hidden-import", "mono_headless.cli",
        "--hidden-import", "mono_ui.model",
        "--hidden-import", "mono_ui.app",
        "--distpath", dist,
        "--workpath", build,
        "--specpath", ROOT,
        ENTRY,
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=ROOT)
    app_path = os.path.join(dist, "MONO.app")
    assert os.path.isdir(app_path), f"Expected bundle missing: {app_path}"
    print("Built:", app_path)


if __name__ == "__main__":
    main()
