# PROGRESS

Agent rule: keep `PROGRESS.md` under 80 lines. Commit messages include the Codebuff trailer required by `AGENTS.md`.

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
  `live-smoke.yml`, `source-links.yml` (weekly provenance check).
- **Tests:** `unittest` (189 tests, 9 skipped without Klipper env vars) and
  Playwright (62 tests on desktop Chromium, iPhone WebKit, Android Chromium).

## What works

- 399-bundle `--matrix` generates with 0 errors; 13 mainboards, 24 toolhead
  boards, 46 designs, 8 probes, 6 USB-to-CAN adapters.
- CAN adapters are offered only for CAN toolheads on boards without native CAN
  (7 boards are native CAN, 5 need an adapter), recorded in `printer.cfg`,
  `FIRMWARE.md`, `VERIFY.md` and `manifest.json`, and rejected for non-CAN
  toolheads.
- Hotend fan choice per design; mainboard/toolhead/design coverage from BTT,
  FYSETC, MKS, Mellow (FLY), LDO and Isik's Tech.
- Guided form saves selections in the URL (`#s=…`) and `localStorage`, restores
  across reloads, shares links, and falls back to defaults for retired ids.
- Actions form: 25 inputs (GitHub's limit) with one `XxYxZ` `build_area` field,
  CAN adapter, hotend fan and RGB.
- Klipper's own `ConfigFileReader` parses 543 generated configs in CI, plus a
  repeated-section check, and `klippy` loads every AWD bundle in batch mode, so a
  missing carriage `axis:` fails CI although a syntax parse accepts it.
- `generate.py --from-manifest <bundle>/manifest.json` rebuilds a bundle from its
  own manifest, rejecting an unknown `schema_version` and retired ids; without
  `--out` it writes to `out/<config-name>`.
- The manifest's `selection` records the probe sensor and BLTouch control pins,
  probe X/Y offsets, sensorless X/Y driver DIAG pins, Z endstop X/Y and bed soak;
  CLI overrides set them, and `--from-manifest` restores them so a rebuilt bundle
  reproduces the original `printer.cfg`.
- Restored values that only restate a probe or family default are skipped, so
  later data changes still reach rebuilt bundles; manifests written before those
  blocks existed still load, with the blocks treated as absent.
- One step 1 dropdown covers flying gantry AB/AWD and fixed gantry 4/3/2 Z; AWD emits
  `generic_cartesian` carriages with `axis:` plus four XY steppers, and the Mellow
  Flyboard FLY407ZG is the first nine-driver board; Klipper parses and loads AWD in CI.
- Toolhead wiring: traditional cable, CAN (native or U2C + power feed) or USB + power harness; `wiring` in `manifest.json`.
- `manifest.json` starts with `schema_version` (currently 1), documented in
  `docs/DATA_MODEL.md` with a consumer example; `MANIFEST_SCHEMA_VERSION` in
  `generate.py` is the single place to bump, and only for breaking changes.
- `docs/HARDWARE.md` is generated from the data by `tools/build_compat.py` and
  covers printers (bed sizes, revisions, leveling), mainboards with every
  firmware option, toolhead boards with their firmware, the compatibility
  matrix, the adapters, probes and homing, all 46 toolhead designs with their
  extruder and hotend options, and the 42 mechanical components; `--check`
  and `tests/test_compat_page.py` fail when it falls behind.
- `tools/check_sources.py` checks provenance: every `sources[]` entry in
  `data/*.json` is fetched (21 URLs) or must exist as a reference file (41
  files), failing on 404/410, network errors and unlisted bot blocks; hosts
  that block automated requests need a reason in
  `tools/source_link_allowlist.json`. `source-links.yml` runs it weekly.

## Bugs / known gaps

- None failing. The Actions form is static: it cannot hide fields that don't
  apply, and a bad `build_area` string only fails once the generator runs.
- Klipper loading proves configs are accepted, not that pins exist or values are sane.
- The compatibility page only covers boards, toolheads and adapters; probes,
  designs and firmware options are still only in `--list` and the JSON data.

## Next step

AWD runs on the Flyboard only: add `x1`/`y1` driver roles to Octopus, Spider, M8P and
Kraken from their generic configs, then finish the 9- and 10-driver boards (Mellow Fly 9,
FYSETC Spider King) with sourced pin maps.
