# Sources and credits

Every external project, document and designer whose work feeds this
generator. This index used to live in README.md; per-value provenance is in
[`RESEARCH.md`](RESEARCH.md) and the `sources[]` field of each catalog file.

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
