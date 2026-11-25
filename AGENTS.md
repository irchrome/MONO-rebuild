# AGENTS.md — `MONO-rebuild` (Ч/Б и монохромная RAW-обработка)

> Clean-room B&W RAW processor & Tkinter desktop UI (`irchrome/MONO-rebuild`, приватный git).
> **Общие факты:** `~/Documents/FACTS.md` · **Общие правила:** `~/Documents/METHOD/core/RULES.md`

## 1. Контракт с `ir-profiles-hub` (SSOT)

- Монохромные ИК-рецепты и подмножество сэмплов (`ir_recipes/mono_ir_recipes.json`, `ir_recipes/mono_ir_samples.json`) экспортируются из мастер-хаба `~/Documents/ir-profiles-hub/`:
  ```bash
  python3 ~/Documents/ir-profiles-hub/exporters/ir_hub.py sync mono-rebuild
  ```
- Не править сгенерированные файлы в `ir_recipes/` вручную — состояние сверяется по `ir-hub.lock.json`.

## 2. Стек и тесты

- Python >= 3.11 (`numpy`, `pillow`, `rawpy==0.27.1`), пакеты `mono_headless/` и `mono_ui/`.
- Перед коммитом прогонять юнит-тесты в `tests/` (UI-тесты при наличии дисплея / `tools/stub_tk`).
- Не коммитить RAW-файлы и секреты.
