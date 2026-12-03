# PROGRESS

Updated: 2026-12-03

## Tech stack

- **Generator:** Python 3.10–3.12, standard library only. `generate.py` (CLI) plus
  `corexycfg/` (`model.py`, `render.py`, `validate.py`).
- **Data:** JSON catalogs in `data/` (printers, boards, toolheads, designs,
  components, probes, CAN adapters).
- **Guided form:** static `docs/` (vanilla JS, no build step) running the same
  generator in the browser through Pyodide 0.27.7; hosted on GitHub Pages.
- **GitHub Actions:** `generate.yml` (manual form), `generate-advanced.yml`
  (free-form CLI), `test.yml` (4 OS × 3 Python), `browser-tests.yml`,
  `live-smoke.yml`.
- **Tests:** `unittest` (127 tests, 6 skipped without `KLIPPER_DIR`) and
  Playwright (60 tests on desktop Chromium, iPhone WebKit, Android Chromium).

## What works

- 360-bundle `--matrix` generates with 0 errors; 12 mainboards, 24 toolhead
  boards, 46 designs, 8 probes, 6 USB-to-CAN adapters.
- CAN adapters are offered only for CAN toolheads on boards without native CAN,
  recorded in `printer.cfg`, `FIRMWARE.md`, `VERIFY.md` and `manifest.json`, and
  rejected for non-CAN toolheads.
- Hotend fan choice per design; mainboard/toolhead/design coverage from BTT,
  FYSETC, MKS, Mellow (FLY), LDO and Isik's Tech.
- Guided form saves selections in the URL (`#s=…`) and `localStorage`, restores
  across reloads, shares links, and falls back to defaults for retired ids.
- Actions form: 25 inputs (GitHub's limit) with one `XxYxZ` `build_area` field,
  CAN adapter, hotend fan and RGB.
- Klipper's own `ConfigFileReader` parses 527 generated configs in CI, plus a
  check that rejects repeated sections/options that Klipper would merge.
- `docs/HARDWARE.md` is generated from the data by `tools/build_compat.py`:
  mainboards, toolhead boards, a full compatibility matrix and the adapters;
  `--check` and `tests/test_compat_page.py` fail when it falls behind.

## Bugs / known gaps

- None failing. The Actions form is static: it cannot hide fields that don't
  apply, and a bad `build_area` string only fails once the generator runs.
- `manifest.json` has no `schema_version`, so downstream scripts must guess the
  layout.
- Klipper parsing proves syntax, not that pins exist or values are sane; that
  still rests on the validator and vendor pin data.
- The compatibility page only covers boards, toolheads and adapters; probes,
  designs and firmware options are still only in `--list` and the JSON data.

## Next step

Add `schema_version` to `manifest.json` (write it in `write_bundle`, document it
in `docs/DATA_MODEL.md`, and cover it in the manifest tests) so scripts that read
a bundle can detect a layout change instead of guessing.
