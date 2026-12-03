# PROGRESS

Agent rule: keep `PROGRESS.md` under 80 lines. Commit messages include the Codebuff trailer required by `AGENTS.md`.

Updated: 2026-12-03

## Tech stack

- **Generator:** Python 3.10–3.12, standard library only: `generate.py` (CLI) plus
  `corexycfg/` (`model.py`, `geometry.py`, `render.py`, `validate.py`), with JSON
  catalogs in `data/` (printers, boards, toolheads, designs, components, probes, adapters).
- **Guided form:** static `docs/` (vanilla JS, no build step) running the same
  generator in the browser through Pyodide 0.27.7; hosted on GitHub Pages.
- **GitHub Actions:** `generate.yml`, `generate-advanced.yml`, `test.yml`
  (4 OS × 3 Python), `browser-tests.yml`, `live-smoke.yml`, `source-links.yml`.
- **Tests:** `unittest` (219 tests, 9 skipped without Klipper env vars) and
  Playwright (99 tests; 91 run, 8 Android generation tests skip).

## What works

- 900-bundle `--matrix` generates with 0 errors, 270 of them AWD; 18 boards,
  21 firmware options, 24 toolhead boards, 46 designs, 8 probes, 6 adapters,
  and four printer profiles (two Voron presets plus two generic CoreXY).
- CAN adapters are offered only for CAN toolheads on boards without native CAN
  (11 native, 7 need one), recorded in the bundle and rejected for USB/direct.
- Mellow Super 8 HV uses verified Z=Drive2/E=Drive3 pins from Klipper and Mellow.
- Hotend fan choice per design; mainboard/toolhead/design coverage from BTT,
  FYSETC, MKS, Mellow (FLY), LDO and Isik's Tech.
- Guided form saves selections in the URL (`#s=…`) and `localStorage`, restores
  across reloads and falls back on retired ids. AWD needs x1/y1; the toolhead
  step appears when required. Advanced mode exposes Z rotation/gear, motion
  limits and measured leveling geometry; the CLI has the same flags.
- The validator rejects off-bed points, zero-area QGL corners and duplicate or
  collinear Z positions; it warns when points leave the gantry rectangle.
- Actions form: 25 inputs (GitHub's limit) with one `XxYxZ` `build_area` field,
  CAN adapter, hotend fan, RGB and the generic profiles under revision `custom`.
- Klipper's `ConfigFileReader` parses every generated config in CI plus a
  repeated-section check, and `klippy` loads every AWD bundle in batch mode with
  STM32 and RP2040 dictionaries, so a missing carriage `axis:` fails CI.
- `generate.py --from-manifest <bundle>/manifest.json` rebuilds a bundle from its
  own manifest, rejecting an unknown `schema_version` and retired ids; without
  `--out` it writes to `out/<config-name>`.
- The manifest records probe/control pins, offsets, DIAG pins, Z endstop, bed
  soak, geometry and machine overrides; `--from-manifest` restores them.
- Restored values that restate a default are skipped, so later data changes reach
  rebuilt bundles; older manifests without these blocks still load.
- Step 1 covers AB/AWD and fixed-gantry 2/3/4 Z; `custom_flying` and
  `custom_moving` derive QGL/Z-tilt corners, points and Z positions from the
  build dimensions, as does a custom bed or X/Y/Z build override on a preset.
  `--gantry-corners`, `--z-positions` and `--level-points` replace the derived
  values; `--z-rotation-distance`, `--z-gear-ratio` and the motion-limit flags
  replace the profile defaults. Both round-trip through `manifest.json`. AWD emits `generic_cartesian`
  carriages with `axis:` on twelve boards; eight-driver boards reuse the E0 plus
  spare socket, so they need a toolhead and `--matrix` adds a USB EBB.
- Toolhead wiring: traditional cable, CAN (native or U2C + power feed) or USB + power harness; `wiring` in `manifest.json`.
- `manifest.json` starts with `schema_version` (currently 1), documented in
  `docs/DATA_MODEL.md` with a consumer example; `MANIFEST_SCHEMA_VERSION` in
  `generate.py` is the single place to bump, and only for breaking changes.
- `docs/HARDWARE.md` is generated from the data by `tools/build_compat.py`:
  printers, mainboards with every firmware option and direct/toolhead AWD
  support, toolhead boards, the compatibility matrix, adapters, probes and
  homing, 46 designs and 42 components; `--check` and `tests/test_compat_page.py`
  fail when it falls behind.
- `tools/check_sources.py` checks provenance: every `sources[]` entry in
  `data/*.json` is fetched (32 URLs) or must exist as a reference file (49
  files), failing on 404/410 and network errors; hosts that block automated
  requests need a reason in `tools/source_link_allowlist.json`, and
  `source-links.yml` runs it weekly.

## Bugs / known gaps

- None failing. The Actions form is static and cannot hide fields that don't
  apply; its `build_area` format is validated before the generator runs.
- Klipper loading proves configs are accepted, not that pins exist or values are sane;
  derived leveling geometry is an idealised fit, so measure the frame before leveling.
## Next step

Next: validate the derived QGL/Z-tilt geometry and print quality on a real
non-Voron build. The Super 8 HV Z/E mapping is now verified.
