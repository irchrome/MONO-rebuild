"""Build reference/corpus.json from the original-app outputs in the corpus
folder (P0.2-1). Each *_<look>.jpg is mapped to its base RAW and look name.

Look parameters are NOT known from filenames; per spec they are recorded as
default/unknown and never guessed. Settings JSONs were not produced by the
original app here (none on disk), so all sliders are flagged unknown.
"""
import json
import os
import re
import sys

SRC = os.path.expanduser("~/Documents/!panasonic/119_PANA")
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reference")

# recovered look-name -> english (spec §7 mapping, partial)
LOOK_EN = {
    "Acro": "Acro",
    "黑柔": "Black Mist",
    "银盐": "Silver",
    "柔焦": "Soft Focus",
    "标准": "Standard",
    "高反差": "High Contrast",
    "焦糖": "Caramel",
    "铂金": "Platinum",
    "水云": "WaterCloud",
    "D100": "D100",
    "D400": "D400",
    "TriX": "TriX",
    "Noir": "Noir",
}

DEFAULT_SLIDERS = [
    "auto_levels", "exposure", "white_point", "black_point", "shadows",
    "highlights", "contrast", "clarity", "grain", "denoise", "vignette",
    "sky_gradient", "hdr", "hdr_strength", "lighting", "lighting_strength",
    "gamma_preset", "gamma_fine", "sepia", "dodge_burn", "spots",
]

NAME_RE = re.compile(r"^(?P<base>.+)_(?P<look>.+)\.jpg$")


def build():
    entries = []
    missing_raw = []
    for fn in sorted(os.listdir(SRC)):
        m = NAME_RE.match(fn)
        if not m:
            continue
        base = m.group("base")
        look = m.group("look")
        jpg = os.path.join(SRC, fn)
        raw = os.path.join(SRC, base + ".RW2")
        raw_ok = os.path.isfile(raw)
        if not raw_ok:
            missing_raw.append(fn)
        settings = {
            "look": {"value": look, "confidence": "high", "source": "filename"},
            "sepia": {"value": "default", "confidence": "unknown"},
        }
        for s in DEFAULT_SLIDERS:
            if s != "sepia":
                settings[s] = {"value": "default", "confidence": "unknown"}
        entries.append({
            "jpg": fn,
            "look": look,
            "look_en": LOOK_EN.get(look),
            "raw": base + ".RW2",
            "raw_exists": raw_ok,
            "settings": settings,
        })
    corpus = {
        "source": SRC,
        "note": ("Look name recovered from filename (high). All slider values "
                 "unknown: the original app produced no settings JSON for this "
                 "set (spec §5/§9: profile parameters not yet extracted). "
                 "Do not treat defaults as the real capture settings."),
        "entries": entries,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    out_json = os.path.join(OUT_DIR, "corpus.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(corpus, f, ensure_ascii=False, indent=2)
    # README
    looks = {}
    for e in entries:
        looks[e["look"]] = looks.get(e["look"], 0) + 1
    all_raw = sorted(fn for fn in os.listdir(SRC) if fn.endswith(".RW2"))
    covered = {e["raw"] for e in entries if e["raw_exists"]}
    with open(os.path.join(OUT_DIR, "README.md"), "w", encoding="utf-8") as f:
        f.write("# Reference corpus (P0.2-1)\n\n")
        f.write("Source: `%s`\n\n" % SRC)
        f.write("## Looks covered (reference *_<look>.jpg found)\n\n")
        for lk, n in sorted(looks.items(), key=lambda kv: -kv[1]):
            f.write("- %s (%s): %d images\n" % (lk, LOOK_EN.get(lk, "?"), n))
        f.write("\nTotal reference JPGs: %d\n\n" % len(entries))
        f.write("## RAW coverage\n\n")
        f.write("- RAW files on disk: %d\n" % len(all_raw))
        f.write("- RAWs with >=1 look reference: %d\n" % len(covered))
        f.write("- RAWs with no look reference: %d\n\n" % (len(all_raw) - len(covered)))
        f.write("## Looks with NO references yet\n\n")
        f.write("The .so documents 29 looks; only %d appear as reference JPGs here.\n" % len(looks))
        f.write("Missing reference looks include (from spec §5 / recovered names):\n")
        f.write("Standard, High Contrast, Caramel, Platinum, WaterCloud, D100, D400, TriX,\n")
        f.write("Noir, 人像/白柔/奶润/暗人像 (portrait tier), 森山, 莱卡, 丝绒, 版画, 建筑, and more.\n")
        f.write("\n## Settings caveat\n\n")
        f.write("Every slider is `confidence: unknown`. No settings JSON was saved by the\n")
        f.write("original app for these files (see spec §9). corpus.json must not be read as\n")
        f.write("the exact capture settings; it only anchors (RAW, look-name, reference-look).\n")
    return entries, missing_raw


if __name__ == "__main__":
    entries, missing = build()
    print("entries:", len(entries))
    print("jpgs with missing RAW:", missing or "none")
