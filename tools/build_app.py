"""Build standalone MONO desktop bundle & release archive via PyInstaller.

Supports macOS (.app + .zip), Windows (.exe folder + .zip), and Linux (folder + .tar.gz).
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = os.path.join(ROOT, "mono_ui", "launcher.py")
PROFILES = os.path.join(ROOT, "spec", "profiles.json")
IR_RECIPES = os.path.join(ROOT, "ir_recipes", "mono_ir_recipes.json")


def _arch_tag() -> str:
    m = platform.machine().lower()
    if m in ("arm64", "aarch64"):
        return "arm64"
    return "x64"


def _archive_name(version: str, os_tag: str, arch: str, ext: str) -> str:
    v = version.strip()
    if v:
        return f"MONO-{v}-{os_tag}-{arch}.{ext}"
    return f"MONO-{os_tag}-{arch}.{ext}"


def _verify_bundled_data(base_dir: str) -> None:
    for rel in (
        os.path.join("spec", "profiles.json"),
        os.path.join("ir_recipes", "mono_ir_recipes.json"),
    ):
        p = os.path.join(base_dir, rel)
        assert os.path.isfile(p), f"Bundled data missing: {p}"


def _package_release(dist: str, version: str) -> str:
    arch = _arch_tag()
    if sys.platform == "darwin":
        app_path = os.path.join(dist, "MONO.app")
        assert os.path.isdir(app_path), f"Expected bundle missing: {app_path}"
        _verify_bundled_data(os.path.join(app_path, "Contents", "Resources"))
        out_zip = os.path.join(dist, _archive_name(version, "macos", arch, "zip"))
        if os.path.exists(out_zip):
            os.remove(out_zip)
        subprocess.check_call(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app_path, out_zip]
        )
        return out_zip

    folder = os.path.join(dist, "MONO")
    assert os.path.isdir(folder), f"Expected dist folder missing: {folder}"
    _verify_bundled_data(os.path.join(folder, "_internal"))

    if sys.platform == "win32":
        exe = os.path.join(folder, "MONO.exe")
        assert os.path.isfile(exe), f"Expected Windows executable missing: {exe}"
        out_zip = os.path.join(dist, _archive_name(version, "windows", arch, "zip"))
        if os.path.exists(out_zip):
            os.remove(out_zip)
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for cur, _dirs, files in os.walk(folder):
                for fn in sorted(files):
                    fp = os.path.join(cur, fn)
                    arc = os.path.relpath(fp, dist)
                    zf.write(fp, arcname=arc)
        return out_zip

    exe = os.path.join(folder, "MONO")
    assert os.path.isfile(exe) and os.access(exe, os.X_OK), (
        f"Expected Linux executable missing or not executable: {exe}"
    )
    out_tgz = os.path.join(dist, _archive_name(version, "linux", arch, "tar.gz"))
    if os.path.exists(out_tgz):
        os.remove(out_tgz)
    with tarfile.open(out_tgz, "w:gz") as tf:
        tf.add(folder, arcname="MONO")
    return out_tgz


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build standalone MONO bundle")
    ap.add_argument("--version", default="", help="Release tag/version for archive name (e.g. v1.0.0)")
    ap.add_argument("--no-archive", action="store_true", help="Skip creating .zip/.tar.gz archive")
    ns = ap.parse_args(argv)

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
        "--add-data", f"{IR_RECIPES}{os.pathsep}ir_recipes",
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

    if sys.platform == "darwin":
        app_path = os.path.join(dist, "MONO.app")
        assert os.path.isdir(app_path), f"Expected bundle missing: {app_path}"
        _verify_bundled_data(os.path.join(app_path, "Contents", "Resources"))
        print("Built:", app_path)
    else:
        folder = os.path.join(dist, "MONO")
        assert os.path.isdir(folder), f"Expected bundle folder missing: {folder}"
        _verify_bundled_data(os.path.join(folder, "_internal"))
        print("Built:", folder)

    if not ns.no_archive:
        archive = _package_release(dist, ns.version)
        print("Archive:", archive)


if __name__ == "__main__":
    main()
