# corexy-klipper-config-gen

A dependency-free Python generator that produces **Klipper `printer.cfg` bundles** for CoreXY printers.

The data model handles two quite different CoreXY layouts through one pipeline:

- **Flying gantry** — 4 Z motors, `QUAD_GANTRY_LEVEL`: flying-gantry CoreXY (REV A, B, C, D, D+)
- **Stationary gantry with a rising bed** — 3 Z motors, `Z_TILT_ADJUST`: moving-bed CoreXY (original, R1, R2)

Both families currently support:

- **Bed sizes:** 250, 300, 350 mm
- **Mainboards:** BTT Octopus V1.1, Octopus Pro V1.0/V1.1, LDO Leviathan v1.2,
  BTT Manta M8P v1.0/v1.1/v2.0, BTT Kraken, Fysetc Spider
- **Toolhead boards:** 20 variants from BTT, Mellow, LDO and FYSETC, each selectable
  in CAN or USB mode where the board supports both. See [`data/toolheads.json`](data/toolheads.json).

> **Safety:** output is a *draft*, not a finished configuration. MCU serials,
> thermistor types, the Z-endstop XY position, probe offset and calibration
> values still require user input and on-printer verification. Wrong pins or
> motor directions can destroy a printer. Read `VERIFY.md` before powering anything.

## Why a generator

The official [Voron Design](https://github.com/VoronDesign) templates encode 250/300/350 as commented-out alternatives in
a single file. This project extracts those values into data files and renders
only the selected combination, while adding the firmware settings that differ
between board variants. Research and provenance are in [`docs/RESEARCH.md`](docs/RESEARCH.md).

## How to use it

1. Run `python generate.py --list` to see every printer revision, bed size, mainboard,
   firmware option and toolhead board you can select.
2. Pick a printer, bed size and mainboard. `--bed` accepts the 250/300/350 presets or
   any custom millimetre value; `--build-x`, `--build-y` and `--build-z` override the
   build area independently of the bed. Add `--toolhead` and `--connection can|usb`
   if you are using a toolhead board.
3. Generate a bundle with `--out <folder>`.
4. Follow [`docs/HOST_SETUP.md`](docs/HOST_SETUP.md) to install Klipper/your UI, flash
   firmware for each MCU, identify serial/CAN devices and calibrate the machine.
5. Open the generated `printer.cfg` and fill in the placeholders listed at the top of
   the file and in `manifest.json`.
6. Open `FIRMWARE.md` and build/flash the correct firmware for the mainboard and,
   if fitted, the toolhead MCU.
7. Work through `VERIFY.md` on the real printer before homing or heating anything.
8. To add or change hardware, edit the JSON files in `data/` and regenerate — see
   [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md).

Use `--probe` to select the sensing hardware; `--probe-pin`, `--probe-control-pin`
and `--probe-x/y-offset` override the defaults.

## Quick start

```powershell
# Show everything that can be selected
python generate.py --list

# Generate one bundle
python generate.py --printer flying_gantry --revision r2_d --bed 300 `
  --board octopus_v1_1 --out out/my-corexy

# Generate a bundle with a CAN toolhead
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --toolhead btt_ebb36_42_can_v1_2 --connection can --out out/my-can-toolhead

# Custom bed and build area (bed 400 mm, travel 420 x 400 x 300 mm)
python generate.py --printer flying_gantry --bed 400 `
  --build-x 420 --build-y 400 --build-z 300 `
  --board octopus_v1_1 --out out/custom-build

# Use a BLTouch or an eddy-current probe
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --toolhead mellow_sht36_v3 --connection can --probe bltouch --out out/bltouch
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --probe beacon --out out/beacon

# Generate a bundle with a mechanical toolhead design and components
python generate.py --printer flying_gantry --bed 300 --board octopus_v1_1 `
  --toolhead btt_ebb36_42_can_v1_2 --connection can `
  --toolhead-design stealthburner --extruder clockwork2 --hotend dragon_hf `
  --motor nema17_1_8 --fans dual_5015 --rgb sb_3 --out out/my-stealthburner

# Generate a bundle with a USB toolhead
python generate.py --printer moving_bed --bed 300 --board manta_m8p_v1_1 `
  --toolhead ldo_nitehawk_sb --connection usb --out out/my-usb-toolhead

# Generate every mainboard/geometry combination (direct-wired toolhead)
python generate.py --matrix --out out/matrix

# Run the test suite
python -m unittest discover -s tests -v
```

Requires Python 3.10+. No third-party packages.

## Output bundle

| File | Contents |
| --- | --- |
| `printer.cfg` | Klipper config with the selected pins, probe/sensor section, bed/build-area limits and leveling method |
| `FIRMWARE.md` | MCU, bootloader and clock reference, driver type, pin-data sources and confidence |
| `VERIFY.md` | Commissioning checklist based on Klipper's Configuration checks |
| `manifest.json` | Selection, validation results and values that still need user input |

The generator intentionally does **not** emit a slicer-specific `PRINT_START`
or `PRINT_END`. Add those after the basic checks pass.

## Supported board variants and firmware

| Board | MCU / bootloader / clock | Confidence |
| --- | --- | --- |
| Octopus V1.1 | F446 / 32 KiB / 12 MHz (F429 / 32 KiB / 8 MHz variant) | verified |
| Octopus Pro V1.0 | F446 or F429 / 32 KiB / 12 or 8 MHz, or H723 / 128 KiB / 25 MHz | verified, user must pick MCU |
| Octopus Pro V1.1 | H723 / 128 KiB / 25 MHz | verified |
| Leviathan v1.2 | F446 / 32 KiB / 12 MHz | **derived**, no official Voron Design template |
| Manta M8P v1.0 / v1.1 | G0B1 / 8 KiB / 8 MHz | verified |
| Manta M8P v2.0 | H723 / 8 KiB | verified, clock not documented upstream |
| Kraken | H723Z6 / 128 KiB / 25 MHz | verified (no Klipper generic file) |
| Spider 1.0/1.1, 2.2 | F446 / 32 KiB / 12 MHz | verified |

### Toolheads

Every board below is selectable with `--toolhead` and, where supported, `--connection can|usb`.

- **BTT:** EBB36/42 CAN v1.0, v1.1, v1.2; EBB SB2209 CAN (RP2040); EBB SB2240/2209 CAN (TMC2209 or TMC2240); EBB36 GEN2; EBB42 GEN2; EBB SB2209 USB; Hermit Crab CAN
- **Mellow:** FLY SB2040 V1/V2, SB2040 PRO, SB2040 PRO V3, SHT36 V3, SHT36 PRO, SHT36 V2, SHT36 LIS3DH
- **LDO:** Nitehawk-SB, Nitehawk-36 (USB)
- **FYSETC:** SB CAN Toolhead, SB Combo V2

The generator emits a second `[mcu toolhead]` section with either `canbus_uuid` or a USB
serial placeholder, moves the extruder, fans, probe and accelerometer onto that MCU, and
adds firmware/CAN setup notes. CAN compatibility warnings are generated when the selected
mainboard has no native CAN or its CAN support is undocumented.

## Probe / sensing options

`--probe` selects one of seven types. Leveling remains `QUAD_GANTRY_LEVEL` for
`flying_gantry` and `Z_TILT_ADJUST` for `moving_bed`; the probe is the sensor used
to measure and home Z.

| `--probe` | Klipper section | Notes |
| --- | --- | --- |
| `inductive` (default) | `[probe]` | Digital switch on a mainboard or toolhead-board pin |
| `klicky` | `[probe]` | Mechanical switch probe; offsets depend on the mount |
| `tap` | `[probe]` | Nozzle-contact switch; offsets usually near zero |
| `bltouch` | `[bltouch]` | Needs sensor and control pins; uses Z virtual endstop |
| `beacon` | `[beacon]` | USB serial device; no MCU pin; Z virtual endstop |
| `cartographer` | `[mcu cartographer]` + `[cartographer]` | USB serial or CAN; Z virtual endstop and zero homing retract |
| `sensorless` | commented TMC StallGuard example | Requires real diag pins and SGTHRS tuning |

`--probe-pin`, `--probe-control-pin`, `--probe-x-offset` and `--probe-y-offset`
override the defaults. Offsets are always starting values — run `PROBE_CALIBRATE`.

## Layout

```
generate.py            CLI
corexycfg/
  model.py             data loading and selection resolution
  render.py            config / notes rendering
  validate.py          structural validation of generated configs
data/
  boards.json          mainboard pin maps, firmware options, CAN capability, variants
  printers.json        geometry tables and revision metadata
  toolheads.json       toolhead pin maps, driver options and connection modes
reference/             downloaded upstream configs (do not hand-edit)
  _extract.py          development helper to parse reference configs
  parsed/              JSON extracts of the reference configs
  toolhead/            toolhead board sample configs and summary helper
docs/
  RESEARCH.md          upstream sources, firmware matrix, findings and risks
  DATA_MODEL.md        schema reference and extension guide
tests/
  test_generator.py    unit tests plus full-matrix render check
  test_toolheads.py    toolhead board tests and full toolhead matrix check
out/                   generated bundles (git-ignored)
```

## What each link is for

| Link | What it contains / when to use it |
| --- | --- |
| [`data/boards.json`](data/boards.json) | Mainboard pin maps, driver settings, firmware options, variants and CAN capability. Edit this to add a mainboard. |
| [`data/printers.json`](data/printers.json) | Printer families, revisions and the 250/300/350 mm geometry tables (X/Y/Z build limits, QGL or Z-tilt). Edit this to add a printer or preset size. |
| [`data/toolheads.json`](data/toolheads.json) | Toolhead electronics pin maps, TMC driver variants, firmware notes and CAN/USB modes. Edit this to add a toolhead board. |
| [`data/toolhead_designs.json`](data/toolhead_designs.json) | Mechanical toolhead designs with designer links, licences and typical BOM notes. |
| [`data/toolhead_components.json`](data/toolhead_components.json) | Extruders, hotends, motors, fans and RGB starting values with sources. |
| [`data/probes.json`](data/probes.json) | Probe/sensor definitions, Klipper section names, offsets and source links. |
| [`docs/RESEARCH.md`](docs/RESEARCH.md) | Where every value came from: upstream config URLs, firmware matrix, compatibility risks. Read this before trusting a pin map. |
| [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) | Field-by-field schema and step-by-step instructions for adding boards, printers and toolheads. |
| [`docs/HOST_SETUP.md`](docs/HOST_SETUP.md) | End-to-end host, firmware, CAN, calibration and first-print guide for a generated bundle. |
| [`reference/`](reference/) | Downloaded upstream configs (Klipper, Voron Design, BTT, Mellow, LDO, FYSETC). Reference only — do not hand-edit. |
| [`tests/`](tests/) | Unit tests that render every supported combination; run with `python -m unittest discover -s tests -v`. |
| [`LICENSE`](LICENSE) | GPL-3.0 license text for this project. |

See [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) before adding a board or printer.

## Compatibility checking

The generator validates every selection at runtime and reports warnings rather than
blocking a build:

- Extruder/hotend choices not listed as supported by the selected toolhead design
- Fan setup differing from the design's typical configuration
- Toolhead electronics board physically unmapped to the chosen mechanical design
- Build area larger or smaller than the bed, and non-positive Z
- Toolhead connection/CAN capability, Z-motor count and driver-variant ambiguities

All warnings appear in the generated `printer.cfg` header, `FIRMWARE.md`, `VERIFY.md`,
`manifest.json` and the CLI output. `tests/test_compatibility.py` renders every pair
of mainboard × toolhead board, design × mainboard, design × toolhead board and
component × design, rather than a cartesian product of every option.

## Known limitations

- Toolhead endstop pins are emitted as commented alternatives because choosing
  them changes homing behaviour.
- Serial-based probes (Beacon, Cartographer) and sensorless homing contain
  placeholders that must be filled from your hardware before use.
- A custom bed or build area changes travel limits only. QGL/Z-tilt points and
  gantry corners remain at the nearest preset values and are flagged for review;
  a non-square X/Y build area also needs manual plate/mesh tuning.
- Revision differences are recorded as metadata plus an override hook. No
  electrical differences are asserted without a source.
- Thermistor types remain explicit placeholders because the correct value
  depends on the installed hardware.
- Structural validation catches malformed/duplicate sections, missing values
  and bed-size mismatches. It cannot replace on-printer checks.

## Recognition

This project stands on the work of others. Credit and thanks go to:

- [Voron Design](https://github.com/VoronDesign) for the original CoreXY printer
  designs, configuration templates and mechanical toolheads that underpin the
  flying-gantry and moving-bed families supported here.
- [Klipper](https://www.klipper3d.org/) for the firmware and its example/sample
  configuration files.
- Every toolhead designer linked in the credits table below, and
  [Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads) for
  the curated design list.

This project does not redistribute their CAD or STL files. Follow each link for
models, BOMs and licence terms.

## Toolhead design credits

The mechanical toolhead designs below are credited to their designers and projects.
This repository does not redistribute their CAD or STL files — follow each link for
models, BOMs and licence terms. The curated source list is
[Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads).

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
| Klipper | Firmware reference, `config/` example and sample files, CANBUS/Config_Reference/Config_checks/calibration guides | [klipper3d.org](https://www.klipper3d.org/) · [Klipper3d/klipper config](https://github.com/Klipper3d/klipper/tree/master/config) · [CANBUS](https://www.klipper3d.org/CANBUS.html) · [Config checks](https://www.klipper3d.org/Config_checks.html) · [Installation](https://www.klipper3d.org/Installation.html) · [Rotation distance](https://www.klipper3d.org/Rotation_Distance.html) · [Resonance compensation](https://www.klipper3d.org/Resonance_Compensation.html) · [Pressure advance](https://www.klipper3d.org/Pressure_Advance.html) · [FAQ](https://www.klipper3d.org/FAQ.html) · [Multi-MCU homing](https://www.klipper3d.org/Multi_MCU_Homing.html) · [CAN troubleshooting](https://www.klipper3d.org/CANBUS_Troubleshooting.html) |
| Katapult | Bootloader reference for toolhead/mainboard flashing | [Arksine/katapult](https://github.com/Arksine/katapult) |
| Mainsail | Web UI include stub and host setup reference | [docs.mainsail.xyz](https://docs.mainsail.xyz/) |
| Fluidd | Web UI include stub and host setup reference | [docs.fluidd.xyz](https://docs.fluidd.xyz/) |
| Obico | Orbiter 2.0 configuration reference | [Obico Klipper config guide](https://www.obico.io/docs/user-guides/klipper-config/) |
| BLTouch documentation | `[bltouch]` section, wiring and calibration reference | [Klipper BLTouch](https://www.klipper3d.org/BLTouch.html) |
| Beacon documentation | `[beacon]` section, offsets and homing reference | [Beacon config](https://docs.beacon3d.com/config) |
| Cartographer documentation | `[cartographer]` section, MCU/serial and mesh reference | [Cartographer Klipper setup](https://docs.cartographer3d.com/cartographer-probe/installation-and-setup/software-configuration/klipper-setup/) |
| jlas1 | Klicky probe project | [Klicky-Probe](https://github.com/jlas1/Klicky-Probe) |
| Voron Design | TAP nozzle-contact probe | [Voron-Tap](https://github.com/VoronDesign/Voron-Tap) |

### Printer design templates (flying-gantry and moving-bed families)

| Source | What was used | Link |
| --- | --- | --- |
| Voron Design | Printer configuration templates, geometry tables, revision data, firmware matrix | [GitHub org](https://github.com/VoronDesign) · [configuration docs](https://docs.vorondesign.com/build/software/configuration.html) · [flying-gantry templates](https://github.com/VoronDesign/Voron-2/tree/Voron2.4/firmware/klipper_configurations) · [moving-bed templates](https://github.com/VoronDesign/Voron-Trident/tree/main/Firmware) · [DownDraft](https://vorondesign.com/voron_downdraft) · [V0 / Afterburner / Stealthburner](https://github.com/VoronDesign/Voron-0) |
| Voron community members | Boff's early dual-controller reference config and community-derived pin maps | (credited in `reference/` file headers) |

### Toolhead electronics boards

| Source | What was used | Link |
| --- | --- | --- |
| BIGTREETECH EBB repository | EBB36/42 CAN v1.0/v1.1/v1.2, SB2209, SB2240/2209, GEN2 and USB board configs | [bigtreetech/EBB](https://github.com/bigtreetech/EBB) |
| Mellow FLY documentation | SB2040 V1/V2, PRO, PRO V3 and SHT36 V3/PRO/V2/LIS3DH pin maps and firmware notes | [Mellow docs](https://mellow.klipper.cn/en/docs) |
| LDO Motors | Nitehawk-SB and Nitehawk-36 USB toolboard configs | [Nitehawk-SB](https://docs.ldomotors.com/en/Toolboard/nitehawk-sb) · [Nitehawk-36](https://docs.ldomotors.com/en/Toolboard/nitehawk-36) |
| FYSETC | SB CAN Toolhead and SB Combo V2 configs | [FYSETC_SB_CAN_TOOLHEAD](https://github.com/FYSETC/FYSETC_SB_CAN_TOOLHEAD) · [SB_Combo_V2](https://github.com/FYSETC/SB_Combo_V2) |
| Klipper sample configs | Hermit Crab CAN and generic EBB CAN mappings | [Klipper config directory](https://github.com/Klipper3d/klipper/tree/master/config) |

### Mechanical toolhead designs and components

The complete per-design table with designer, project link and licence is in
[Toolhead design credits](#toolhead-design-credits) above. It covers every design
from the curated [Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads)
list plus the A5T community variant, and includes projects by DW-Tas /
Armchair-Heavy-Industries, chirpy2605, PrintersForAnts, Voron Design, apdmachine,
Gr33n5murf, Kizime123, RCI-Nicket, robwaldhauser, Shamoon78, sneakytreesnake,
The-Duke-96, tristanmcpherson, WV-design, jakub874, lukeslaboratory, Hyperdrive
Design, LDO/Fabreeko, E3D, Bondtech, and the Printables/MakerWorld designers.

| Source | What was used | Link |
| --- | --- | --- |
| SartorialGrunt0 | Curated toolhead design list used as the basis for the 46-design database | [Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads) |
| E3D | V6 and Revo hotend references | [V6](https://e3d-online.com/products/v6-hotend) · [Revo](https://e3d-online.com/products/revo-voron) |
| Bondtech | LGX Lite and BMG extruder references | [LGX Lite](https://www.bondtech.se/product/lgx-lite/) · [BMG](https://www.bondtech.se/product/bmg-extruder/) |
| PrintersForAnts | AntHead and Mini AfterSherpa extruder/hotend references | [AntHead](https://github.com/PrintersForAnts/AntHead) · [Mini-AfterSherpa](https://github.com/PrintersForAnts/Mini-AfterSherpa) |
| EVA project | EVA modular toolhead reference | [EVA-3D](https://main.eva-3d.page) |
| Fabreeko / LDO | Jabberwocky toolhead reference | [Fabreeko listing](https://www.fabreeko.com/collections/ldo/products/jabberwocky-toolhead-and-extruder-designed-for-filament-changers) |
| Hyperdrive Design | Hypernova toolhead reference | [Hypernova](https://hyperdrivedesign.com/products/Hypernova/hypernova_bedsligers/) |

### Prior generators and reference projects

These projects informed the generator's design but are not copied into it.

| Project | What was learned | Link |
| --- | --- | --- |
| Kanrog | Web-based config generator pattern: toggling commented sections, bed-size changes, multi-MCU | [Kanrog/klipper-config-generator](https://github.com/Kanrog/klipper-config-generator) |
| EduFacturing | Draft-generator approach and its documented limitations | [Klipper Configurator](https://edufacturing.com/en/tools/klipper-configurator/) |
| mjonuschat | Modular include-based configuration structure | [voron-modular-config](https://github.com/mjonuschat/voron-modular-config) |
| 3DPrintRef | Combined BOM/configurator concept | [3dprintref.com](https://3dprintref.com/) |

## License

GPL-3.0 — see [`LICENSE`](LICENSE). The upstream Klipper and Voron Design
configuration files kept in `reference/` are also GPL-3.0; their sources and
provenance are documented in [`docs/RESEARCH.md`](docs/RESEARCH.md).
