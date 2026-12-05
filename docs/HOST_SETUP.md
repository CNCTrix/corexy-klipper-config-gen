# Host setup and first-run guide

This guide takes a generated bundle from `generate.py` to a running CoreXY printer.
It is deliberately generic: use the values in your bundle's `FIRMWARE.md` and
`VERIFY.md` for board-specific settings.

## 1. Prepare the host

Klipper's host runs on Linux, so any of these works: a generic x86_64 PC, an
arm64 board (Raspberry Pi 4/5 with 64-bit Raspberry Pi OS, CM4, CM5), a 32-bit
Raspberry Pi OS install (Pi 3, Zero 2 W, CM3), or a big-tree-tech Manta host
module (CB1, CB2, CM4, CM5). The generator is tested on x86_64 and arm64 Linux
runners and in a 32-bit armv7 Debian container, with Klipper's own config parser
and `klippy` loading every generated bundle, each with the dictionary of
its own board's MCU, on both x86_64 and arm64.

1. Install Klipper following the [official installation guide](https://www.klipper3d.org/Installation.html).
   Python 3.10 or newer is required for the generator; Klipper itself needs the
   host packages listed in its own install guide.
   KIAUH is a convenient helper but is not required.
2. Install a web interface:
   - [Mainsail](https://docs.mainsail.xyz/) — uncomment `[include mainsail.cfg]` in the generated `essential_macros.cfg`
   - [Fluidd](https://docs.fluidd.xyz/) — uncomment `[include fluidd.cfg]`
   Use Klipper v0.14.0 or newer: AWD needs `generic_cartesian` and the Mellow
   LIS3DH boards need `[lis3dh]`, both first shipped in that release.
3. Put the generated files in `~/printer_data/config/` (or wherever your Klipper
   installation expects `printer.cfg`):
   - `printer.cfg`
   - `essential_macros.cfg` (the start macros and bed mesh; `printer.cfg` includes it)
   - `FIRMWARE.md` (reference only)
   - `VERIFY.md` (reference only)
   - `WIRING_AND_BOM.md` (reference only; read it before connecting heaters or the toolhead)
   - `FRAME_FIT.md` (reference only, when frame, toolhead or chamber equipment measurements were supplied)
   - `CUT_LIST.md` (reference only, when the outside frame size, extrusion width/profile and joint were supplied, or when the outside size was derived)
   - `manifest.json` (reference only)

## 2. Build and flash firmware for each MCU

Open `FIRMWARE.md` from your bundle. It lists the MCU, bootloader, clock reference
and driver settings for the mainboard and, if present, the toolhead board.

For each microcontroller:

1. Run `make menuconfig` in `~/klipper` and select exactly the values listed.
2. `make` and copy the resulting `out/klipper.bin` to the device.
3. If Katapult is used, flash Katapult first, then Klipper at the bootloader's
   application offset. See [Katapult](https://github.com/Arksine/katapult).
4. Never reuse a firmware binary from a different board or revision — the MCU
   families in this generator range from STM32F072/G0B1/F446/H723 to RP2040.

Common flash methods: SD card `firmware.bin`, USB DFU, or `make flash` over the
bootloader. Follow your board manufacturer's instructions for the physical step.

## 3. Identify each controller

After flashing and powering the printer:

```bash
ls /dev/serial/by-id/
```

Copy the exact `/dev/serial/by-id/...` path for each USB-connected MCU into the
matching `[mcu]` section of `printer.cfg`. The generator leaves
`/dev/serial/by-id/REPLACE_WITH_YOUR_MCU_ID` and
`/dev/serial/by-id/REPLACE_WITH_YOUR_TOOLHEAD_ID` placeholders.

If the device name contains `marlin`, the Klipper firmware was not flashed correctly.

## 4. Set up CAN (only for CAN toolheads)

See Klipper's [CANBUS guide](https://www.klipper3d.org/CANBUS.html).

1. Create `/etc/network/interfaces.d/can0`:

   ```
   allow-hotplug can0
   iface can0 can static
       bitrate 1000000
       up ip link set $IFACE txqueuelen 128
   ```

2. Reboot or restart networking, then find the toolhead UUID:

   ```bash
   ~/klippy-env/bin/python ~/klipper/scripts/canbus_query.py can0
   ```

3. Put that UUID into `[mcu toolhead]` as `canbus_uuid: ...`.
4. Verify there are exactly two 120-ohm terminating resistors on the bus
   (about 60 ohms measured between CANH and CANL with power off).

If your mainboard is used as a USB-to-CAN bridge, it must be flashed in bridge mode;
it then appears as a CAN node and uses `canbus_uuid` instead of `serial` in its own
`[mcu]` section. If the mainboard has no native CAN, use a USB-to-CAN adapter.

## 5. Fill the remaining config placeholders

In `printer.cfg`:

- Thermistor types for the hotend (unless supplied by a selected hotend) and bed
- `home_xy_position` in `[safe_z_home]` — the measured XY of your Z endstop
- Probe offsets (`x_offset`, `y_offset`) and `z_offset`
- Review any leveling points flagged by the generator for custom bed/build areas
- Review the generated `PRINT_START` / `PRINT_END` macros for your slicer

`manifest.json` lists every value the generator intentionally left for the user.

## 6. First start

1. In Mainsail/Fluidd console: `FIRMWARE_RESTART`
2. Then `STATUS` — confirm Klipper reports Ready with no errors
3. Work through `VERIFY.md` in order before homing or heating:
   endstops, motor directions, heaters and thermistors, fans, probe, bed limits.

Do not skip motor-direction checks — an inverted Z or X/Y axis can crash the machine.

## 7. Calibration

Run these from the console or your UI:

| What | Command / guide |
| --- | --- |
| Z endstop / probe offset | `Z_ENDSTOP_CALIBRATE`, `PROBE_CALIBRATE` |
| PID tuning | `PID_CALIBRATE HEATER=extruder TARGET=...`, then `HEATER=heater_bed` |
| Extruder rotation distance | [Klipper rotation distance guide](https://www.klipper3d.org/Rotation_Distance.html) |
| Bed mesh | `BED_MESH_CALIBRATE`, then `BED_MESH_MAP` to inspect |
| Input shaper | `RESONANCE_TEST` / `MEASURE_AXES_NOISE` with an accelerometer; see [Resonance Compensation](https://www.klipper3d.org/Resonance_Compensation.html) |
| Pressure advance | [Pressure advance guide](https://www.klipper3d.org/Pressure_Advance.html); add `pressure_advance` to `[extruder]` |

Uncomment and fill the generated `[input_shaper]` values once measured.

## 8. Slicer setup

The generated `PRINT_START` macro (in `essential_macros.cfg`) expects `BED` and `EXTRUDER` parameters. In
OrcaSlicer/PrusaSlicer/SuperSlicer, set the start G-code to something like:

```
PRINT_START BED={bed_temperature} EXTRUDER={nozzle_temperature[0]}
```

Adjust names to your slicer's variable syntax. Add your purge line to the macro
or the slicer start script. Set `PRINT_END` as the slicer's end G-code.

## 9. Troubleshooting

- [Klipper FAQ](https://www.klipper3d.org/FAQ.html)
- [Config checks](https://www.klipper3d.org/Config_checks.html)
- [CANBUS troubleshooting](https://www.klipper3d.org/CANBUS_Troubleshooting.html)
- [Multi-MCU homing and probing](https://www.klipper3d.org/Multi_MCU_Homing.html)

When asking for help, attach `printer.cfg`, `manifest.json` and the Klipper log.

## 10. Check your host

`tools/host_check.sh` runs this project's checks on the machine itself, so a
Python, filesystem or Klipper problem shows up before you flash firmware:

```bash
git clone https://github.com/CNCTrix/corexy-klipper-config-gen.git
cd corexy-klipper-config-gen
bash tools/host_check.sh
```

It runs the unit suite, generates all 864 bundles, checks the compatibility
docs, then clones Klipper, builds a protocol dictionary for every mainboard
MCU and every toolhead chip with `tools/klipper_dicts.py` and runs Klipper's
own config parser and `klippy` loader over every bundle and toolhead. The
Klipper stages need `git`, `make` and the ARM toolchain; without them the
script names what to install and skips them. On Debian or Raspberry Pi OS:

```bash
sudo apt install git build-essential gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-arm-none-eabi python3-venv python3-dev libffi-dev
```

It prints one PASS/FAIL/SKIP line per stage and exits non-zero if anything
failed. Scratch files, logs and the Klipper checkout stay in
`/tmp/corexy-host-check`; nothing is written inside the checkout.

## 9. Klipper version

This generator is verified against Klipper commit `e6c3e65` (2026-11-28), the
commit CI builds its MCU dictionaries from. Boards whose reference config uses
`[lis3dh]` or the AWD carriages need that version or newer. The weekly
`Klipper master drift` workflow runs the parser and loader against
`Klipper3d/klipper` master, so an upstream change fails a job there instead of
surfacing on a printer. Bump `PINNED` in `tools/clone_klipper.sh` and the commit
named here when a newer Klipper is verified.
