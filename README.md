# corexy-klipper-config-gen

## Start here

**[Open the setup form](https://cnctrix.github.io/corexy-klipper-config-gen/)** — works on iPhone, Android, Chromebook, Windows, Mac and Linux.

It asks a few simple questions and gives you four files to copy onto your printer,
plus an optional separate file of essential start macros. You do not need to understand Klipper to use it.

- **Basic mode** (default): printer type, bed size, mainboard, probe. Four short steps.
- **Advanced mode**: tick the box in the form to also choose custom bed/build sizes, Z drive and motion limits, measured leveling geometry, board versions, firmware, toolhead design, extruder, hotend, motor, part-cooling fan, hotend fan, LEDs, CAN adapter, probe pins, homing method and macros.

> **Important:** the files are ready to install, but you still need a computer to copy them to the printer, flash firmware and calibrate. Never power motors or heaters until `VERIFY.md` is complete.

## What it supports

- Two printer layouts: flying gantry with fixed bed, or fixed gantry with rising bed
- 250/300/350 mm bed presets or any custom size
- Eighteen mainboards, twenty-four toolhead electronics boards, 46 mechanical toolhead designs
- Eight probe types, including BLTouch, Beacon, Cartographer, no-probe and stall homing
- A 101-machine catalog in `data/machines.json` (90 cartesian, 11 corexy) with boards
  and pin maps, imported from the catalog repository; it is data today, not yet a
  generation path
- Full details are in the sections below and in [`docs/FIELD_GUIDE.md`](docs/FIELD_GUIDE.md)

## Using it from a phone vs a computer

| Task | Phone | Computer |
| --- | --- | --- |
| Read the README and docs | Yes | Yes |
| Generate a bundle with the Actions form | Yes | Yes |
| Download the bundle artifact | Yes | Yes |
| Run the Python CLI directly | Only through Codespaces | Yes |
| Edit `data/*.json` to add hardware | No | Yes |
| Run tests / `--matrix` | No | Yes |
| Copy `printer.cfg` to the Klipper host | No | Yes |
| Flash firmware and find serial/CAN IDs | No | Yes |
| Calibrate and verify on the printer | No | Yes |

### What you can do on a mobile device

- Open the repository in the GitHub iOS/Android app or a mobile browser and read
  all documentation and generated examples.
- Run the generator through **Actions → Generate Configuration Bundle → Run
  workflow**. The form exposes the same choices as the CLI: printer (including
  the generic profiles), custom bed and one build-area field (`XxYxZ`),
  mainboard, toolhead electronics (including the USB-to-CAN adapter),
  mechanical design,
  components (including the hotend fan and RGB), probe and XY/Z homing. This
  is the interactive path on a phone. GitHub limits workflows to 25 inputs,
  so advanced probe-pin/offset, Z-drive, motion-limit and measured-geometry
  overrides live in the guided web form, CLI or Advanced workflow rather than
  this simple Actions form.
- Download the finished bundle as a zip artifact to your phone's Files app.
- On the guided web form, tap the **?** beside any field for a short, plain-language
  explanation on the same page. A link leads to the full field guide if needed.
- Open a Codespace from the **Code** tab and type CLI commands in the browser.
  This works, but the editor is cramped on a phone — it is an emergency option,
  not the normal way to use it.

### What does **not** work on a mobile device

- Tapping a `.py` file in the repo does nothing; GitHub displays code but does
  not execute Python in the repository page. Use the guided web form instead.
- Editing `data/*.json` to add new hardware is impractical on a phone.
- Copying the bundle into `~/printer_data/config/`, flashing MCU firmware,
  finding `/dev/serial/by-id/` or CAN UUIDs, and running calibration commands
  all need a terminal on the printer host. An SSH app on a tablet can do some of
  this, but it is awkward.

### Using a PC (the normal full workflow)

A computer does everything a phone can, plus the generation and installation
steps a phone cannot manage comfortably:

1. Open a terminal in the project folder (clone the repo first if needed).
2. List every option: `python generate.py --list`.
3. Generate locally with the full CLI, for example:

   ```powershell
   python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
     --toolhead btt_ebb36_42_can_v1_2 --connection can `
     --toolhead-design stealthburner --probe inductive `
     --xy-homing endstop --z-homing probe --out out/my-printer
   ```

4. Review the generated `printer.cfg`, `essential_macros.cfg` (when enabled),
   `FIRMWARE.md`, `VERIFY.md`, `WIRING_AND_BOM.md` and `manifest.json`.
5. Copy `printer.cfg` and `essential_macros.cfg` into `~/printer_data/config/`
   on the Klipper host; `printer.cfg` includes the macros file.
6. Build and flash Klipper/Katapult firmware for each MCU using `FIRMWARE.md`.
7. Fill the remaining placeholders (serial/CAN IDs, thermistors, Z-endstop XY).
8. Run `FIRMWARE_RESTART`, `STATUS` and the checks in `VERIFY.md`.
9. Calibrate probe offset, PID, rotation distances, bed mesh, input shaper and
   pressure advance, then configure your slicer.
10. Optional on a PC: edit `data/*.json` to add hardware, run
    `python3 -m pytest tests -q`, or generate the full 864-bundle
    matrix with `python generate.py --matrix`.

You can also trigger the Actions form from a PC, but the local CLI is faster and
gives access to every option at once.

**In short:** generation is mobile-capable through the GitHub Actions form;
editing the generator, running its tests, installing the files and commissioning
the printer are computer work. See
[Run it now](#run-it-now) for the direct links.

## Platform support

| Platform | How to use it |
| --- | --- |
| Windows | Local CLI (`python generate.py ...`) with Python 3.10+, or either browser form |
| macOS | Local CLI, or either browser form |
| Linux desktop | Local CLI, or either browser form |
| Raspberry Pi / Raspberry Pi OS | Local CLI — pure Python, no compiled dependencies, works on ARM Linux |
| iPhone / iPad | Guided web form or GitHub Actions form in Safari/Chrome; no native Python CLI |
| Android phone/tablet | Guided web form or GitHub Actions form in Chrome; CLI possible with Termux but not required |
| Chromebook | Guided web form or GitHub Actions form in Chrome; Linux environment can also run the CLI |

The generator uses only the Python standard library and `pathlib`, so file paths
adapt to each operating system. The `/dev/serial/by-id/` strings you see in the
generated `printer.cfg` are Klipper values for the **printer's Linux host**, not
paths used by the generator itself.

Automated CI runs the full test suite and a smoke generation on **Ubuntu,
Ubuntu ARM, macOS and Windows** with Python 3.11 and 3.12, plus Python 3.10 on
Linux, via [`.github/workflows/test.yml`](.github/workflows/test.yml). Raspberry
Pi uses the same Linux/ARM code path. A Playwright workflow runs the browser
form under **Chromium desktop, iPhone/WebKit emulation and Android/Pixel
emulation**. The browser form requires a modern browser with JavaScript
and WebAssembly (current Safari, Chrome, Edge or Firefox); very old browsers are
not supported.

The form installs a service worker: after one online visit that generates a
config (which downloads the Pyodide runtime), it opens and generates again with
no network. The cached copy is refreshed on the next online load.

## Automatic checks

Before anything is called ready, GitHub runs:

- **Spec audit** — asserts documented hardware facts (NEMA 14 pancake = 200 steps, printer Z-motor counts, bed/Z geometry, probe list, CAN capability)
- **Python tests** — 416 tests (405 passed, 11 skipped) covering generation, compatibility pairs, probes,
  homing, references, schemas, the machine catalog, the Klipper corpus and web-form
  assets
- **Compatibility page drift check** — `tools/build_compat.py --check` fails when `docs/HARDWARE.md` falls behind `data/*.json`
- **Catalog schemas** — `tools/gen_schemas.py --check` fails when `schemas/*.schema.json` is stale, and the tests validate every catalog, so a mistyped key or wrong type fails instead of being ignored
- **Source link check** — `tools/check_sources.py` fetches every `sources[]` URL in `data/*.json` and fails on 404/410 or a network error, and requires every reference file to exist; hosts that block automated requests need a reason in `tools/source_link_allowlist.json`. Runs weekly (Mondays) and on demand via [`.github/workflows/source-links.yml`](.github/workflows/source-links.yml)
- **Klipper config parser** — parses every `--matrix` bundle plus every toolhead, connection, design, component, probe and homing choice with Klipper's own `ConfigFileReader` on Linux, and fails on repeated sections or options
- **Klipper config loader** — builds a protocol dictionary for every mainboard MCU and every toolhead chip, then loads all 864 `--matrix` bundles and every toolhead board through `klippy` in batch mode, so requirements a syntax parse cannot see (such as `axis:` on a `generic_cartesian` carriage) fail CI
- **Golden bundles** — the four bundles in `tests/golden/` must stay byte-identical, so
  output cannot drift while profiles are added
- **Klipper config corpus** — 228 upstream configs through this reader and through
  Klipper's `ConfigFileReader`; `tools/corpus_check.py` classifies the five only
  Klipper merges (duplicate sections)
- **Machine catalog** — `tools/import_catalog.py --check` fails when
  `data/machines.json` drifts from the catalog repository
- **Browser tests** — the form served exactly like GitHub Pages, in desktop Chromium, iPhone/WebKit and Android/Pixel emulation
- **Cross-platform tests** — Ubuntu, Ubuntu ARM, macOS and Windows
- **Live smoke test** — checks every deployed file on the real Pages URL returns HTTP 200 after each deployment

These exist so a wrong spec or a missing published file fails automatically instead of reaching a user.

## Why a generator

The official [Voron Design](https://github.com/VoronDesign) templates encode
250/300/350 as commented-out alternatives in a single file. This project turns
that data into selectable inputs, adds the firmware settings that differ between
board revisions, and renders only the combination you choose — including custom
bed and build-area dimensions. Research and provenance are in
[`docs/RESEARCH.md`](docs/RESEARCH.md).

## What you get

Every generated bundle contains:

| File | Contents |
| --- | --- |
| `printer.cfg` | Machine configuration: both MCUs, steppers, extruder, TMC drivers, heaters, probe/sensor, fans, RGB, accelerometer, QGL/Z-tilt, safe-Z home and `G32`/`PARK`, plus `[include essential_macros.cfg]` |
| `essential_macros.cfg` | Essential start macros and calibration starters: `PRINT_START` (bed heat and soak, home, level, mesh), `PRINT_END`, `[bed_mesh]` and commented `[input_shaper]` values. Omitted with `--no-starters` |
| `FIRMWARE.md` | MCU, bootloader and clock reference for every controller, driver settings, bed/build area, CAN/USB setup, pin-data sources and compatibility warnings |
| `VERIFY.md` | On-printer commissioning checklist derived from Klipper's Configuration checks, including leveling geometry, a `--from-manifest` rebuild command and acceptance checks |
| `WIRING_AND_BOM.md` | Wiring and bill of materials from the same selections: bed heater (AC/SSR or DC) with its supporting parts, 24 V supply budget and a separate 48 V driver rail where the board's HV sockets carry HV-rated drivers, every mainboard connection, the toolhead board, USB, USB-to-CAN or direct-wiring link, and a bill of materials |
| `FRAME_FIT.md` | Optional measured fit check when frame, toolhead or chamber equipment dimensions are supplied: frame outer/inner opening in X/Y/Z, rail travel and gantry cut lengths against the selected bed, build area, per-toolhead clearance, and PTC heater, filter, fan or CPAP blower space. A planning check, not a cut list or mounting layout |
| `manifest.json` | Every selection, all warnings, and the exact values you still need to supply |

Copy `printer.cfg` and, if present, `essential_macros.cfg` into your Klipper
config directory. The other four files are reference material for setup,
verification and wiring.

## Run it now

Tap the link you want — it opens the setup directly:

- **[Start the guided setup](https://cnctrix.github.io/corexy-klipper-config-gen/)** — step-by-step form, runs in your browser, downloads the bundle.
- **[Open the GitHub Actions generator](https://github.com/CNCTrix/corexy-klipper-config-gen/actions/workflows/generate.yml)** — tap **Run workflow**, choose your options, download the artifact.
- **[Open the advanced generator](https://github.com/CNCTrix/corexy-klipper-config-gen/actions/workflows/generate-advanced.yml)** — paste any full CLI options string.
- **[Open Codespaces](https://github.com/CNCTrix/corexy-klipper-config-gen/codespaces)** — browser terminal with Python ready.
- **[Field guide](https://github.com/CNCTrix/corexy-klipper-config-gen/blob/main/docs/FIELD_GUIDE.md)** — explanations of every option.

No further steps here — the links above are the entry points.

### Guided web form (GitHub Pages)

The [`docs/`](docs/) folder contains a phone-friendly step-by-step form. It
uses Pyodide to run the **same Python generator** in your browser — nothing is
uploaded, and custom bed/build-area values work. The first load downloads the
Pyodide runtime, so it needs an internet connection once.

The form walks through: printer → bed size → mainboard → probe →
review → download. In Advanced mode it also asks about print-head electronics,
toolhead parts and custom settings. Every field has a **?** button that shows a short explanation on
the same page, with a link to the full [`docs/FIELD_GUIDE.md`](docs/FIELD_GUIDE.md)
if you want more detail. The form never navigates away or loses your progress:
the address bar always holds a link to your current choices, so a refresh, a
closed tab or a link sent to someone else reopens the same configuration.
Unknown or retired options in an old link fall back to the defaults.

AWD is offered only when the chosen mainboard has second X and Y driver roles
(`x1`/`y1` in the pin data). The board step shows the same `direct` or
`toolhead board required` label as [`docs/HARDWARE.md`](docs/HARDWARE.md); on an
eight-driver board the form adds the toolhead wiring step and will not generate
until a toolhead board is chosen.

**Hosting:** GitHub Pages is configured from the `/docs` folder. Open
`https://cnctrix.github.io/corexy-klipper-config-gen/`.
The same folder can also be hosted on any static host (Netlify, Cloudflare
Pages, Vercel, or a local `python -m http.server` for testing).

## How to use it

1. Run `python generate.py --list` to see every printer, revision, bed preset,
   mainboard, firmware option, toolhead board, mechanical design, component and
   probe you can select.
2. Choose your printer family, bed size and build area. `--bed` accepts the
   250/300/350 presets or any custom millimetre value; `--build-x/y/z` override
   travel independently of the bed. A bed size other than 250/300/350 derives
   the QGL or Z-tilt geometry from the dimensions you enter instead of a preset
   table, so the same two printer families cover non-Voron frames.
3. Choose a mainboard, its variant and firmware option.
4. Choose the X, Y and Z motors with `--x-motor`, `--y-motor` and `--z-motor`
   (`python generate.py --list` shows the ids), or pass the rated current from
   the motor label with `--x-rated-current`, `--y-rated-current` or
   `--z-rated-current`. The generator warns when a board's `run_current` is
   above the motor's rating; it never changes `run_current` itself. Motors marked
   `(HT)` are chamber-rated for enclosed printers; the enclosure warning clears
   only when both X/Y motors publish an ambient rating that covers the chamber
   temperature set with `--chamber-temp`.
5. Add a toolhead electronics board with `--toolhead`, `--toolhead-variant` and
   `--connection can|usb` if you have one on the print head. With CAN on a
   mainboard that has no native CAN bus, add `--can-adapter`.
6. Add a mechanical toolhead design with `--toolhead-design` and, optionally,
   `--extruder`, `--hotend`, `--motor`, `--fans`, `--hotend-fan` and `--rgb`.
7. Choose a probe with `--probe` and, if needed, override its pins and offsets.
8. Generate the bundle with `--out <folder>`.
9. Rebuild later with `python generate.py --from-manifest out/<name>/manifest.json`.
   Add `--explain` to a rejected run to print a JSON `reason:` line naming the
   step and values that did not fit.
   if the pin data or firmware notes change; the manifest records what was chosen.
   Add `--gantry-corners`, `--z-positions` or `--level-points` to bake measured
   leveling values into that rebuild, or the frame measurement flags
   (`--frame-inner-x/y`, `--toolhead-width/depth` and the rest) to add or update
   the fit check. Other selection flags passed alongside `--from-manifest` are
   rejected rather than silently ignored.
10. Follow [`docs/HOST_SETUP.md`](docs/HOST_SETUP.md): install Klipper and a web UI,
   flash firmware for each MCU, find serial IDs/CAN UUIDs and copy the bundle into
   `~/printer_data/config/`.
11. Fill the placeholders listed at the top of `printer.cfg` and in `manifest.json`.
12. Run `FIRMWARE_RESTART` and `STATUS`, then work through `VERIFY.md` before
    homing or heating.
13. Calibrate: probe, PID, rotation distances, bed mesh, input shaper and pressure
    advance. Set your slicer to call the generated `PRINT_START`/`PRINT_END`.
14. To support new hardware, edit the JSON files in `data/` and regenerate — see
    [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md).

## Quick start

### On a phone — tap a link

These are real links that work on iOS and Android:

- **[Open the guided generator](https://cnctrix.github.io/corexy-klipper-config-gen/)** — a step-by-step form that runs the generator in your browser and gives you the bundle to download.
- **[Run the GitHub Actions form](https://github.com/CNCTrix/corexy-klipper-config-gen/actions/workflows/generate.yml)** — choose every option in GitHub's form and download the finished bundle.
- **[Advanced generator workflow](https://github.com/CNCTrix/corexy-klipper-config-gen/actions/workflows/generate-advanced.yml)** — paste any full CLI argument string for options the simple form omits (probe pin/offset overrides, unusual revision/bed pairs).
- **[Field guide](https://github.com/CNCTrix/corexy-klipper-config-gen/blob/main/docs/FIELD_GUIDE.md)** — plain-language explanation of every option.
- **[Host setup guide](https://github.com/CNCTrix/corexy-klipper-config-gen/blob/main/docs/HOST_SETUP.md)** — what to do with the files after you download them.

The terminal commands below are for a **computer**. They are plain text in a code
block — they are not clickable links and cannot run on a phone.

### On a computer — terminal commands

```powershell
# See all options
python generate.py --list

# Basic installable bundle
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 --out out/basic

# Custom bed and build area
python generate.py --printer flying_gantry --bed 400 `
  --build-x 420 --build-y 400 --build-z 300 `
  --board octopus_v1_1 --out out/custom

# Any CoreXY frame, with measured leveling geometry
python generate.py --printer flying_gantry --bed 400 `
  --build-x 420 --build-y 380 --build-z 350 `
  --gantry-corners "-50,-10;470,440" `
  --level-points "60,30;60,330;360,330;360,30" `
  --board octopus_v1_1 --out out/my-printer

# CAN toolhead board
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --toolhead btt_ebb36_42_can_v1_2 --connection can --out out/can

# USB toolhead board
python generate.py --printer moving_bed --bed 300 --board manta_m8p_v1_1 `
  --toolhead ldo_nitehawk_sb --connection usb --out out/usb

# Full mechanical toolhead build
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --toolhead btt_ebb36_42_can_v1_2 --connection can `
  --toolhead-design stealthburner --extruder clockwork2 --hotend dragon_hf `
  --motor nema14_pancake_20 --fans dual_5015 --rgb sb_3 --out out/stealthburner

# XY stall homing with a probe for Z
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --xy-homing sensorless --xy-diag-x ^PC1 --xy-diag-y ^PC2 `
  --probe inductive --out out/sensorless

# Physical XY endstops with a physical Z endstop
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --xy-homing endstop --z-homing endstop --out out/endstops

# BLTouch or Beacon
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --toolhead mellow_sht36_v3 --connection can --probe bltouch --out out/bltouch
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --probe beacon --out out/beacon

# Every mainboard/geometry combination, and the test suite
python generate.py --matrix --out out/matrix
python3 -m pytest tests -q
```

Requires Python 3.10+. No third-party packages.

## Command-line options

| Group | Options |
| --- | --- |
| Machine | `--printer`, `--revision`, `--bed`, `--build-x`, `--build-y`, `--build-z`, `--gantry-corners`, `--z-positions`, `--level-points` |
| Motion | `--z-rotation-distance`, `--z-gear-ratio`, `--max-velocity`, `--max-accel`, `--max-z-velocity`, `--max-z-accel`, `--square-corner-velocity` |
| Frame fit (optional) | `--frame-outer-x`, `--frame-outer-y`, `--frame-outer-z`, `--frame-inner-x`, `--frame-inner-y`, `--frame-inner-z`, `--rail-travel-x`, `--rail-travel-y`, `--gantry-x`, `--gantry-y`, `--toolhead-clearance`, `--toolhead-width`, `--toolhead-depth`, `--chamber-item`, `--extrusion-width`, `--frame-margin` |
| Motion motors | `--x-motor`, `--y-motor`, `--z-motor`, `--x-rated-current`, `--y-rated-current`, `--z-rated-current` |
| Mainboard | `--board`, `--variant`, `--firmware` |
| Toolhead electronics | `--toolhead`, `--toolhead-variant`, `--connection`, `--can-adapter` |
| Mechanical toolhead | `--toolhead-design`, `--extruder`, `--hotend`, `--motor`, `--fans`, `--hotend-fan`, `--rgb` |
| Probe/sensing | `--probe`, `--probe-pin`, `--probe-control-pin`, `--probe-x-offset`, `--probe-y-offset` |
| Homing | `--xy-homing endstop\|sensorless`, `--z-homing endstop\|probe`, `--xy-diag-x`, `--xy-diag-y`, `--z-endstop-x`, `--z-endstop-y` |
| Power and wiring | `--bed-power ac\|dc`, `--bed-watts`, `--hotend-watts`, `--psu-voltage 24\|48`, `--mains <id>`, `--xy-motor-mount chamber\|outside` |
| Output/testing | `--list`, `--out`, `--from-manifest`, `--no-starters`, `--bed-soak`, `--matrix`, `--fail-on-errors`, `--strict`, `--explain`, `--version` |

`--toolhead-clearance` takes `name,left,right,front,back[,height]` in millimetres, measured from the nozzle to each carriage edge with the fans, probe and cable chain fitted; repeat it for each toolhead. `--chamber-item` takes `name,wall,width,depth,height[,quantity]`, where wall is `left`, `right`, `front`, `rear`, `floor`, `ceiling` or `external`; repeat it for a PTC heater, filter, fan, CPAP blower or other equipment. Wall items add their protrusion to the required opening, while external items are recorded but not counted inside the chamber.

`--mains` names the wall supply the build will run on, so the AC bed parts and the PSU note match it: `na_120_60` (default), `na_240_60`, `eu_230_50`, `jp_100_50`, `jp_100_60`, `tw_110_60`, `kr_220_60`, `br_127_60` (see `--list`). The bed wattage is taken as the heater's rating at that voltage.

Build variables: `--enclosed` says the printer lives in an enclosure, and `--chamber-temp <°C>` gives the chamber's peak air temperature (-20–100). The default `--xy-motor-mount chamber` clears the warning when both X/Y motors publish an ambient rating covering that temperature. A chamber-rated Class H motor that publishes no ambient rating gets a documented 60 °C engineering allowance; above 60 °C it warns, because insulation class alone is not an ambient rating. `--xy-motor-mount outside` declares that the motors sit outside the heated volume, for example on rails extended through the chamber wall, so the chamber check does not apply: measure the air at the motors and keep it within their rating. Supplies are always sized at the 80 % load rule. `--bed-thermistor <id>` writes a real `[heater_bed] sensor_type` instead of the placeholder, `--xy-pulley 16|20` sets the XY `rotation_distance` for the pulley you actually have (20T is the profile default), and `--filament 1.75|2.85` sets `filament_diameter` (default 1.75 mm). `--list` prints the thermistor ids.

## Mainboards and firmware

| Board | MCU / bootloader / clock | Confidence |
| --- | --- | --- |
| BigTreeTech Octopus V1.1 | STM32F446 / 32KiB / 12MHz, STM32F429 / 32KiB / 8MHz | verified |
| BigTreeTech Octopus Pro V1.0 | STM32F446 / 32KiB / 12MHz, STM32F429 / 32KiB / 8MHz, STM32H723 / 128KiB / 25MHz | verified |
| BigTreeTech Octopus Pro V1.1 | STM32H723 / 128KiB / 25MHz | verified |
| LDO Leviathan V1.2 | STM32F446 / 32KiB / 12MHz | verified |
| BigTreeTech Manta M8P V1.0 | STM32G0B1 / 8KiB / 8MHz | verified |
| BigTreeTech Manta M8P V1.1 | STM32G0B1 / 8KiB / 8MHz | verified |
| BigTreeTech Manta M8P V2.0 | STM32H723 / 8KiB / see board documentation | verified |
| BigTreeTech Kraken | STM32H723Z6 / 128KiB / 25MHz | verified |
| Fysetc Spider | STM32F446 / 32KiB / 12MHz | verified |
| BigTreeTech Octopus Max EZ | STM32H723 / 128KiB / 25MHz | verified |
| Makerbase (MKS) Monster8 V1.0 | STM32F407 / 48KiB / 8MHz | verified |
| Makerbase (MKS) Monster8 V2.0 | STM32F407 / 48KiB / 8MHz | verified |
| Mellow Super 8 HV | STM32F407 / 32KiB / 8MHz | verified |
| Mellow Fly-Super8 | STM32F407 / 32KiB / 8MHz | verified |
| Mellow Fly-Super8 Pro (H723) | STM32H723 / 128KiB / 25MHz | verified |
| Fysetc Spider v3.0 | STM32F446 / 32KiB / 12MHz | verified |
| FYSETC Spider King | STM32F407 / 32KiB / 8MHz | verified |
| Mellow Fly 9 (Flyboard FLY407ZG) | STM32F407 / 32KiB / 8MHz | verified |

## Toolhead wiring

Three wiring paths are supported, chosen by whether `--toolhead` names a board:

| Wiring | How it works | What you need |
| --- | --- | --- |
| Traditional | The extruder, hotend heater and thermistor, fans, probe and LEDs are wired to the mainboard | One cable bundle to the toolhead; the mainboard supplies the extruder driver |
| CAN | The toolhead board is an extra MCU on the CAN bus | Native CAN, or a USB-to-CAN adapter such as a BTT U2C, plus a power feed to the toolhead |
| USB | The toolhead board is an extra MCU over USB | A USB data cable plus the toolhead's power harness |

CAN carries data only and USB carries data and logic power only: both still need a power feed for the heater, fans and motors. With a toolhead board the mainboard supplies only X, Y and the Z drivers, so a five-driver board runs the moving-bed printer and a four-driver board runs it when the bed uses two Z motors (`--z-motors 2`, or the choice in step 1 of the web form). The two motors sit centre-left and centre-right, so `Z_TILT_ADJUST` corrects left/right tilt only, the bed is still levelled with a full `BED_MESH_CALIBRATE` mesh, and front/back tramming is mechanical. The choice is recorded as `wiring` in `manifest.json` (`direct`, `can` or `usb`).

### Printer types and XY drive

Step 1 has one dropdown covering every combination: flying gantry with AB motors
(two XY drivers, 4 Z) or AWD (four XY motors, 4 Z), and a fixed gantry with a moving
bed using 4, 3 or 2 Z motors, each in AB or AWD. The CLI equivalents are `--xy-drive ab|awd` and
`--z-motors 2|3|4`; the choice is recorded in `manifest.json` as `xy_drive` and
`z_motors`.

AWD renders `kinematics: generic_cartesian`, so it needs Klipper **v0.14.0 or newer**,
the first release with generic Cartesian kinematics and `[lis3dh]`; that release is
also the oldest the floor job loads every bundle against. Wired X and Y endstops (one DIAG pin per motor is not
enough) and a board with four XY driver slots. The Mellow Fly 9 (Flyboard FLY407ZG)
covers 4 XY + 4 Z + E with nine drivers. The Octopus V1.1/Pro, Spider, Manta M8P and
Kraken only have eight driver sockets, so there the second X and Y motors take the
E0/E1 sockets (or the spare Motor4/S4 socket) and the extruder must run on a
toolhead board; the generator requires one for those boards. The Octopus Max EZ
and FYSETC Spider King have ten drivers, so AWD uses spare sockets and keeps the
extruder on the mainboard. Each
`[carriage ...]` declares its `axis`, which Klipper's generic kinematics requires.

## Toolhead electronics boards

- **BigTreeTech:** EBB36/42 CAN V1.0, EBB36/42 CAN V1.1, EBB36/42 CAN V1.2, EBB SB2209 CAN (RP2040), EBB SB2240/SB2209 CAN V1.0, EBB36 GEN2 V1.0, EBB42 GEN2 V1.0, EBB SB2209 USB V1.0, Hermit Crab CAN
- **FYSETC:** FYSETC SB CAN Toolhead, FYSETC SB Combo V2, FYSETC H36 Combo V2, FYSETC H42 Combo V1.0
- **LDO:** Nitehawk-SB, Nitehawk-36, Nitehawk-SB V2
- **Mellow:** FLY SB2040 V1/V2, FLY SB2040 PRO, FLY SB2040 PRO V3, FLY SHT36 V3, FLY SHT36 PRO, FLY SHT36 V2, FLY SHT36 LIS3DH, FLY SHT36/42 V1

A second `[mcu toolhead]` section is emitted with `canbus_uuid` or `serial`, and
the extruder, fans, probe, LEDs and accelerometer are mapped onto that MCU.
See [`data/toolheads.json`](data/toolheads.json).

### USB-to-CAN adapters

When the selected toolhead board uses CAN but the mainboard has no native CAN
bus (for example the Fysetc Spider), the form's print-head step asks for a
USB-to-CAN adapter. `--can-adapter` selects the same thing from the CLI:

- **BigTreeTech:** U2C V2.1
- **Mellow (FLY):** FLY-UTOC 1, FLY-UTOC 3
- **FYSETC:** UCAN
- **Isik's Tech:** PiCAN, ToqueCAN

The adapter connects the host's USB port to the CAN bus, so it is documented in
`printer.cfg`, `FIRMWARE.md` and `VERIFY.md` but has no Klipper section. Boards
with native CAN are never offered one. See [`data/can_adapters.json`](data/can_adapters.json).

## Mechanical toolheads and components

`--toolhead-design` selects one of 46 designs. Component selections set
extruder gear ratios and rotation distances, hotend temperature limits and
thermistors, motor step angles and currents, part-cooling fan counts, the
hotend fan size (Stealthburner/Afterburner 4010, Dragon Burner 3010, A4T 2510)
and RGB chain counts.
The default extruder motor is a **NEMA 14 pancake** (36 mm face, 20 mm body,
1.8° / 200 steps), which is what most Stealthburner, Clockwork 2, Galileo,
Orbiter and LGX Lite toolheads use. NEMA 17 options remain for custom builds.
These are editable starting values; verify them against the parts you fitted.
The catalog also includes verified mainstream additions: MOONS' MS17HD6P4200
motion motors; BIGTREETECH 42-40 and MOONS' 14HK2406N extruder motors; the
Bondtech LGX; E3D Volcano, Phaetus Rapido 2 UHF and Slice Engineering Mosquito
hotends; and the legacy Slice Engineering 450 and TDK NTCG104 thermistors. Selecting a part
the chosen toolhead design does not list raises a fitting warning rather than
silently claiming compatibility.
See [`data/toolhead_designs.json`](data/toolhead_designs.json) and
[`data/toolhead_components.json`](data/toolhead_components.json).

## Bed leveling and probing

`flying_gantry` uses `QUAD_GANTRY_LEVEL` with four Z motors and offers `ab` or
`awd` XY drives. `moving_bed` uses `Z_TILT_ADJUST` with two, three or four Z
motors and also offers `ab` or `awd`. Presets keep their measured Voron tables;
any custom bed or overridden build area derives the gantry corners, Z positions
and probe points from the build dimensions. Probe points are kept on the bed
when travel limits are larger. Measure the result
before leveling, or supply it directly with `--gantry-corners`, `--z-positions`
and `--level-points` (recorded in `manifest.json`). The
`[bed_mesh]` starter is calculated from the bed, build limits and probe offsets
so the probe stays over the bed, with the probe count set from the mesh size; it
is omitted when no Z probe is fitted. `PRINT_START` heats and soaks the bed first, then homes, levels and runs
`BED_MESH_CALIBRATE` while the bed is still at temperature. The soak length is
the `variable_soak` value in `[gcode_macro PRINT_START]` (120 s by default). Set
it when generating with `--bed-soak SECONDS` (it lives in the Essential Start
Macros section of the form), change `variable_soak` later in
`essential_macros.cfg`, or pass `SOAK=` from the slicer for one print.

Probe options:

| `--probe` | Klipper section | Notes |
| --- | --- | --- |
| `inductive` | `probe` | Digital switch probe on a mainboard or toolhead-board pin. |
| `klicky` | `probe` | Same Klipper section as an inductive probe; offsets depend on the mount. |
| `tap` | `probe` | Nozzle-contact switch; offsets are usually near zero but must be measured. |
| `bltouch` | `bltouch` | Requires a sensor pin (with pull-up) and a control pin. |
| `beacon` | `beacon` | Connects by USB serial; no MCU pin. Measure offsets and trigger distance. |
| `cartographer` | `cartographer` | Connects by USB serial or CAN. Set homing_retract_dist to 0 on Z. |
| `none` | none | No Z probe at all: Z homes on the physical endstop and X/Y on their endstops. The probe and bed-mesh sections are omitted. |
| `sensorless` | none | No Z probe, with TMC StallGuard for X/Y and the physical Z endstop. Requires real diag pins and SGTHRS tuning. |

## Homing options

X and Y can home with physical endstops (`--xy-homing endstop`, the default) or
with TMC StallGuard sensorless homing (`--xy-homing sensorless`). Sensorless mode
emits active `virtual_endstop` settings, DIAG pins, `driver_SGTHRS` (TMC2209/2240)
or `driver_SGT` (TMC5160), a `HOME_SEQ` macro that homes one axis at a time, and
warnings until real pins and thresholds are supplied via `--xy-diag-x/--xy-diag-y`.

Z homes with the selected probe by default (`--z-homing probe`). Switch, BLTouch,
Beacon and Cartographer probes set `endstop_pin: probe:z_virtual_endstop` on
`[stepper_z]`. If you have a physical Z endstop, choose `--z-homing endstop` to
keep `position_endstop` and the board's Z endstop pin. Selecting the
`sensorless`/no-probe option forces this automatically. Beacon and Cartographer
additionally set `homing_retract_dist: 0`.

`G32` and the starter `PRINT_START` run one commissioning sequence in every
mode: home X/Y (`G28` for endstops, the generated `HOME_SEQ` macro for stall
homing, which homes Y, moves clear, pauses, then homes X), move to the bed
centre, home Z, level the bed (`QUAD_GANTRY_LEVEL` or `Z_TILT_ADJUST`), then home
Z once more so the leveling offset is referenced to the probe or switch.
`PRINT_START` maps the mesh after that sequence.

The generated `[safe_z_home]` always moves to the bed centre by default, for
probe homing and for a physical Z endstop. Refine `home_xy_position` if the
probe sits far from the nozzle, or pass `--z-endstop-x/--z-endstop-y` with the
measured switch position when the switch is not under the centre. The final Z
re-home is then a plain `G28 Z0` that returns to the probe, switch or centre.

Probe offsets are starting values — run `PROBE_CALIBRATE`. Sensorless thresholds
must be tuned with `SET_TMC_FIELD`; see
[Klipper's sensorless homing guide](https://www.klipper3d.org/TMC_Drivers.html#sensorless-homing).

## Compatibility checking

The generator validates every selection and reports warnings rather than blocking
the build:

- Extruder/hotend choices not supported by the selected toolhead design
- Fan setup differing from the design's typical configuration
- Hotend fan differing from the size the design normally uses
- A CAN toolhead on a mainboard without native CAN and no USB-to-CAN adapter
- Toolhead electronics board physically unmapped to the chosen design
- Build area larger or smaller than the bed (non-positive build sizes are rejected)
- CAN capability, Z-motor count, driver variants and derived pin data
- Placeholder serials/UUIDs and sensorless-homing tuning requirements

Warnings appear in the CLI output, `printer.cfg`, `FIRMWARE.md`, `VERIFY.md`, `WIRING_AND_BOM.md` and
`manifest.json`. `tests/test_compatibility.py` renders every pair of
mainboard × toolhead board, design × mainboard, design × toolhead board and
component × design.

## Host setup

[`docs/HOST_SETUP.md`](docs/HOST_SETUP.md) walks through Klipper and Mainsail/Fluidd
installation, firmware flashing, USB/CAN device discovery, filling placeholders,
first start, calibration and slicer configuration.

## Layout

```
generate.py              CLI
corexycfg/
  model.py               data loading, selection resolution, validation
  render.py              printer.cfg, essential_macros.cfg, FIRMWARE.md, VERIFY.md and WIRING_AND_BOM.md generation
  geometry.py            bed, gantry and leveling geometry
  validate.py            structural and compatibility checks
data/
  printers.json          printer families, revisions, geometry tables
  boards.json            mainboard pins, firmware options, CAN capability
  toolheads.json         toolhead electronics boards
  toolhead_designs.json  mechanical designs and designer credits
  toolhead_components.json  extruders, hotends, motors, fans, RGB
  motion_motors.json     X/Y/Z stepper motors and their rated currents
  motor_vendors.json     motor manufacturers and their NEMA lineups (reference)
  probes.json            probe/sensor definitions
  machines.json          101 prebuilt machines (imported catalog, not yet used)
  can_adapters.json      USB-to-CAN adapters
  thermistors.json       bed and hotend thermistors
  mains.json             wall supplies
schemas/                 generated JSON schemas, one per catalog
tools/                   import_catalog, corpus_check, build_compat, gen_schemas,
                         check_sources, sync_docs, klipper_dicts, accel_check,
                         host_check.sh, clone_klipper.sh
reference/               downloaded upstream configs (provenance only)
docs/
  index.html             guided phone-friendly form (GitHub Pages entry point)
  app.js                 Pyodide runner and step logic
  sw.js                  offline cache for the form
  data/, corexycfg/      runtime copy of the catalogs and generator, kept in sync
                         by tests/test_web_form.py
  styles.css             mobile layout
  RESEARCH.md            sources, firmware matrix, risks
  DATA_MODEL.md          schema and extension guide
  HOST_SETUP.md          installation and commissioning guide
  HARDWARE.md            generated hardware page: printers, boards, firmware,
                         toolheads, adapters, probes, designs, components
tests/                   pytest suite, golden bundles and Playwright browser tests
.github/workflows/
  test.yml               cross-platform suite (Linux, ARM, macOS, Windows)
  browser-tests.yml      Playwright: desktop Chromium, iPhone WebKit, Android
  klipper-floor.yml      parse and load every bundle against a pinned Klipper
  klipper-latest.yml     same against Klipper master (scheduled drift check)
  source-links.yml       weekly source URL check; source-links-pr.yml on demand
  live-smoke.yml         every published Pages file returns HTTP 200
  generate.yml           browser/iOS form that runs the generator and uploads a bundle
  generate-advanced.yml  paste any full CLI argument string
.devcontainer/
  devcontainer.json      Python Codespaces environment
out/                     generated bundles (git-ignored)
README.md, LICENSE, .gitignore
```

## What each link is for

| Link | What it contains / when to use it |
| --- | --- |
| [`data/printers.json`](data/printers.json) | Printer families, revisions and per-size X/Y/Z geometry tables. Edit to add a printer or preset. |
| [`data/boards.json`](data/boards.json) | Mainboard pin maps, firmware options, variants and CAN capability. Edit to add a mainboard. |
| [`data/toolheads.json`](data/toolheads.json) | Toolhead electronics pin maps, drivers and connection modes. |
| [`data/toolhead_designs.json`](data/toolhead_designs.json) | Mechanical designs with designer links, licences and typical BOM notes. |
| [`data/toolhead_components.json`](data/toolhead_components.json) | Extruder/hotend/motor/part-cooling fan/hotend fan/RGB starting values with sources. |
| [`data/probes.json`](data/probes.json) | Probe definitions, section names, offsets and sources. |
| [`data/can_adapters.json`](data/can_adapters.json) | USB-to-CAN adapters for mainboards without native CAN. |
| [`docs/RESEARCH.md`](docs/RESEARCH.md) | Where every value came from: upstream URLs, firmware matrix, compatibility risks. |
| [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) | Field-by-field schema and instructions for adding hardware. |
| [`docs/HOST_SETUP.md`](docs/HOST_SETUP.md) | End-to-end host, firmware, CAN, calibration and first-print guide. |
| [`docs/HARDWARE.md`](docs/HARDWARE.md) | Generated hardware reference: printers and bed sizes, mainboards with every firmware option and AWD support, toolhead boards and their firmware, the board x toolhead matrix, USB-to-CAN adapters, probes and homing, all toolhead designs with their extruder/hotend options, the mechanical components, the motor vendors and their lineups, each mainboard's first source, and the date of the last weekly source check. Regenerate with `python tools/build_compat.py`. |
| [`reference/`](reference/) | Downloaded upstream configs (Klipper, Voron Design, BTT, Mellow, LDO, FYSETC). Reference only — do not hand-edit. |
| [`tests/`](tests/) | Unit, compatibility, probe, homing and variables-audit tests (every flag, data key and manifest field); run with `python3 -m pytest tests -q`. |
| [`.github/workflows/generate.yml`](.github/workflows/generate.yml) | GitHub Actions form that runs the generator from a browser/iOS and uploads the bundle as an artifact. |
| [`.devcontainer/devcontainer.json`](.devcontainer/devcontainer.json) | Codespaces Python environment for running the CLI interactively in a browser. |
| [`docs/index.html`](docs/index.html) | Guided step-by-step web form that runs the generator in your browser with Pyodide. |
| [`LICENSE`](LICENSE) | GPL-3.0 licence for this repository. |

## Things to confirm on your machine

- MCU serials/CAN UUIDs and the real Z-endstop XY location
- DIAG pins and StallGuard thresholds if XY sensorless homing is selected
- Thermistor types not supplied by a selected hotend
- Probe mount offsets and trigger height
- Extruder and Z rotation distances, PID values
- Input-shaper frequencies and pressure advance
- Second part-cooling fan wiring where the design has two fans
- Toolhead endstop pins, which are emitted as commented alternatives

These depend on the physical build and wiring. The generator does not guess them,
and structural validation cannot replace on-printer checks.

## Recognition

Credit and thanks go to:

- [Voron Design](https://github.com/VoronDesign) for the original CoreXY printer
  designs, configuration templates and mechanical toolheads that underpin the
  flying-gantry and moving-bed families supported here.
- [Klipper](https://www.klipper3d.org/) for the firmware and its example/sample
  configuration files.
- Every toolhead designer linked below, and
  [Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads) for
  the curated design list.

This project does not redistribute their CAD or STL files. Follow each link for
models, BOMs and licence terms.

## Toolhead design credits

| Design | Designer / project | Link | Licence |
| --- | --- | --- | --- |
| A4T | DW-Tas / Armchair Heavy Industries | [project](https://github.com/Armchair-Heavy-Industries/A4T) | CC BY-NC-SA 4.0 |
| A5T (5015 variant) | Community remix (no single canonical upstream); Goliath A5T / MakerWorld remixes | [project](https://makerworld.com/en/models/2599437) | see project |
| A4T v2 | DW-Tas | [project](https://github.com/DW-Tas/A4Tv2) | see project |
| Afterburner | Voron Design | [project](https://github.com/VoronDesign/Voron-Afterburner) | GPL-3.0 |
| Angry | Shamoon78 | [project](https://github.com/Shamoon78/Angry_Tool_Head) | see project |
| AntHead | PrintersForAnts | [project](https://github.com/PrintersForAnts/AntHead) | see project |
| Archetype | Armchair Heavy Industries | [project](https://github.com/Armchair-Heavy-Industries/Archetype) | see project |
| Banantis | jakub874 | [project](https://github.com/jakub874/Banantis) | see project |
| Burninator | The-Duke-96 | [project](https://github.com/The-Duke-96/Burninator) | see project |
| Calamity | lukeslaboratory | [project](https://github.com/lukeslaboratory/Calamity-Toolhead) | see project |
| Crown Cooler | sneakytreesnake | [project](https://github.com/sneakytreesnake/CrownCooler) | see project |
| DK's Monolith | Kizime123 | [project](https://github.com/Kizime123/DKs-Monolith-Toolhead) | see project |
| DownDraft | Voron Design | [project](https://vorondesign.com/voron_downdraft) | see project |
| Dragon Brick | robwaldhauser | [project](https://github.com/robwaldhauser/Dragon-Brick) | see project |
| Dragon Burner v8 | chirpy2605 (community; credits MapleLeafMakers) | [project](https://github.com/chirpy2605/voron/tree/main/V0/Dragon_Burner) | see project |
| EVA | EVA-3D project | [project](https://main.eva-3d.page) | see project |
| Fibre Steam | tristanmcpherson | [project](https://github.com/tristanmcpherson/fibresteam_wiki/tree/main) | see project |
| Fibre Stream | community remix (Printables) | [project](https://www.printables.com/model/1219174-fiberstream-toolhead) | see project |
| Gustav | RCI-Nicket | [project](https://github.com/RCI-Nicket/Gustav-Railway-Toolhead) | see project |
| Hypernova | Hyperdrive Design | [project](https://hyperdrivedesign.com/products/Hypernova/hypernova_bedsligers/) | commercial |
| Jabberwocky | LDO / Fabreeko listing | [project](https://www.fabreeko.com/collections/ldo/products/jabberwocky-toolhead-and-extruder-designed-for-filament-changers) | commercial |
| Mailbox | chirpy2605 | [project](https://github.com/chirpy2605/voron/blob/main/V0/Mailbox) | see project |
| Mantis | Armchair Heavy Industries | [project](https://github.com/Armchair-Heavy-Industries/Mantis-Xol) | see project |
| Micro Saul2 | community (Printables) | [project](https://www.printables.com/model/524765-micro-saul2) | see project |
| Mini Afterburner | Voron Design | [project](https://github.com/VoronDesign/Voron-0/tree/Voron0.1) | GPL-3.0 |
| Mini Aftersherpa | PrintersForAnts | [project](https://github.com/PrintersForAnts/Mini-AfterSherpa) | see project |
| Mini Stealthburner | Voron Design | [project](https://github.com/VoronDesign/Voron-0/tree/Voron0.2r1) | GPL-3.0 |
| Mini Stealthdort | community (Printables) | [project](https://www.printables.com/model/252586-mini-stealthdort) | see project |
| Omniburner | community (Printables) | [project](https://www.printables.com/model/854317-omniburner-universial-mini-stealthburner-for-most) | see project |
| Rapid Burner | chirpy2605 | [project](https://github.com/chirpy2605/voron/tree/main/V0/Rapid_Burner) | see project |
| Rainbow Dragon | chirpy2605 | [project](https://github.com/chirpy2605/voron/tree/main/V0/Rainbow_Dragon) | see project |
| Reaper | APDMachine | [project](https://github.com/APDMachine/Reaper) | see project |
| Rx | community (MakerWorld) | [project](https://makerworld.com/en/models/2816460-rx-toolhead-v5-using-bambu-h2s-a1-gear-hotend) | see project |
| Spartacus | community (Printables) | [project](https://www.printables.com/model/745412-spartacus-the-toolhead) | see project |
| Stealthburner | Voron Design | [project](https://github.com/VoronDesign/Voron-Stealthburner) | GPL-3.0 |
| StovePipe | chirpy2605 | [project](https://github.com/chirpy2605/voron/blob/main/V0/StovePipe) | see project |
| Stormbreaker | Gr33n5murf | [project](https://github.com/Gr33n5murf/Stormbreaker-Toolhead) | see project |
| Takeoff | Kizime123 | [project](https://github.com/Kizime123/Takeoff-Toolhead) | see project |
| The Yokai | community (Printables) | [project](https://www.printables.com/model/1462701-yokai-v35-toolhead) | see project |
| Trinity | WV-design | [project](https://github.com/WV-design/Trinity-toolhead/) | see project |
| UAP | community (Printables) | [project](https://www.printables.com/model/1353685-uap-v6) | see project |
| V4 | community (Printables) | [project](https://www.printables.com/model/1133951-v4-toolhead-ideal-for-mmu-for-sv08-and-any-voron-g) | see project |
| V5 | community (MakerWorld) | [project](https://www.printables.com/model/1285962-v5-toolhead-orbiter-v225-bambulab-edition-for-sv08) | see project |
| Xenomorph | community (Printables) | [project](https://www.printables.com/model/1002270-xenomorph-toolhead-for-sovol-sv08) | see project |
| Xol | DW-Tas / Armchair Heavy Industries | [project](https://github.com/Armchair-Heavy-Industries/Xol-Toolhead) | see project |
| Yavoth | chirpy2605 | [project](https://github.com/chirpy2605/voron/blob/main/V0/Yavoth) | see project |

Component starting values and their sources are in
[`data/toolhead_components.json`](data/toolhead_components.json). Verify all values
against your specific parts and calibrate on the printer.

## Full source and credit index

Every external project, document or designer whose work feeds this generator is
listed here. Where a project has its own licence, follow its link — this repository
does not redistribute CAD/STL files or claim authorship of upstream work.

### Firmware, host and documentation

| Project | What was used | Link |
| --- | --- | --- |
| Klipper | Firmware reference, config/sample files, CANBUS, Config_Reference, Config_checks and calibration guides | [klipper3d.org](https://www.klipper3d.org/) · [config directory](https://github.com/Klipper3d/klipper/tree/master/config) · [CANBUS](https://www.klipper3d.org/CANBUS.html) · [Config checks](https://www.klipper3d.org/Config_checks.html) · [Installation](https://www.klipper3d.org/Installation.html) · [Rotation distance](https://www.klipper3d.org/Rotation_Distance.html) · [Resonance compensation](https://www.klipper3d.org/Resonance_Compensation.html) · [Pressure advance](https://www.klipper3d.org/Pressure_Advance.html) · [FAQ](https://www.klipper3d.org/FAQ.html) · [Multi-MCU homing](https://www.klipper3d.org/Multi_MCU_Homing.html) · [CAN troubleshooting](https://www.klipper3d.org/CANBUS_Troubleshooting.html) |
| Katapult | Bootloader reference for toolhead/mainboard flashing | [Arksine/katapult](https://github.com/Arksine/katapult) |
| Mainsail | Web UI include stub and host setup reference | [docs.mainsail.xyz](https://docs.mainsail.xyz/) |
| Fluidd | Web UI include stub and host setup reference | [docs.fluidd.xyz](https://docs.fluidd.xyz/) |
| Obico | Orbiter 2.0 configuration reference | [Obico config guide](https://www.obico.io/docs/user-guides/klipper-config/) |
| TMC driver documentation | Sensorless/StallGuard homing reference | [Klipper TMC drivers](https://www.klipper3d.org/TMC_Drivers.html#sensorless-homing) |
| BLTouch documentation | `[bltouch]` section, wiring and calibration | [Klipper BLTouch](https://www.klipper3d.org/BLTouch.html) |
| Beacon documentation | `[beacon]` section, offsets and homing | [Beacon config](https://docs.beacon3d.com/config) |
| Cartographer documentation | `[cartographer]` section, MCU/serial and mesh | [Cartographer setup](https://docs.cartographer3d.com/cartographer-probe/installation-and-setup/software-configuration/klipper-setup/) |
| jlas1 | Klicky probe project | [Klicky-Probe](https://github.com/jlas1/Klicky-Probe) |
| Voron Design | TAP nozzle-contact probe | [Voron-Tap](https://github.com/VoronDesign/Voron-Tap) |

### Printer design templates

| Source | What was used | Link |
| --- | --- | --- |
| Voron Design | Printer configuration templates, geometry tables, revision data, firmware matrix | [GitHub org](https://github.com/VoronDesign) · [configuration docs](https://docs.vorondesign.com/build/software/configuration.html) · [flying-gantry templates](https://github.com/VoronDesign/Voron-2/tree/Voron2.4/firmware/klipper_configurations) · [moving-bed templates](https://github.com/VoronDesign/Voron-Trident/tree/main/Firmware) · [DownDraft](https://vorondesign.com/voron_downdraft) · [V0 / Afterburner / Stealthburner](https://github.com/VoronDesign/Voron-0) |
| Voron community members | Early dual-controller reference config and community-derived pin maps | Credited in `reference/` file headers |

### Toolhead electronics boards

| Source | What was used | Link |
| --- | --- | --- |
| BIGTREETECH EBB repository | EBB36/42 CAN v1.0/v1.1/v1.2, SB2209, SB2240/2209, GEN2 and USB configs | [bigtreetech/EBB](https://github.com/bigtreetech/EBB) |
| Mellow FLY documentation | SB2040 V1/V2, PRO, PRO V3, SHT36 V3/PRO/V2/LIS3DH and SHT36/42 V1 pin maps; Super 8 HV clock and pin notes | [Mellow docs](https://mellow.klipper.cn/en/docs) |
| LDO Motors | Nitehawk-SB, Nitehawk-36 and Nitehawk-SB V2 USB toolboard configs | [Nitehawk-SB](https://docs.ldomotors.com/en/Toolboard/nitehawk-sb) · [Nitehawk-36](https://docs.ldomotors.com/en/Toolboard/nitehawk-36) |
| FYSETC | SB CAN Toolhead, SB Combo V2, H36 Combo V2 and H42 Combo V1.0 configs | [FYSETC_SB_CAN_TOOLHEAD](https://github.com/FYSETC/FYSETC_SB_CAN_TOOLHEAD) · [SB_Combo_V2](https://github.com/FYSETC/SB_Combo_V2) |
| Makerbase (MKS) | Monster8 V1.0 pin map and Voron 2.4 reference config | [MKS-Monster8](https://github.com/makerbase-mks/MKS-Monster8) |
| Klipper sample configs | Hermit Crab CAN and generic EBB mappings | [Klipper config directory](https://github.com/Klipper3d/klipper/tree/master/config) |
| USB-to-CAN adapters | BTT U2C, Mellow FLY-UTOC 1/3, FYSETC UCAN and Isik's Tech PiCAN/ToqueCAN product documentation | [BTT U2C](https://github.com/bigtreetech/U2C) · [Mellow FLY-UTOC](https://mellow.klipper.cn/en/docs/ProductDoc/ExtensionBoard/fly-utoc) · [FYSETC UCAN](https://github.com/FYSETC/UCAN) · [PiCAN](https://docs.isiks.tech/pican/manual/) · [ToqueCAN](https://docs.isiks.tech/toquecan/manual/) |

### Mechanical toolheads and components

The per-design table above covers every project in the curated
[Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads) list plus
the A5T community variant, including projects by DW-Tas / Armchair-Heavy-Industries,
chirpy2605, PrintersForAnts, Voron Design, APDMachine, Gr33n5murf, Kizime123,
RCI-Nicket, robwaldhauser, Shamoon78, sneakytreesnake, The-Duke-96,
tristanmcpherson, WV-design, jakub874, lukeslaboratory, Hyperdrive Design,
LDO/Fabreeko, E3D, Bondtech and the Printables/MakerWorld designers.

| Source | What was used | Link |
| --- | --- | --- |
| SartorialGrunt0 | Curated toolhead design list | [Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads) |
| E3D | V6 and Revo hotend references | [V6](https://e3d-online.com/products/v6-hotend) · [Revo](https://e3d-online.com/products/revo-voron) |
| Bondtech | LGX Lite and BMG extruder references | [LGX Lite](https://www.bondtech.se/product/lgx-lite/) · [BMG](https://www.bondtech.se/product/bmg-extruder/) |
| PrintersForAnts | AntHead and Mini AfterSherpa references | [AntHead](https://github.com/PrintersForAnts/AntHead) · [Mini-AfterSherpa](https://github.com/PrintersForAnts/Mini-AfterSherpa) |
| EVA project | EVA modular toolhead reference | [EVA-3D](https://main.eva-3d.page) |
| Fabreeko / LDO | Jabberwocky toolhead reference | [Fabreeko listing](https://www.fabreeko.com/collections/ldo/products/jabberwocky-toolhead-and-extruder-designed-for-filament-changers) |
| Hyperdrive Design | Hypernova toolhead reference | [Hypernova](https://hyperdrivedesign.com/products/Hypernova/hypernova_bedsligers/) |

### Prior generators and reference projects

| Project | What was learned | Link |
| --- | --- | --- |
| Kanrog | Web generator pattern: toggling commented sections, bed-size changes, multi-MCU | [Kanrog/klipper-config-generator](https://github.com/Kanrog/klipper-config-generator) |
| EduFacturing | Draft-generator approach and its documented limitations | [Klipper Configurator](https://edufacturing.com/en/tools/klipper-configurator/) |
| mjonuschat | Modular include-based configuration structure | [voron-modular-config](https://github.com/mjonuschat/voron-modular-config) |
| 3DPrintRef | Combined BOM/configurator concept | [3dprintref.com](https://3dprintref.com/) |

## Slicer setup

The generated `PRINT_START` macro expects BED and EXTRUDER parameters. In
OrcaSlicer/PrusaSlicer/SuperSlicer, set start G-code to:

```
PRINT_START BED={bed_temperature} EXTRUDER={nozzle_temperature[0]}
```

Adjust the variable names to your slicer, add your purge line, and set `PRINT_END`
as the end G-code.

## Publishing

GitHub Pages serves the `/docs` folder; pushing to `main` updates the live form.
Pages is not available on a private repository without a paid plan, so this
repository is public — the rest of the workspace stays private. The runtime copies in `docs/` must match the root
generator; `tests/test_web_form.py` enforces that.

## License

GPL-3.0 — see [`LICENSE`](LICENSE). Upstream Klipper and Voron Design configuration
files kept in `reference/` are also GPL-3.0; their sources and provenance are
documented in [`docs/RESEARCH.md`](docs/RESEARCH.md). Toolhead designs keep their
own licences, linked in the credits table above.
