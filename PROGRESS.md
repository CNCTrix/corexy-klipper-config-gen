# PROGRESS

Updated: 2026-12-03 · `main` @ `135a14e`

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

## Bugs / known gaps

- None failing. The Actions form is static: it cannot hide fields that don't
  apply, and a bad `build_area` string only fails once the generator runs.
- `manifest.json` has no `schema_version`, so downstream scripts must guess the
  layout.
- Klipper parsing proves syntax, not that pins exist or values are sane; that
  still rests on the validator and vendor pin data.
- Compatibility is only visible in `--list`, README tables and JSON; there is no
  generated matrix page, so those tables can drift.

## Next step

Create `tools/build_compat.py` that renders a board × toolhead × connection
compatibility page into `docs/` from the JSON data (CAN caveats and adapter
requirements included), then add a drift check like `tools/sync_docs.py` so the
page fails CI when it falls behind the data. After that, add `schema_version` to
`manifest.json`.
