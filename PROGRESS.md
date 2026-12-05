# PROGRESS

Updated: 2026-12-05

## Tech stack

- **Generator:** Python 3.10–3.12, standard library only: `generate.py` (CLI) plus
  `corexycfg/` (`model.py`, `geometry.py`, `render.py`, `validate.py`) over JSON catalogs
  in `data/` (printers, boards, toolheads, designs, components, probes, adapters, mains,
  thermistors).
- **Guided form:** static `docs/` (vanilla JS, no build step) running the same
  generator in the browser through Pyodide 0.27.7; hosted on GitHub Pages.
- **GitHub Actions:** `generate.yml`, `generate-advanced.yml`, `test.yml`
  (4 OS × 3 Python), `browser-tests.yml`, `live-smoke.yml`, `source-links.yml`;
  every action is pinned by commit SHA and Dependabot proposes weekly bumps.
- **Tests:** `unittest` (371 tests, 8 skipped without Klipper env vars) and Playwright (144 tests; 129 run, 15 Android generation/offline tests skip).

## What works

- 864-bundle `--matrix` generates with 0 errors, 360 AWD; 18 boards, 21 firmware
  options, 24 toolhead boards, 46 designs, 8 probes, 6 adapters, two printers.
- `tests/golden/` pins four full configs byte-for-byte (CAN, BLTouch, AWD, sensorless).
- `--explain` prints a JSON reason; the form uses it to open the step that rejected the build.
- `schemas/` holds a generated schema per catalog (types, required keys, no unknown
  keys); tests validate the data and `gen_schemas.py --check` catches drift.
- `run_current` above 80% of the driver rating or a motor's rated current warns; X/Y/Z
  pick a catalog NEMA 17 (1.5–2.8 A, 1.8° or 0.9°, 400 steps for 0.9°) or a custom rating; six HT models carry `chamber_rated`, including a 42 mm Phytron rated to 80 °C ambient and SIBOOR's Class H 185 °C motor with no published ambient; no-ambient Class H uses a 60 °C allowance; a standard motor's published ambient range also applies (MOONS MS17HD6P4200 covers 50 °C but warns at 60 °C); the extruder driver uses the lower of the component recommendation and the selected motor's current. Mainstream MOONS/BTT motors, Bondtech LGX/LGX Lite with Bondtech Klipper gearing and 0.6 A, E3D Volcano, Phaetus Rapido 2 UHF, Slice Mosquito and Slice/TDK thermistors are selectable.
- CAN adapters only for CAN toolheads on boards without native CAN (11 native, 7
  need one), recorded in the bundle and rejected for USB/direct.
- Hotend fan per design; boards from BTT, FYSETC, MKS, Mellow, LDO and Isik's Tech;
  every STM32 toolhead names its bootloader, clock and CAN pins from vendor docs.
- Guided form saves selections in the URL (`#s=…`) and `localStorage`, restores
  across reloads and falls back on retired ids. AWD needs x1/y1; the toolhead
  step shows the accelerometer, axes_map and firmware, and the assistant answers
  accelerometer questions. Advanced mode and the CLI expose the same Z drive,
  motion and geometry flags; `docs/sw.js` caches the shell and Pyodide for offline use.
- The validator rejects off-bed points, zero-area QGL corners and duplicate/collinear Z positions; `--strict` exits 1 while `REPLACE_WITH` values remain.
- Every bundle's `VERIFY.md` lists leveling coordinates, powered-off pin checks,
  `ACCELEROMETER_QUERY` before `SHAPER_CALIBRATE`, and a `--from-manifest` command.
- `tests/test_variables.py` audits every flag's consumption, docs and acceptance by the
  form, Actions and `--from-manifest`; fields/keys round-trip and 6,000+ combinations render.
- Actions form: 25 inputs (GitHub's limit), one `XxYxZ` `build_area`, adapter, fan, RGB.
- Klipper parses every config and `klippy` loads all 864 bundles and 24 toolhead
  boards with accelerometers, axes_map and per-chip dictionaries on x86_64/arm64/armv7;
  `KLIPPER_REQUIRE_LOAD` fails skipped loads. Cloned at `e6c3e65`, v0.14.0 floor, weekly
  master watch; `test_reference_parity.py` holds every other pin.
- `generate.py --from-manifest` rebuilds a bundle from its own manifest, rejecting an
  unknown `schema_version` and retired ids; it restores pins, offsets, DIAG pins, Z
  endstop, bed soak, geometry and overrides to `out/<config-name>` without `--out`,
  skipping restored defaults so later data still reaches rebuilt bundles.
- Step 1 offers AB/AWD on flying-gantry and fixed-bed profiles, with fixed-gantry
  2/3/4 Z; other bed sizes derive QGL/Z-tilt corners. AWD emits `generic_cartesian`
  carriages with `axis:` on twelve boards; eight-driver boards reuse E0 and need a
  toolhead. Start macros, mesh and bed soak live in `essential_macros.cfg`; a physical
  Z switch homes at the bed centre (`[safe_z_home]`) unless custom X/Y is chosen.
- `WIRING_AND_BOM.md` per bundle: bed parts (an AC SSR, fuse and wire sized for the
  selected mains) plus the 24 V wattage/MOSFET check, fuses and wire, 24 V (or 24 + 48 V)
  HV-rated supplies, a BOM, pins and the toolhead link.
- The plan adds the PSU mains inlet current and fuse, keeps supplies at the 80 % load rule
  (250–1000 W sizes), and warns when the bed and supplies exceed a typical branch; thermistor,
  pulley and filament choices reach printer.cfg; the motor section combines enclosure and X/Y location in one choice, with a chamber temperature, clearing inside the chamber on a published ambient range or the 60 °C Class H allowance and asking for measured motor air when the motors are mounted outside.
- `manifest.json` carries `schema_version` (currently 1), the accelerometer assumption and the Klipper commit plus data hash, documented in `docs/DATA_MODEL.md`.
- `docs/HARDWARE.md` is generated by `tools/build_compat.py`: printers, boards and firmware, AWD,
  the 24 V bed wattage per BED output, toolheads, the matrix, adapters, probes, designs, components, thermistors, 13 motor vendors, sources and the check date.
- `tools/check_sources.py` fetches every `sources`, `source` and `temperature_source`
  link or reference file, failing on 404/410 and network errors; blocked hosts need an
  allowlist reason; weekly, 101 URLs and 49 files today.

## Bugs / known gaps

- 48 V maps TMC5160 on Kraken, Leviathan, Octopus Pro, Manta M8P, Octopus Max EZ,
  Super8/Pro and Spider X/Y; Spider King and Super8 HV still need maps.
- The Actions form can't hide inapplicable fields; Klipper loading proves configs load, not that pins exist (pins are parity-checked, documented variants exempt).
- Motor ratings are vendor continuous values; check an unusual motor against its label. Fysetc Spider/King/v3.0 and MKS Monster8 publish no BED current, so plans state 10 A. The Slice 450 thermistor is end-of-life; it stays as a labeled legacy choice, not a current recommendation.
- `printer.cfg` uses the lower of the hotend rating and its thermistor limit (104GT-2 and 104NT reach 300 °C, Klipper's Generic 3950 table stops at 250 °C) and warns when they differ, so no config is emitted above its sensor. Left open: the LGX/LGX Lite/Sherpa 0.6 A recommendation caps a faster motor with no override, and no extruder-motor dimensional fit is checked (sizes live in names, not data).

## Next step

Next: measure one board for `Measured` and run `VERIFY.md` leveling on a non-Voron build.
