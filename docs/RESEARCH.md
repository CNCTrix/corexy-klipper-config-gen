# Research: existing CoreXY / Klipper configuration sources

This survey covers the first two CoreXY families supported by the generator:
the flying-gantry Voron 2.4 and the stationary-gantry / rising-bed Voron Trident.

Research date: 2026-11-28. All referenced files were downloaded into `reference/`
so the generator can be built and reviewed from verified local copies.

## 1. Authoritative sources

### VoronDesign official templates

The [Voron software configuration docs](https://docs.vorondesign.com/build/software/configuration.html)
point to configuration templates in each printer's GitHub repository. These are
full `printer.cfg` files, per mainboard, with 250/300/350 variants written as
**commented-out alternatives** that the builder must uncomment manually. That
manual uncomment step is the primary thing this generator automates.

| Printer | Branch | Template directory | Boards present |
| --- | --- | --- | --- |
| Voron 2.4 | `Voron2.4` | `firmware/klipper_configurations/` | Octopus, M8P (v1.0/v1.1/v2.0), Spider, Kraken, SKR 1.3, SKR 1.4 |
| Trident | `main` | `Firmware/` | Octopus, M8P (v1.0/v1.1/v2.0), Kraken, SKR 1.3/1.4 EXPMOT |

Downloaded as:

- `reference/voron2-octopus.cfg`, `reference/voron2-m8p-v1.0.cfg`,
  `reference/voron2-m8p-v1.1.cfg`, `reference/voron2-m8p-v2.0.cfg`,
  `reference/voron2-spider.cfg`, `reference/voron2-kraken.cfg`
- `reference/trident-octopus.cfg`, `reference/trident-m8p-v2.0.cfg`,
  `reference/trident-kraken.cfg`

### Klipper generic board pin maps

Klipper's [`config/` directory](https://github.com/Klipper3d/klipper/tree/master/config)
contains `generic-*.cfg` files with canonical pin mappings and firmware build
notes. Present for all requested boards **except Kraken**:

- `generic-bigtreetech-octopus-v1.1.cfg`
- `generic-bigtreetech-octopus-pro-v1.0.cfg`, `generic-bigtreetech-octopus-pro-v1.1.cfg`
- `generic-bigtreetech-manta-m8p-v1.0.cfg`, `generic-bigtreetech-manta-m8p-v1.1.cfg`
- `generic-fysetc-spider.cfg`
- `generic-ldo-leviathan-v1.2.cfg`
- `kit-voron2-250mm.cfg` (legacy dual-RAMPS reference, useful for original geometry)

Downloaded with the `klipper-` prefix in `reference/`.

## 2. Firmware / MCU matrix

This is the strongest argument against hand-maintaining static configs: one
firmware binary cannot serve this board list.

| Board / variant | MCU | Bootloader | Clock reference | Source |
| --- | --- | --- | --- | --- |
| Octopus V1.1 | STM32F446 (some boards F429) | 32 KiB | 12 MHz (8 MHz for F429) | `klipper-octopus-v1.1.cfg`, `voron2-octopus.cfg` |
| Octopus Pro V1.0 | F446 / F429 / H723 | 32 / 32 / 128 KiB | 12 / 8 / 25 MHz | `klipper-octopus-pro-v1.0.cfg` |
| Octopus Pro V1.1 | STM32H723 | 128 KiB | 25 MHz | `klipper-octopus-pro-v1.1.cfg` |
| LDO Leviathan v1.2 | STM32F446 | 32 KiB | 12 MHz | `klipper-leviathan-v1.2.cfg` |
| Manta M8P v1.0 | STM32G0B1 | 8 KiB | (see generic) | `klipper-m8p-v1.0.cfg`, `voron2-m8p-v1.0.cfg` |
| Manta M8P v1.1 | STM32G0B1 | 8 KiB | 8 MHz | `klipper-m8p-v1.1.cfg`, `voron2-m8p-v1.1.cfg` |
| Manta M8P v2.0 | STM32H723 | 8 KiB | — | `voron2-m8p-v2.0.cfg`, `trident-m8p-v2.0.cfg` |
| Kraken | STM32H723Z6 | 128 KiB | 25 MHz | `voron2-kraken.cfg`, `trident-kraken.cfg` |
| Fysetc Spider | STM32F446 | 32 KiB | 12 MHz | `klipper-spider.cfg`, `voron2-spider.cfg` |

Consequences:

- The M8P v1.x boards also host Klipper on the CB1/CM4 module; the STM32 is a
  second MCU. Generated bundles must document both.
- Octopus Pro V1.0 and Octopus V1.1 have silicon variants with different
  firmware settings. The generator must expose this as an explicit choice and
  must not guess.
- No Kraken file exists in Klipper `config/`; Kraken pin data comes from the
  Voron templates only.

## 3. Geometry tables extracted from official templates

### Voron 2.4 (`quad_gantry_level`)

| Bed | X/Y endstop + max | Z max | Gantry corners | QGL points |
| --- | --- | --- | --- | --- |
| 250 | 250 | 210 | `(-60,-10)` to `(310,320)` | `(50,25) (50,175) (200,175) (200,25)` |
| 300 | 300 | 260 | `(-60,-10)` to `(360,370)` | `(50,25) (50,225) (250,225) (250,25)` |
| 350 | 350 | 310 | `(-60,-10)` to `(410,420)` | `(50,25) (50,275) (300,275) (300,25)` |

Z endstop default: `position_endstop: -0.5`, `position_min: -5`.

### Trident (`z_tilt`)

X/Y endstop and max = bed size. **Z max is 250 for all three sizes** (the
official config states "All builds use same Max Z"). Z min `-2.5`.

| Bed | `z_positions` | probe `points` |
| --- | --- | --- |
| 250 | `(-66,11) (125,302) (316,11)` | `(30,5) (125,195) (220,5)` |
| 300 | `(-66,11) (150,352) (366,11)` | `(30,5) (150,245) (270,5)` |
| 350 | `(-66,11) (175,402) (416,11)` | `(30,5) (175,295) (320,5)` |

Trident has 3 Z motors and uses `Z_TILT_ADJUST`; Voron 2.4 has 4 Z motors and
uses `QUAD_GANTRY_LEVEL`. This is a structural, not cosmetic, difference.

### Revisions

The official templates are revision-agnostic. A-C vs D/D+ (2.4) and original /
R1 / R2 (Trident) mainly change harnessing and electronics mounting. The
generator treats revision as metadata plus an override hook, rather than
inventing differences. Any real electrical difference must be contributed with
a source before it becomes a default.

## 4. Existing generator / modular-config projects

| Project | What it does | Gap for this use case |
| --- | --- | --- |
| [Kanrog/klipper-config-generator](https://github.com/Kanrog/klipper-config-generator) | Browser tool; toggles commented sections in base configs, bed-size changes, endstops, probe, multi-MCU | Voron printer presets, multiple Z steppers, CAN toolhead and firmware helper are all listed as roadmap, not implemented. No Voron revision matrix. |
| [EduFacturing Klipper Configurator](https://edufacturing.com/en/tools/klipper-configurator/) | Paid draft generator with Voron 2.4 / Trident templates | Explicitly a draft: Voron templates have one Z motor instead of 3/4, placeholder pins for some boards, and unresolved includes. Not a source of truth. |
| [mjonuschat/voron-modular-config](https://github.com/mjonuschat/voron-modular-config) | Include-based modular Voron config used on a 2.4 350 and Trident 300 | Good structural inspiration, but hand-maintained for specific machines, not a generator. |
| [3D printing hardware wiki / BOM configurator](https://3dprintref.com/) | BOM comparison plus config generation | General-purpose; not Voron-revision specific. |

Conclusion: there is room for a focused generator that owns the Voron printer ×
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

## 8. Risks / constraints carried into the design

- Wrong pin mapping or inverted homing direction can destroy a printer. Board
  pin data must carry a `source` field and an `confidence` flag.
- Leviathan has no official Voron template. Its data comes from Klipper's
  generic cartesian config, and Z1-Z3 are commented out there. Leviathan output
  must be labelled derived/unverified until a community-contributed Voron
  mapping exists.
- A 350 mm Trident is unusual; config support is not structural endorsement.
- Klipper configs drift. Generated bundles must record the source revision /
  date and a `klipper_version` note.
