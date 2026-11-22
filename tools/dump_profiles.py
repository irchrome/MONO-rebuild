"""Dump the recovered profile tables into spec/profiles.json (P0.1-2 follow-up).

Recovery method (owner-approved): import the READ-ONLY MONO_PC .so inside
system Python 3.12.12 (ABI-matched) with PYTHONPATH = [tkinter stub, bundle
Frameworks, a numpy/pillow site-packages]. tkinter is stubbed so module init
completes without any GUI; no widgets are created.

Cross-validation: 丝绒 preset equals the literal [-2,12,2,16,-10,12,0,14]
quoted in the binary's own V2.74 changelog; Noir/森山 grain 20/55 matches the
"颗粒 20 vs 55" audit note. Field order = MONO_PC.TONE_NAMES.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = "/Applications/MONO专业版.app/Contents/Frameworks"
SP = os.path.join(ROOT, ".venv312", "lib", "python3.12", "site-packages")

DUMP = r"""
import MONO_PC as M, json
# spec.md §7 authoritative EN mapping (partial); fall back to pinyin-free pass
# of the zh name. Kept minimal and honest — only names the spec pins.
EN = {"极速":"Turbo","标准":"Standard","高反差":"High Contrast","银盐":"Silver",
      "柔焦":"Soft Focus","铂金":"Platinum","森山":"Moriyama","高调":"High Key",
      "低调":"Low Key","雾面":"Matte","黑柔":"Black Mist","半调":"Halftone",
      "墨绘":"Ink","底片":"Negative","莱卡":"Leica","电影":"Cinema","水云":"Mist",
      "人像":"Portrait","白柔":"Soft White","奶润":"Creamy","暗人像":"Dark Portrait",
      "版画":"Woodcut","丝绒":"Velvet","建筑":"Architecture"}
TONE_ORDER = ["exposure", "black_point", "white_point", "contrast",
              "shadows", "highlights", "vignette", "grain"]

filters=[]
for i,(name,preset,nr,special) in enumerate(zip(M.FILTER_NAMES,M.FILTER_PRESETS,
                                                M.FILTER_NR,M.FILTER_SPECIAL)):
    spec = special if isinstance(special, str) and special not in ("", "None") else None
    # superset row: readable by BOTH the original introspection schema
    # (name/en/preset/nr) AND the P1 consumer mono_headless/look.py + cli.py
    # (name_zh/name_en/params/denoise). params == dict(zip(tone order, preset)).
    params = {k: int(v) for k, v in zip(TONE_ORDER, preset)}
    row={"index":i,"name":name,"name_zh":name,"en":EN.get(name,name),
         "name_en":EN.get(name,name),"preset":list(preset),"params":params,
         "nr":nr,"denoise":nr,"special":spec}
    filters.append(row)
out = {
    # 8-int preset-row field order == MONO_PC.TONE_NAMES (both key aliases kept)
    "filter_fields": list(M.TONE_NAMES),
    "tone_param_order": ["exposure","black_point","white_point","contrast",
                         "shadows","highlights","vignette","grain"],
    "tone_ranges": [list(r) for r in M.TONE_RANGE],
    "filters": filters,
    "looks": filters,                       # alias for the earlier schema
    "gamma_presets": {k: [v[0], v[1]] for k, v in M.GAMMA_PRESETS.items()},
    "lighting_modes": list(M.LIGHTING_NAMES),
    "lighting_names": list(M.LIGHTING_NAMES),  # alias
    "raw_extensions": list(M.RAW_EXTENSIONS),
    "denoised_marker": M.DENOISED_MARKER,
    "is_mac": bool(M.IS_MAC),
}
print(json.dumps(out, ensure_ascii=False))
"""


def main():
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [os.path.join(ROOT, "tools", "stub_tk"), FW, SP]))
    r = subprocess.run([os.path.join(ROOT, ".venv312", "bin", "python"), "-c", DUMP],
                       env=env, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        sys.exit(1)
    data = json.loads(r.stdout)
    out_path = os.path.join(ROOT, "spec", "profiles.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("wrote", out_path, "with", len(data["filters"]), "profiles")


if __name__ == "__main__":
    main()
