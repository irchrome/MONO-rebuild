# Recovered look profiles (29) — authoritative

Source: imported `MONO_PC` (the app's Cython module) inside a CPython 3.12 interpreter and read
`FILTER_NAMES`, `FILTER_PRESETS`, `FILTER_NR`, `FILTER_SPECIAL`, `GAMMA_PRESETS`, `LIGHTING_NAMES`.
This is the real table the app builds at module init — not a guess.

`params` follow `TONE_NAMES` order: exposure, black_point, white_point, contrast, shadows, highlights, vignette, grain.

| # | zh | en | exp | black | white | contrast | shadows | highlights | vignette | grain | denoise | special |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 极速 | Turbo | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 1 | 标准 | Standard | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 22 | - |
| 2 | 高反差 | High Contrast | 0 | 10 | 8 | 35 | 0 | 0 | 25 | 12 | 35 | - |
| 3 | 银盐 | Silver | 3 | 4 | 0 | 8 | 18 | 22 | 20 | 48 | 24 | film |
| 4 | 柔焦 | Soft Focus | 10 | 0 | 10 | 0 | 40 | 0 | 5 | 6 | 18 | - |
| 5 | 铂金 | Platinum | 2 | 0 | 5 | -8 | 15 | 8 | 0 | 5 | 15 | - |
| 6 | TriX | TriX | 0 | 15 | 5 | 30 | -10 | 10 | 20 | 45 | 30 | - |
| 7 | D100 | D100 | 0 | 8 | 3 | 18 | 5 | 8 | 15 | 12 | 18 | - |
| 8 | D400 | D400 | 0 | 12 | 6 | 25 | -5 | 8 | 18 | 35 | 30 | - |
| 9 | Acro | Acro | 0 | 6 | 4 | 22 | 8 | 10 | 12 | 15 | 20 | - |
| 10 | Noir | Noir | -5 | 20 | 10 | 40 | -15 | 15 | 45 | 20 | 40 | - |
| 11 | 森山 | Moriyama | -8 | 18 | 8 | 38 | -12 | 12 | 40 | 55 | 35 | - |
| 12 | 高调 | High Key | 15 | 0 | 0 | -15 | 25 | 0 | 0 | 8 | 15 | - |
| 13 | 低调 | Low Key | -15 | 5 | 5 | -10 | -5 | -10 | 15 | 10 | 38 | - |
| 14 | 雾面 | Matte | 5 | 0 | 8 | -10 | 15 | -5 | 8 | 5 | 25 | - |
| 15 | 黑柔 | Black Mist | 5 | 5 | 0 | 10 | 10 | -15 | 10 | 8 | 25 | - |
| 16 | 半调 | Halftone | 0 | 10 | 10 | 30 | 0 | 0 | 0 | 40 | 30 | - |
| 17 | 墨绘 | Ink | -5 | 25 | 15 | 45 | -20 | 20 | 20 | 5 | 35 | - |
| 18 | 底片 | Negative | 0 | 12 | 8 | 22 | -8 | 8 | 25 | 50 | 30 | - |
| 19 | 莱卡 | Leica | 0 | 8 | 5 | 25 | 8 | 8 | 10 | 8 | 18 | - |
| 20 | 电影 | Cinema | 0 | 10 | 5 | 28 | -5 | 10 | 25 | 15 | 30 | - |
| 21 | 水云 | Mist | 8 | 12 | 12 | 30 | 0 | 0 | 0 | 0 | 40 | - |
| 22 | 人像 | Portrait | 5 | 0 | 4 | 10 | 26 | 12 | 0 | 0 | 28 | - |
| 23 | 白柔 | Soft White | 8 | 0 | 4 | 6 | 24 | 20 | 0 | 0 | 30 | - |
| 24 | 奶润 | Creamy | 4 | 2 | 2 | 8 | 22 | 14 | 4 | 8 | 24 | - |
| 25 | 暗人像 | Dark Portrait | -4 | 6 | 4 | 18 | 8 | 10 | 14 | 6 | 20 | - |
| 26 | 版画 | Woodcut | 0 | 25 | 20 | 60 | -30 | 5 | 0 | 0 | 10 | - |
| 27 | 丝绒 | Velvet | -2 | 12 | 2 | 16 | -10 | 12 | 0 | 14 | 20 | - |
| 28 | 建筑 | Architecture | 0 | 5 | 3 | 28 | -3 | 5 | 12 | 8 | 15 | - |

## Gamma presets

- `sRGB 标准` → (gamma=2.222, linear_mix=4.5)
- `纯伽马 2.2` → (gamma=2.2, linear_mix=0.0)
- `纯伽马 1.8 (柔和)` → (gamma=1.8, linear_mix=0.0)
- `纯伽马 2.4 (稍硬)` → (gamma=2.4, linear_mix=0.0)
- `线性 1.0` → (gamma=1.0, linear_mix=0.0)
- `低反差 1.5` → (gamma=1.5, linear_mix=0.0)
- `高反差 2.8` → (gamma=2.8, linear_mix=0.0)

## Lighting modes (8)

0=关闭, 1=直闪, 2=左侧光, 3=右侧光, 4=伦勃朗, 5=蝴蝶光, 6=轮廓光, 7=底光

## Other recovered constants
- PREVIEW_RATIO = 1.333333 (4/3)
- ZONE_NAMES = ['0', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X']
- RAW extensions: 36
