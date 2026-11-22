# Reference corpus (P0.2-1)

Source: `/Users/revvoensvet/Documents/!panasonic/119_PANA`

## Looks covered (reference *_<look>.jpg found)

- Acro (Acro): 79 images
- 黑柔 (Black Mist): 30 images
- 银盐 (Silver): 7 images
- 柔焦 (Soft Focus): 1 images

Total reference JPGs: 117

## RAW coverage

- RAW files on disk: 79
- RAWs with >=1 look reference: 79
- RAWs with no look reference: 0

## Looks with NO references yet

The .so documents 29 looks; only 4 appear as reference JPGs here.
Missing reference looks include (from spec §5 / recovered names):
Standard, High Contrast, Caramel, Platinum, WaterCloud, D100, D400, TriX,
Noir, 人像/白柔/奶润/暗人像 (portrait tier), 森山, 莱卡, 丝绒, 版画, 建筑, and more.

## Settings caveat

Every slider is `confidence: unknown`. No settings JSON was saved by the
original app for these files (see spec §9). corpus.json must not be read as
the exact capture settings; it only anchors (RAW, look-name, reference-look).
