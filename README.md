# corexy-klipper-config-gen

A dependency-free Python generator that produces **Klipper `printer.cfg` bundles** for CoreXY printers.

The data model handles two quite different CoreXY layouts through one pipeline:

- **Flying gantry** — 4 Z motors, `QUAD_GANTRY_LEVEL`: Voron 2.4 R2 (REV A, B, C, D, D+)
- **Stationary gantry with a rising bed** — 3 Z motors, `Z_TILT_ADJUST`: Voron Trident (original, R1, R2)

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

The official Voron templates encode 250/300/350 as commented-out alternatives in
a single file. This project extracts those values into data files and renders
only the selected combination, while adding the firmware settings that differ
between board variants. Research and provenance are in [`docs/RESEARCH.md`](docs/RESEARCH.md).

## How to use it

1. Run `python generate.py --list` to see every printer revision, bed size, mainboard,
   firmware option and toolhead board you can select.
2. Pick a printer, bed size and mainboard. Add `--toolhead` and `--connection can|usb`
   if you are using a toolhead board.
3. Generate a bundle with `--out <folder>`.
4. Open the generated `printer.cfg` and fill in the placeholders listed at the top of
   the file and in `manifest.json`.
5. Open `FIRMWARE.md` and build/flash the correct firmware for the mainboard and,
   if fitted, the toolhead MCU.
6. Work through `VERIFY.md` on the real printer before homing or heating anything.
7. To add or change hardware, edit the JSON files in `data/` and regenerate — see
   [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md).

## Quick start

```powershell
# Show everything that can be selected
python generate.py --list

# Generate one bundle
python generate.py --printer voron24 --revision r2_d --bed 300 `
  --board octopus_v1_1 --out out/my-voron

# Generate a bundle with a CAN toolhead
python generate.py --printer voron24 --bed 300 --board octopus_v1_1 `
  --toolhead btt_ebb36_42_can_v1_2 --connection can --out out/my-can-toolhead

# Generate a bundle with a USB toolhead
python generate.py --printer trident --bed 300 --board manta_m8p_v1_1 `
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
| `printer.cfg` | Klipper config with the selected pins, geometry and leveling method |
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
| Leviathan v1.2 | F446 / 32 KiB / 12 MHz | **derived**, no official Voron template |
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

## Layout

```
generate.py            CLI
voroncfg/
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
| [`data/printers.json`](data/printers.json) | Printer families, revisions and the 250/300/350 mm geometry tables (QGL or Z-tilt). Edit this to add a printer or size. |
| [`data/toolheads.json`](data/toolheads.json) | Toolhead pin maps, TMC driver variants, firmware notes and CAN/USB modes. Edit this to add a toolhead board. |
| [`docs/RESEARCH.md`](docs/RESEARCH.md) | Where every value came from: upstream config URLs, firmware matrix, compatibility risks. Read this before trusting a pin map. |
| [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) | Field-by-field schema and step-by-step instructions for adding boards, printers and toolheads. |
| [`reference/`](reference/) | Downloaded upstream configs (Klipper, VoronDesign, BTT, Mellow, LDO, FYSETC). Reference only — do not hand-edit. |
| [`tests/`](tests/) | Unit tests that render every supported combination; run with `python -m unittest discover -s tests -v`. |
| [`LICENSE`](LICENSE) | GPL-3.0 license text for this project. |

See [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) before adding a board or printer.

## Known limitations

- The probe section supports a direct-wired inductive probe or a probe pin on a
  toolhead board. BLTouch, Beacon, Cartographer, Klicky and other probe types are
  not yet emitted; guessed pins for those would be unsafe.
- Toolhead endstop pins are emitted as commented alternatives because choosing
  them changes homing behaviour.
- Revision differences are recorded as metadata plus an override hook. No
  electrical differences are asserted without a source.
- Thermistor types remain explicit placeholders because the correct value
  depends on the installed hardware.
- Structural validation catches malformed/duplicate sections, missing values
  and bed-size mismatches. It cannot replace on-printer checks.

## License

GPL-3.0 — see [`LICENSE`](LICENSE). The upstream Klipper and VoronDesign
configuration files kept in `reference/` are also GPL-3.0; their sources and
provenance are documented in [`docs/RESEARCH.md`](docs/RESEARCH.md).
