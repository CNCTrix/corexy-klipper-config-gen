# Field guide

Quick explanations for every choice in the guided form. Each answer also appears
in the form's chat helper. For full installation steps see
[HOST_SETUP.md](HOST_SETUP.md); for where values came from see
[RESEARCH.md](RESEARCH.md).

## Machine and size

### Printer family

`flying_gantry` means the gantry moves up and down while the bed stays fixed. It has four Z motors and uses `QUAD_GANTRY_LEVEL`. `moving_bed` means the gantry stays at one height and the bed rises and falls. It has three Z motors and uses `Z_TILT_ADJUST`. Choose by how your printer is built, not by brand. The `custom_flying` and `custom_moving` choices are the same mechanics without Voron dimensions: enter your real build volume and the leveling geometry is derived from it.

### Bed size

Use 250, 300 or 350 mm to keep the built-in preset tables. Any other number is a custom bed: the generator derives the QGL/Z-tilt corners, positions and points from the build dimensions and warns you to measure them against your frame. The custom profiles also accept the three presets as starting sizes, but still derive the geometry.

### Build area X/Y/Z

These are the software travel limits. By default X and Y follow the bed size and Z follows the family preset. Override them if your frame allows more or less travel than a square bed implies. Overrides or a custom bed derive the QGL/Z-tilt geometry from the new dimensions, keeping probe points on the bed; verify it against your frame or enter measured values in the advanced form fields (`--gantry-corners`, `--z-positions` and `--level-points` on the CLI).

### Z drive and motion limits

The advanced form and CLI can replace the profile's Z drive and motion defaults. `--z-rotation-distance` is the distance the Z axis moves in one revolution: 8 for a TR8x8 leadscrew, 4 for TR8x4, 2 for TR8x2. `--z-gear-ratio` is the belt or gear reduction, such as `80:16`; use `none` when the motor couples directly. The motion limits are `--max-velocity`, `--max-accel`, `--max-z-velocity`, `--max-z-accel` and `--square-corner-velocity`. Leave a field blank to keep the selected profile value, and tune the generated values against the machine before printing.

### Measured leveling geometry

Advanced mode shows the fields that apply to the selected printer: two gantry corners for QGL, one X,Y position per Z motor for Z tilt, and one probe point per leveling point. Enter them as `x,y` pairs separated by semicolons, for example `0,0;150,352;300,0`. Leaving the fields blank keeps the derived geometry.

## Mainboard

### Mainboard

The electronics board that drives the printer's motors and heaters. Eighteen supported boards from BigTreeTech, FYSETC, Makerbase (MKS), Mellow (FLY) and LDO Motors are listed in the [README](../README.md#mainboards-and-firmware). Both printer families use eight stepper drivers; nine- and ten-driver boards are included because AWD can use their spare sockets directly, while an eight-driver board needs a toolhead board for AWD. Pin data is marked verified or derived; derived means no official template exists.

### Board variant

Some boards have multiple hardware versions with different pins or MCUs — for example Spider v1.1 vs v2.2, or Octopus Pro V1.0 with F446/F429/H723 chips. Pick the one matching the chip and board silkscreen.

### Firmware option

Sets the MCU type, bootloader size and clock reference used to build Klipper firmware. Never reuse a binary built for a different board or revision. See the generated `FIRMWARE.md`.

## Toolhead electronics

### Toolhead board

An optional second microcontroller mounted on the print head. It controls the extruder, fans, probe, LEDs and accelerometer. Twenty-four boards from BigTreeTech, FYSETC, Mellow (FLY) and LDO Motors are supported.

### Connection

CAN uses a two-wire bus and a UUID (`canbus_uuid`); USB uses a serial device path. Choose the mode your board is flashed for. A board that supports both still needs the matching firmware.

### CAN adapter

Only needed when the chosen mainboard has no native CAN bus, for example the
Fysetc Spider. Pick a USB-to-CAN adapter (BigTreeTech U2C, Mellow FLY-UTOC 1/3,
FYSETC UCAN, Isik's Tech PiCAN or ToqueCAN) and the bundle records it in
`printer.cfg`, `FIRMWARE.md` and `VERIFY.md`. The adapter lives between the
Klipper host's USB port and the CAN bus, so it never appears as a Klipper MCU
section. Boards with native CAN are not offered an adapter.

### Toolhead variant

Some boards have TMC2209 or TMC2240 driver versions. The variant selects the correct driver section and pins.

## Mechanical toolhead

### Toolhead design

The printed/mechanical print head design (Stealthburner, A4T, Dragon Burner, Xol, etc.). It sets suggested defaults for extruder, hotend, fans and LEDs, and is credited to its designer in the [README](../README.md#toolhead-design-credits).

### Extruder

The filament drive mechanism. Its gear ratio and rotation distance tell Klipper how much filament moves per motor step. Defaults are starting values; calibrate with `EXTRUDER_CALIBRATE`-style tests.

### Hotend

Sets the thermistor type, maximum temperature and nozzle diameter. Verify against the hotend you actually fitted — an incorrect `max_temp` is a fire risk.

### Motor

Most modern toolheads (Stealthburner/Clockwork 2, Galileo, Orbiter, LGX Lite, A4T) use a **NEMA 14 pancake motor**: a 36 mm faceplate with a short 17–20 mm body. The common LDO 36STH20 is **1.8° / 200 steps per revolution** with a 1.0 A rated current. The generator defaults to a NEMA 14 pancake (36 mm, 20 mm). A 0.9° motor uses 400 steps and is available but less common. NEMA 17 motors are listed for older or custom builds.

### Fans

Part-cooling configuration. A design with two fans adds a warning to wire the second fan to a free output; the hotend fan pin is never reused for part cooling.

### Hotend fan

The fan that cools the hotend heatsink, which is a different part from the part-cooling blowers. Designs specify a size: Stealthburner and Afterburner use 4010, Dragon Burner 3010 and A4T 2510. The selection is recorded in the bundle and labels the `[heater_fan hotend_fan]` output; choosing a fan the design does not list adds a warning to check the shroud and mounting. Leave it on the design default if your build follows the design's BOM.

### RGB

Neopixel count and colour order for toolhead LEDs. If the selected electronics board has no neopixel pin, the generator emits a comment telling you to add the section manually.

## Probe and homing

### Probe

Eight sensing options: `inductive`, `klicky`, `tap`, `bltouch`, `beacon`, `cartographer`, `none` and `sensorless`. Switch probes use `[probe]`, BLTouch uses `[bltouch]`, Beacon and Cartographer are serial devices with their own sections. `none` means **no Z probe at all**: Z homes on the physical endstop and X/Y on their endstops. `sensorless` is also no Z probe, but adds TMC StallGuard X/Y homing. Both omit the probe and bed-mesh sections. See the [README](../README.md#bed-leveling-and-probing).

### Probe pins and offsets

Pins come from the selected board unless overridden. X/Y offsets are the probe's position relative to the nozzle; `z_offset` is the trigger height. Measure them with `PROBE_CALIBRATE`.

### XY homing

`endstop` uses physical switches. `sensorless` uses TMC StallGuard: the driver detects a stall when the carriage hits the frame limit. Sensorless needs real DIAG pins and tuned `driver_SGTHRS`/`driver_SGT` values, plus the generated `HOME_SEQ` macro. See [Klipper's guide](https://www.klipper3d.org/TMC_Drivers.html#sensorless-homing).

### Z homing

By default Z homes with the selected probe through `probe:z_virtual_endstop`. Choose `endstop` only if you have a physical Z endstop wired; selecting `none` or `sensorless` forces this automatically. `G32` and `PRINT_START` home X/Y, move to the bed centre, home Z, level (`QUAD_GANTRY_LEVEL` or `Z_TILT_ADJUST`), then home Z again. For probe homing the generated `[safe_z_home]` uses the bed center; with a physical endstop, pass `--z-endstop-x/--z-endstop-y` with the measured switch position and `[safe_z_home]` homes there, so the final Z re-home is a plain `G28 Z0`. Without those coordinates the section is omitted, so Z homes at the XY home corner, not mid-bed, and the final re-home repeats the XY home. Add `[safe_z_home]` yourself with the measured switch position if the switch is elsewhere.

### Starter sections

The generated `PRINT_START`/`PRINT_END` macros, bed mesh and input-shaper placeholders are starting points. The bed-mesh bounds are calculated from the bed size, build limits and probe offsets, the probe count scales with the mesh, and `PRINT_START` heats the bed, soaks it, homes, levels and runs `BED_MESH_CALIBRATE` while the bed is still hot; with no Z probe, the mesh section is omitted. Set the soak at generation time with `--bed-soak` (or the form's heat-soak field), edit `variable_soak` in `[gcode_macro PRINT_START]` afterwards (120 s by default), or override it per print with `SOAK=` from the slicer. Tune everything after the basic checks pass.

## Output

### Bundle name

Names the output folder and downloaded artifact. Only letters, numbers, hyphens and underscores are used.

### Generated files

`printer.cfg` is the configuration to copy into `~/printer_data/config/`. `FIRMWARE.md`, `VERIFY.md` and `manifest.json` are references for setup and commissioning.

### What still needs a computer

Copying files to the host, flashing firmware, finding serial/CAN IDs and calibration require a terminal. See [HOST_SETUP.md](HOST_SETUP.md).
