# PROGRESS

Updated: 2026-12-07

## Tech stack

- **Generator:** Python 3.10–3.12, standard library only: `generate.py` (CLI) plus
  `corexycfg/` (`model.py`, `geometry.py`, `render.py`, `validate.py`) over the JSON
  catalogs in `data/` (printers, boards, toolheads, designs, components, probes, …).
- **Guided form:** static `docs/` (vanilla JS, no build step) running the same
  generator in the browser through Pyodide 0.27.7; hosted on GitHub Pages.
- **GitHub Actions:** `generate.yml`, `generate-advanced.yml`, `test.yml`
  (4 OS × 3 Python), `browser-tests.yml`, `live-smoke.yml`, `source-links.yml`; every action is pinned by commit SHA and Dependabot proposes weekly bumps.
- **Tests:** `unittest` 392 tests (8 skip without Klipper env vars, 1 with them) and Playwright 147 tests (131 run, 16 Android generation/offline skip; all 131 pass here, 2026-12-07).
- **Local setup:** one clone, `G:\Projects\corexy-klipper-config-gen`; the duplicate `voron-config-gen` was deleted 2026-12-07. `KLIPPER_DIR=G:\Projects\klipper` (pinned `e6c3e65`) runs the 7 parse tests, and `bash tools/host_check.sh` inside WSL `Ubuntu-24.04` (Python 3.12, `arm-none-eabi-gcc`) passes every stage including the `klippy` loader, which native Windows cannot run.

## What works

- 864-bundle `--matrix` generates with 0 errors, 360 AWD; 18 boards, 21 firmware
  options, 24 toolhead boards, 46 designs, 8 probes, 6 adapters, two printers.
- `tests/golden/` pins four full configs byte-for-byte (CAN, BLTouch, AWD, sensorless).
- `--explain` prints a JSON reason; the form uses it to open the step that rejected the build.
- `schemas/` holds a generated schema per catalog (types, required keys, no unknown
  keys); tests validate the data and `gen_schemas.py --check` catches drift.
- `run_current` above 80% of the driver rating or a motor's rated current warns; X/Y/Z pick a
  catalog NEMA 17 (1.5–2.8 A, 1.8°/0.9°) or a custom rating; six HT motors carry `chamber_rated`
  (a 42 mm Phytron to 80 °C, SIBOOR's Class H 185 °C with no public ambient, given the 60 °C
  allowance; a MOONS MS17HD6P4200 covers 50 °C but warns at 60 °C). The extruder driver uses the
  lower of the component and motor currents; LGX/LGX Lite (0.6 A), Volcano, Rapido 2 UHF and
  Slice Mosquito hotends and Slice/TDK thermistors are selectable.
- CAN adapters only for CAN toolheads on boards without native CAN (11 native, 7 need one), recorded in the bundle and rejected for USB/direct.
- Hotend fan per design; boards from BTT, FYSETC, MKS, Mellow, LDO and Isik's Tech;
  every STM32 toolhead names its bootloader, clock and CAN pins from vendor docs.
- Guided form saves selections in the URL (`#s=…`) and `localStorage`, restores across
  reloads and falls back on retired ids. AWD needs x1/y1; the toolhead step shows the
  accelerometer, axes_map and firmware. Advanced mode and the CLI expose the same Z drive,
  motion, geometry and frame-fit flags; `docs/sw.js` caches the shell and Pyodide for offline use.
- The validator rejects off-bed points, zero-area QGL corners and duplicate/collinear Z positions; `--strict` exits 1 while `REPLACE_WITH` values remain.
- Every bundle's `VERIFY.md` lists leveling coordinates, powered-off pin checks, `ACCELEROMETER_QUERY` before `SHAPER_CALIBRATE`, and a `--from-manifest` command.
- `tests/test_variables.py` audits every flag's consumption, docs and acceptance by the
  form, Actions and `--from-manifest`; fields/keys round-trip and 6,000+ combinations render.
- Actions form: 25 inputs (GitHub's limit), one `XxYxZ` `build_area`, adapter, fan, RGB.
- Klipper parses every config and `klippy` loads all 864 bundles and 24 toolhead boards with
  per-chip dictionaries on x86_64/arm64/armv7; `KLIPPER_REQUIRE_LOAD` fails skipped loads.
  Pinned at `e6c3e65`, v0.14.0 floor, weekly master watch; `test_reference_parity.py` holds the rest.
- `generate.py --from-manifest` rebuilds a bundle from its own manifest, rejecting an
  unknown `schema_version` and retired ids; it restores pins, offsets, DIAG pins, Z endstop,
  bed soak, geometry, frame measurements and overrides to `out/<config-name>`, skipping restored defaults.
- Step 1 offers AB/AWD on flying-gantry and fixed-bed profiles, with fixed-gantry 2/3/4 Z;
  other bed sizes derive QGL/Z-tilt corners. AWD emits `generic_cartesian` carriages with
  `axis:` on twelve boards; eight-driver boards reuse E0 and need a toolhead. Start macros,
  mesh and bed soak live in `essential_macros.cfg`; a physical Z switch homes at bed centre.
- `WIRING_AND_BOM.md` per bundle: bed parts (an AC SSR, fuse and wire sized for the selected mains) plus the 24 V wattage/MOSFET check, fuses and wire, 24 V (or 24 + 48 V) HV-rated supplies, a BOM, pins and the toolhead link. Optional `FRAME_FIT.md` checks measured frame outer/inner sizes in X/Y/Z, rail travel, gantry cuts, per-toolhead clearance and wall-mounted chamber equipment; external items such as a CPAP blower are recorded but not counted.
- The plan adds the PSU mains inlet current and fuse, sizes supplies at the 80 % load rule
  (250–1000 W) and warns when bed and supplies exceed a typical branch; thermistor, pulley and
  filament choices reach printer.cfg; enclosure and X/Y motor location are one choice.
- `manifest.json` carries `schema_version` (currently 1), the accelerometer assumption, the optional frame measurements and the Klipper commit plus data hash, documented in `docs/DATA_MODEL.md`.
- `docs/HARDWARE.md` is generated by `tools/build_compat.py`: printers, boards and firmware, AWD,
  the 24 V bed wattage per BED output, toolheads, the matrix, adapters, probes, designs, components, thermistors, 13 motor vendors, sources and the check date.
- `tools/check_sources.py` fetches every `sources`, `source` and `temperature_source`
  link or reference file, failing on 404/410 and network errors; blocked hosts need an
  allowlist reason; weekly, 101 URLs and 49 files today.

## 2026-12-07 privacy pass

- History rewritten with `git-filter-repo`: no commit carries the personal
  profile path or the gmail identity, and commits use the GitHub noreply only.
  `.env` and key material are ignored.
- `AGENTS.md` 5 states these identity and private-data rules for every session.

- Actions re-pinned 2026-12-08 to their current majors: `checkout` v7.0.1, `setup-python` and
  `setup-node` v7.2.0, `upload-artifact` v7.0.2, `setup-qemu` v4.4.0, plus `@playwright/test`
  1.65.2. `tests/test_github.py` now requires a 40-hex SHA plus a version comment on every
  `uses:` line in every workflow and every `action.yml`/`action.yaml` anywhere in
  the tree (dependency and cache directories skipped), rather than on one literal
  `upload-artifact` line; local `./` references are exempt (no composite action
  exists here yet).
  Cross-platform, browser, Klipper floor, live-smoke and Pages runs are green on `6894b5f`.

- The weekly `klipper-latest.yml` master-drift run opens or comments on one tracking issue when
  it fails and closes it on the next green run, so a red Monday cannot pass unnoticed;
  `tests/test_github.py` fails if that alerting is removed.

## Bugs / known gaps

- 48 V maps TMC5160 on Kraken, Leviathan, Octopus Pro, Manta M8P, Octopus Max EZ,
  Super8/Pro, Spider 2.2/3.0 X/Y (v3.0 M1/M2), Spider King X/X2/Y (55 V) and Super 8 HV (all eight);
  a board version can override supply, so Spider 1.x rejects 48 V.
- The Actions form can't hide inapplicable fields; Klipper loading proves configs load, not that pins exist (pins are parity-checked, documented variants exempt).
- Motor ratings are vendor continuous values; check an unusual motor against its label. Fysetc Spider/King/v3.0 and MKS Monster8 publish no BED current, so plans state 10 A. The Slice 450 thermistor is end-of-life; it stays as a labeled legacy choice, not a current recommendation.
- `printer.cfg` uses the lower of the hotend rating and its thermistor limit (104GT-2 and 104NT reach 300 °C, Klipper's Generic 3950 table stops at 250 °C) and warns when they differ, so no config is emitted above its sensor.
- Scope is one job: render a bundle from the catalogs, proven by Klipper's parser and `klippy`
  (`tests/test_klipper_*.py`); never re-implement Klipper, a slicer, firmware builder, host UI
  or calibration suite. Also not built: an extruder-current override (the LGX/LGX Lite/Sherpa
  0.6 A cap is documented policy), a generated frame/cut list and a structural endorsement of 2020/2040; the frame fit check only compares measured openings, travel, toolhead clearance and chamber equipment envelopes, with no structural sizing, mounting layout, airflow/heater sizing or electronics layout.

## Next step

Next: add the beginner field-help pass and the bring-up/tuning split; the frame fit check is measured-input only.

## 2026-12-08 rule scope

- `AGENTS.md` now states that the shared rules cover every CNCTrix repository,
  present and future; the canonical copy is `AGENTS-TEMPLATE.md` in
  `CNCTrix/CNCTrix`, and a repo may add rules but never weaken them.

## 2026-12-08 local artifacts cleared

- `node_modules/`, `.cache/`, `out/`, `test-results/` and every `__pycache__`
  were removed so the checkout matches GitHub exactly; reinstall with
  `npm install` and let the pyodide cache rebuild on the next run.

## 2026-12-08 Python suite runs in WSL

- Ubuntu 24.04 (WSL2) has pytest 7.4.4, numpy 1.26.4 and matplotlib 3.6.3.
- `python3 -m pytest tests -q` -> **387 passed, 11 skipped, 0 failed** (13 s).
- With `KLIPPER_DIR=/mnt/g/Projects/klipper` -> **394 passed, 4 skipped,
  exit 0**: the skip guard is satisfied and 7 tests that sleep otherwise run.
- The 4 remaining skips also need `KLIPPER_DICTS`; this Klipper checkout has
  no `dict/` directory, so they stay skipped rather than failing.
- The Playwright browser tests (`npm run test:browser`) were not run: the
  browser binaries are not installed.

## 2026-12-08 Browser suite runs in WSL

- Playwright 1.65.2, Chromium (Chrome for Testing 159) and WebKit 27.2 are
  installed for the default user under `~/.cache/ms-playwright`; system libraries came
  from `npx playwright install --with-deps`. `node_modules` is installed
  (`npm ci`), and `test-results/` + `playwright-report/` are gitignored.
- `npm run test:browser` -> **131 passed, 16 skipped, 0 failed**, exit 0,
  1.3 min. Per project: desktop-chromium 49/49, iphone-webkit 48 + 1 skipped,
  android-chromium 34 + 15 skipped.
- Every skip is a deliberate guard: 15 generation tests run only on
  `desktop-chromium` and `iphone-webkit` (android repeats desktop's engine),
  and the service-worker offline test runs on `desktop-chromium` only.
- Trap 1: the config starts its server with `python`, which Ubuntu lacks;
  package `python-is-python3` supplies it. Trap 2: `playwright install` as
  root caches browsers in `/root`, invisible to the login user - install as the
  user that runs the suite.

## 2026-12-08 direction: prebuilt machines, catalog as the source

- This repo ships **2 printer profiles** (`flying_gantry`, moving bed) and 4
  golden configs. `klipper-machine-catalog` holds **101** machine records: 98
  `stock-board-capable`, 3 `open`; 90 cartesian and **11 corexy** (Voron 2.4
  350, Voron Trident, Sovol SV08, Creality Ender 6 and CR30, Tronxy X5SA family,
  Two Trees Sapphire). Klipper's own `config/` carries **228** `.cfg` files.
- Path agreed: bridge the catalog into `data/printers.json` starting with the
  corexy subset, validate every imported record against
  `schemas/printers.schema.json`, and keep the 4 golden configs byte-stable so
  existing output cannot drift while profiles are added.
- Then use Klipper's 228 configs as a parser regression corpus, which is the
  cheapest way to find config forms this generator mishandles.

## 2026-12-08 Klipper config corpus harness

- `tools/corpus_check.py` runs upstream Klipper's `config/` tree through two
  readers: this repo's `corexycfg.validate._parse_sections` and Klipper's own
  `klippy.configfile.ConfigFileReader` as the oracle. `tools/corpus_baseline.json`
  records the outcome for all 228 files; `tests/test_klipper_corpus.py` fails if a
  config that parsed before stops parsing, or if the corpus grows without the
  baseline being refreshed (6 tests, ~3 s, skips cleanly with no checkout).
- Result: **project reader 223 ok / 5 failed, Klipper 228 ok / 0 failed**.
- The 5 failures are one classified form, `duplicate-section`, all merged by
  Klipper because its parser uses `RawConfigParser(strict=False)`:
  `generic-duet3-6hc.cfg`, `generic-duet3-6xd.cfg`,
  `generic-ldo-leviathan-v1.2.cfg`, `sample-glyphs.cfg`, `sample-lcd.cfg`. The
  strictness is deliberate for *generated* configs (`test_klipper_parse` asserts
  no repeated section), so if the generator ever ingests a user config it needs a
  lenient mode rather than a relaxed default.
- Also measured across the corpus: 107 files repeat an option inside one section
  (Klipper merges last-wins; the project reader keeps both and models no
  precedence), 10 files carry jinja2 inside `gcode:` macro bodies (opaque to both
  readers), 0 files use `[include ...]`, and 2 placeholders (`example.cfg`,
  `example-extras.cfg`) have no sections at all.

## 2026-12-08 machine catalog imported

- `tools/import_catalog.py` turns `klipper-machine-catalog/printers/*.json` into
  `data/machines.json`: **101 machines** (90 cartesian, 11 corexy; 98
  stock-board-capable, 3 open; 101 with a pin map), validated by the generated
  `schemas/machines.schema.json`, mirrored into `docs/data/`, and `--check`
  fails when stale, like `gen_schemas.py --check`.
- Deliberately not merged into `data/printers.json`: those two entries are
  parametric templates (motion defaults, 250/300/350 geometry); catalog records
  are per-vendor with pins. Mapping one onto a template needs gantry corners,
  probe points and a park position the catalog lacks, and guessing homes wrong.
- Caveat: `creality-cr30-2021` publishes `z = 20000000` mm, a sentinel for a
  continuous belt printer; store as published, special-case it, never emit a
  20 km axis. Nothing consumes the file yet: wiring it up touches
  `corexycfg/model.py` and `generate.py`.

## 2026-12-08 the setup form is live

- GitHub Pages was never enabled (`has_pages: false`), so the README's
  `https://cnctrix.github.io/corexy-klipper-config-gen/` had always 404'd, and
  Pages on a private repo needs a paid plan (`422`). This repository is now
  **public** (the other five stay private; secret scanning and push protection
  on, the machine's account name removed from this file first).
- Source `main` / `/docs`, legacy build, HTTPS enforced, build `built` in 24 s.
  URL, assets, `data/*.json` and `corexycfg/*.py` all 200; the form boots in
  Chromium (Pyodide via jsDelivr, wizard at step 1/4, no console errors), and
  `live-smoke.yml` fired on `pages-build-deployment` and passed.
