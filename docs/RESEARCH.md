# Research: existing CoreXY / Klipper configuration sources

This survey covers the first two CoreXY families supported by the generator:
the flying-gantry CoreXY and the moving-bed CoreXY (stationary gantry, rising bed).

Research date: 2026-11-28. All referenced files were downloaded into `reference/`
so the generator can be built and reviewed from verified local copies.

## 1. Authoritative sources

### Official upstream templates (Voron Design)

The [Voron Design software configuration docs](https://docs.vorondesign.com/build/software/configuration.html)
point to configuration templates in each printer's GitHub repository. These are
full `printer.cfg` files, per mainboard, with 250/300/350 variants written as
**commented-out alternatives** that the builder must uncomment manually. That
manual uncomment step is the primary thing this generator automates.

| Printer | Branch | Template directory | Boards present |
| --- | --- | --- | --- |
| flying-gantry CoreXY | `upstream2.4` | `firmware/klipper_configurations/` | Octopus, M8P (v1.0/v1.1/v2.0), Spider, Kraken, SKR 1.3, SKR 1.4 |
| moving-bed CoreXY | `main` | `Firmware/` | Octopus, M8P (v1.0/v1.1/v2.0), Kraken, SKR 1.3/1.4 EXPMOT |

Downloaded as:

- `reference/flying-gantry-octopus.cfg`, `reference/flying-gantry-m8p-v1.0.cfg`,
  `reference/flying-gantry-m8p-v1.1.cfg`, `reference/flying-gantry-m8p-v2.0.cfg`,
  `reference/flying-gantry-spider.cfg`, `reference/flying-gantry-kraken.cfg`
- `reference/moving-bed-octopus.cfg`, `reference/moving-bed-m8p-v2.0.cfg`,
  `reference/moving-bed-kraken.cfg`

### Klipper generic board pin maps

Klipper's [`config/` directory](https://github.com/Klipper3d/klipper/tree/master/config)
contains `generic-*.cfg` files with canonical pin mappings and firmware build
notes. Present for all requested boards **except Kraken**:

- `generic-bigtreetech-octopus-v1.1.cfg`
- `generic-bigtreetech-octopus-pro-v1.0.cfg`, `generic-bigtreetech-octopus-pro-v1.1.cfg`
- `generic-bigtreetech-manta-m8p-v1.0.cfg`, `generic-bigtreetech-manta-m8p-v1.1.cfg`
- `generic-fysetc-spider.cfg`
- `generic-ldo-leviathan-v1.2.cfg`
- `klipper-kit-flying-gantry-250mm.cfg` (legacy dual-RAMPS reference, useful for original geometry)

Downloaded with the `klipper-` prefix in `reference/`.

## 2. Firmware / MCU matrix

This is the strongest argument against hand-maintaining static configs: one
firmware binary cannot serve this board list.

| Board / variant | MCU | Bootloader | Clock reference | Source |
| --- | --- | --- | --- | --- |
| Octopus V1.1 | STM32F446 (some boards F429) | 32 KiB | 12 MHz (8 MHz for F429) | `klipper-octopus-v1.1.cfg`, `flying-gantry-octopus.cfg` |
| Octopus Pro V1.0 | F446 / F429 / H723 | 32 / 32 / 128 KiB | 12 / 8 / 25 MHz | `klipper-octopus-pro-v1.0.cfg` |
| Octopus Pro V1.1 | STM32H723 | 128 KiB | 25 MHz | `klipper-octopus-pro-v1.1.cfg` |
| LDO Leviathan v1.2 | STM32F446 | 32 KiB | 12 MHz | `ldo-leviathan-voron2.cfg` (official LDO Voron template) |
| Manta M8P v1.0 | STM32G0B1 | 8 KiB | (see generic) | `klipper-m8p-v1.0.cfg`, `flying-gantry-m8p-v1.0.cfg` |
| Manta M8P v1.1 | STM32G0B1 | 8 KiB | 8 MHz | `klipper-m8p-v1.1.cfg`, `flying-gantry-m8p-v1.1.cfg` |
| Manta M8P v2.0 | STM32H723 | 8 KiB | — | `flying-gantry-m8p-v2.0.cfg`, `moving-bed-m8p-v2.0.cfg` |
| Kraken | STM32H723Z6 | 128 KiB | 25 MHz | `flying-gantry-kraken.cfg`, `moving-bed-kraken.cfg` |
| Fysetc Spider | STM32F446 | 32 KiB | 12 MHz | `klipper-spider.cfg`, `flying-gantry-spider.cfg` |
| Fysetc Spider King | STM32F407 (replaceable King core) | 32 KiB | 8 MHz | `klipper-spider-king.cfg` |
| Makerbase Monster8 V2.0 | STM32F407 | 48 KiB | 8 MHz | `mks-monster8-v2.cfg` (MKS Voron 2.4 config) |
| Mellow Fly-Super8 | STM32F407 | 32 KiB | 8 MHz | `mellow-super8-printer.cfg` |
| Mellow Fly-Super8 Pro H723 | STM32H723 | 128 KiB | 25 MHz | `mellow-super8-printer.cfg` plus Mellow's H723 guide |
| Fysetc Spider v3.0 | STM32F446 | 32 KiB | 12 MHz | `klipper-spider.cfg` plus the FYSETC wiki pinout |

Consequences:

- The M8P v1.x boards also host Klipper on the CB1/CM4 module; the STM32 is a
  second MCU. Generated bundles must document both.
- Octopus Pro V1.0 and Octopus V1.1 have silicon variants with different
  firmware settings. The generator must expose this as an explicit choice and
  must not guess.
- No Kraken file exists in Klipper `config/`; Kraken pin data comes from the
  upstream templates only.

## 3. Geometry tables extracted from official templates

### flying-gantry CoreXY (`quad_gantry_level`)

| Bed | X/Y endstop + max | Z max | Gantry corners | QGL points |
| --- | --- | --- | --- | --- |
| 250 | 250 | 210 | `(-60,-10)` to `(310,320)` | `(50,25) (50,175) (200,175) (200,25)` |
| 300 | 300 | 260 | `(-60,-10)` to `(360,370)` | `(50,25) (50,225) (250,225) (250,25)` |
| 350 | 350 | 310 | `(-60,-10)` to `(410,420)` | `(50,25) (50,275) (300,275) (300,25)` |

Z endstop default: `position_endstop: -0.5`, `position_min: -5`.

### moving-bed CoreXY (`z_tilt`)

X/Y endstop and max = bed size. **Z max is 250 for all three sizes** (the
official config states "All builds use same Max Z"). Z min `-2.5`.

| Bed | `z_positions` | probe `points` |
| --- | --- | --- |
| 250 | `(-66,11) (125,302) (316,11)` | `(30,5) (125,195) (220,5)` |
| 300 | `(-66,11) (150,352) (366,11)` | `(30,5) (150,245) (270,5)` |
| 350 | `(-66,11) (175,402) (416,11)` | `(30,5) (175,295) (320,5)` |

moving-bed CoreXY has 3 Z motors and uses `Z_TILT_ADJUST`; flying-gantry CoreXY has 4 Z motors and
uses `QUAD_GANTRY_LEVEL`. This is a structural, not cosmetic, difference.

### Revisions

The official templates are revision-agnostic. A-C vs D/D+ (2.4) and original /
R1 / R2 (moving-bed CoreXY) mainly change harnessing and electronics mounting. The
generator treats revision as metadata plus an override hook, rather than
inventing differences. Any real electrical difference must be contributed with
a source before it becomes a default.

## 4. Existing generator / modular-config projects

| Project | What it does | Gap for this use case |
| --- | --- | --- |
| [Kanrog/klipper-config-generator](https://github.com/Kanrog/klipper-config-generator) | Browser tool; toggles commented sections in base configs, bed-size changes, endstops, probe, multi-MCU | upstream printer presets, multiple Z steppers, CAN toolhead and firmware helper are all listed as roadmap, not implemented. No upstream revision matrix. |
| [EduFacturing Klipper Configurator](https://edufacturing.com/en/tools/klipper-configurator/) | Paid draft generator with flying-gantry CoreXY / moving-bed CoreXY templates | Explicitly a draft: upstream templates have one Z motor instead of 3/4, placeholder pins for some boards, and unresolved includes. Not a source of truth. |
| [mjonuschat/corexy-modular-config](https://github.com/mjonuschat/voron-modular-config) | Include-based modular upstream config used on a 2.4 350 and moving-bed CoreXY 300 | Good structural inspiration, but hand-maintained for specific machines, not a generator. |
| [3D printing hardware wiki / BOM configurator](https://3dprintref.com/) | BOM comparison plus config generation | General-purpose; not upstream-revision specific. |

Conclusion: there is room for a focused generator that owns the upstream printer ×
revision × bed × board matrix, emits firmware notes with it, and derives its
values from the official templates rather than from forum posts.

## 5. Validation approach

Klipper does not ship a standalone `check_config.py` in `klipper/scripts/`
(verified via GitHub API). Its [`Config_checks`](https://www.klipper3d.org/Config_checks.html)
page is a manual procedure: home each axis individually, verify endstops and
motor direction, then heat cautiously. Therefore:

1. The generator performs its own structural validation (required sections,
   duplicate sections, missing pins, bed-size consistency, board/printer
   compatibility).
2. Generated bundles include a `VERIFY.md` checklist derived from Klipper's
   Config_checks procedure.
3. Final acceptance is always on hardware with `FIRMWARE_RESTART` and `STATUS`.

## 6. Toolhead board research

Authoritative pin maps were found for 20 toolhead boards and downloaded into
`reference/toolhead/`:

- Klipper `sample-*.cfg`: EBB CAN v1.0/v1.1/v1.2, EBB SB CAN v1.0, Hermit Crab CAN
- [bigtreetech/EBB](https://github.com/bigtreetech/EBB): EBB36/42 CAN v1.0/v1.1/v1.2,
  EBB SB2209 CAN (RP2040), EBB SB2240/2209 CAN, EBB36/42 GEN2, EBB SB2209 USB
- [Mellow FLY docs](https://mellow.klipper.cn/en/docs/category/tool-lite): SB2040 V1/V2,
  SB2040 PRO, SB2040 PRO V3, SHT36 V3, SHT36 PRO, SHT36 V2, SHT36 LIS3DH
- [LDO Nitehawk](https://docs.ldomotors.com/en/Toolboard/nitehawk-sb): Nitehawk-SB
  and [Nitehawk-36](https://docs.ldomotors.com/en/Toolboard/nitehawk-36) configs
- [FYSETC SB CAN Toolhead](https://github.com/FYSETC/FYSETC_SB_CAN_TOOLHEAD) and
  [FYSETC SB Combo V2](https://github.com/FYSETC/SB_Combo_V2)

Klipper's [CANBUS documentation](https://www.klipper3d.org/CANBUS.html) confirms there
is **no** `[canbus]` section in `printer.cfg`: the host `can0` interface is configured
in Linux, the toolhead MCU uses `canbus_uuid`, and a mainboard used as a USB-to-CAN
bridge must be flashed in bridge mode and then uses `canbus_uuid` itself. The generator
therefore emits MCU sections plus setup notes, not a fake `canbus` section.

Mainboard CAN capability is recorded per board in `data/boards.json`. Spider is marked
as having no native CAN; Kraken, M8P v1.0 and M8P v2.0 are marked unknown because the
downloaded templates do not state it.

## 7. Mechanical toolhead designs

Mechanical toolhead designs are tracked separately from toolhead electronics.
The curated [Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads)
list provides designer links for ~45 community designs. The generator stores its
own metadata (name, designer, URL, licence, compatible printers and typical BOM)
in `data/toolhead_designs.json`, and credits every designer in the README.

Component starting values (extruder gear ratios and rotation distances, hotend
temperature limits and thermistors, motor step angles, fan counts and RGB chain
counts) are sourced from the linked design/vendor documents where available and
stored in `data/toolhead_components.json`. They are explicitly marked as tuning
starting points — the generator does not claim they are authoritative for every
build.

## 10. Expanded mainboard and toolhead coverage

Both printer families drive eight stepper outputs (x, y, z0-z3 and e), so boards
with five or six drivers (FYSETC S6/F6, MKS Robin/SGenL, Mellow Fly-Gemini/CDY,
BTT SKR 3 and Manta M5P) cannot satisfy a four-Z flying gantry and were
deliberately left out. Nine- and ten-driver boards are included because their
spare sockets run AWD directly.

| Board | Confidence | Source |
| --- | --- | --- |
| BigTreeTech Octopus Max EZ | verified | BTT `Firmware/Klipper/generic-bigtreetech-octopus-max-ez.cfg` (`reference/btt-octopus-max-ez.cfg`) plus Klipper's generic file |
| Makerbase (MKS) Monster8 V1.0 | verified | MKS Voron 2.4 `printer_v2.cfg` plus Klipper `generic-mks-monster8.cfg` |
| Makerbase (MKS) Monster8 V2.0 | verified | MKS V2.0 Voron 2.4 `printer_v2.cfg` (`reference/mks-monster8-v2.cfg`); pin map matches V1, layout differs |
| Mellow Fly-Super8 | verified | Mellow vendor `super8_printer.cfg` and pinout |
| Mellow Fly-Super8 Pro (H723) | verified | Mellow H723 aliases and Klipper guide |
| Mellow Super 8 HV | verified | Klipper `generic-mellow-super-infinty-hv.cfg` plus Mellow's Fly-Super8 driver table; both map Z to Drive2 and E to Drive3. The older vendor sample comments label those two sockets the other way, so the pin table and silkscreen are authoritative |
| FYSETC Spider King | verified | FYSETC `firmware/Klipper/printer.cfg` (`reference/klipper-spider-king.cfg`) plus the vendor wiki pinout |
| FYSETC Spider v3.0 | verified | FYSETC wiki v2.x/v3.x pin table; adds native CAN on PD0/PD1 |

Mellow markets its nine-driver Flyboard FLY407ZG as the FLY-9 Axis; the
[FLY-9 product page](https://mellow.klipper.cn/en/docs/ProductDoc/MainBoard/fly-f407zg)
is cited on the `mellow_flyboard_407zg` entry rather than duplicating the board.

Every Klipper generic config (84 files) and the vendor repositories were surveyed
for boards with eight or more driver sockets. The unsupported ones were MKS
Monster8 V2.0, Mellow Fly-Super8 and Super8 Pro, and FYSETC Spider v3.0; all are
now catalogued with vendor-sourced pins. Spider v3.0 is a separate entry because
it adds a native CAN transceiver that Spider v1.x/v2.x lack.

Toolhead boards were checked against every toolboard config Klipper ships and the
vendors' published configs. Added: Mellow FLY SHT36/42 V1, FYSETC H36 Combo V2 and
H42 Combo V1.0, and LDO Nitehawk-SB V2. Each entry cites the file it came from in
`sources`, and unverified mappings are marked `derived` so the generated bundle
warns about them.

Hotend fan sizes come from the design BOMs and vendor documentation:
Stealthburner and Afterburner use a 4010 heatsink fan, Dragon Burner 3010, A4T
2510, and Voron V0 3007. Designs whose BOM does not state a size leave the field
unset rather than guessing, and the generated `[heater_fan hotend_fan]` section
says so.

## 11. USB-to-CAN adapters

CAN toolhead boards need a CAN interface on the host. Mainboards with a native
transceiver provide it; the rest need a USB-to-CAN adapter between the host's USB
port and the bus. `data/boards.json` records that capability in `can.native`, and
`data/can_adapters.json` lists the adapters:

| Adapter | MCU | Source |
| --- | --- | --- |
| BigTreeTech U2C V2.1 | STM32F072 | [BTT U2C](https://github.com/bigtreetech/U2C) |
| Mellow FLY-UTOC 1 / UTOC 3 | STM32F072 / APM32F072 | [Mellow FLY-UTOC](https://mellow.klipper.cn/en/docs/ProductDoc/ExtensionBoard/fly-utoc) |
| FYSETC UCAN | STM32F072CBT6 | [FYSETC UCAN](https://github.com/FYSETC/UCAN) |
| Isik's Tech PiCAN | STM32F072 | [PiCAN manual](https://docs.isiks.tech/pican/manual/) |
| Isik's Tech ToqueCAN | STM32F072 | [ToqueCAN manual](https://docs.isiks.tech/toquecan/manual/) |

Adapters run Candlelight (gs_usb) firmware to appear as a Linux `can0`
interface, or Klipper's USB-to-CAN bridge firmware to act as a CAN node. They
never appear in `printer.cfg` as an MCU, so the generator only documents them.
The selection is rejected without a CAN toolhead, and a board with native CAN
gets a warning if an adapter is chosen anyway.

## 9. Risks / constraints carried into the design

- Wrong pin mapping or inverted homing direction can destroy a printer. Board
  pin data must carry a `source` field and an `confidence` flag.
- LDO's official Voron 2.4 template is now the Leviathan source. It corrects
  Z1 to its own UART on PD0 and swaps the extruder and bed thermistors (PA1/PA2)
  relative to the older Klipper generic file.
- A 350 mm moving-bed CoreXY is unusual; config support is not structural endorsement.
- Klipper configs drift. Generated bundles must record the source revision /
  date and a `klipper_version` note.

## 8. Probe / sensing sources

Probe sections were derived from Klipper's
[configuration reference](https://www.klipper3d.org/Config_Reference.html#bed-probing-hardware)
and [BLTouch guide](https://www.klipper3d.org/BLTouch.html), the
[Beacon config](https://docs.beacon3d.com/config) and
[Cartographer Klipper setup](https://docs.cartographer3d.com/cartographer-probe/installation-and-setup/software-configuration/klipper-setup/)
documentation, plus the [Klicky](https://github.com/jlas1/Klicky-Probe) and
[Voron TAP](https://github.com/VoronDesign/Voron-Tap) projects. Blade pins for
BLTouch on toolhead boards came from the BTT and Mellow sample configs in
`reference/toolhead/`.

XY sensorless homing settings were derived from Klipper's
[TMC drivers / Sensorless Homing](https://www.klipper3d.org/TMC_Drivers.html#sensorless-homing)
guide: `virtual_endstop` naming, DIAG pin syntax, `driver_SGTHRS`/`driver_SGT`
fields, zero homing retract, and the CoreXY recommendation to home one carriage
at a time with a two-second pause.

## Credits

Geometry, pin maps and firmware notes in this project were derived from the
public work of [Voron Design](https://github.com/VoronDesign) and the
[Klipper](https://www.klipper3d.org/) project. Mechanical toolhead credits are
listed in the repository README. Source URLs are retained for provenance.
