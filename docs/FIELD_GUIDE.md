# Field guide

Quick explanations for every choice in the guided form. Each answer also appears
in the form's chat helper. For full installation steps see
[HOST_SETUP.md](HOST_SETUP.md); for where values came from see
[RESEARCH.md](RESEARCH.md).

## Machine and size

### Printer family

`flying_gantry` means the gantry moves up and down while the bed stays fixed. It has four Z motors and uses `QUAD_GANTRY_LEVEL`. `moving_bed` means the gantry stays at one height and the bed rises and falls. It has two, three or four Z motors and uses `Z_TILT_ADJUST`. Choose by how your printer is built, not by brand. AWD (four XY motors) is available on both frames. Any bed size other than the 250/300/350 presets derives the leveling geometry from your dimensions, so a non-Voron frame needs no separate profile.

### Bed size

Use 250, 300 or 350 mm to keep the built-in preset tables. Any other number is a custom bed: the generator derives the QGL/Z-tilt corners, positions and points from the build dimensions and warns you to measure them against your frame. The travel limits default to the bed size, so a custom bed also gives a custom build area.

### Mains supply

Pick the supply at your wall socket so the AC bed parts and the PSU note match it: North America is 120 V / 60 Hz (240 V split-phase is listed too), Europe, the UK, Australia and most of Asia and Africa are 230 V / 50 Hz, Japan is 100 V at 50 Hz in the east and 60 Hz in the west, Taiwan is 110 V / 60 Hz, South Korea 220 V / 60 Hz and Brazil 127 V / 60 Hz. `WIRING_AND_BOM.md` sizes the AC bed SSR, fuse and mains wire from watts ÷ the selected voltage, and states that the PSU input must accept the same voltage and frequency. `printer.cfg` does not change. The bed wattage is taken as the heater's rating at that voltage, so a heater rated for another mains voltage delivers the voltage ratio squared of its rating.

### Enclosure

Choose **Enclosed — X/Y motors inside the chamber**, **Enclosed — X/Y motors outside**, or **Open frame**. For an enclosed printer, enter the peak air temperature (60 °C is the form default and suits a heated chamber; lower it for a passive enclosure). The supply budget does not change: it is always sized so the supply runs at no more than 80 % of its rating at full load.

With the motors **inside the heated chamber**, a published ambient range is authoritative. The StepperOnline 17HS19-2504S-H publishes −10 to +50 °C, so it clears a 50 °C chamber but warns at 60 °C. When a chamber-rated motor publishes no ambient range, a Class H (180 °C or higher) motor gets a documented **60 °C engineering allowance**: it clears a 60 °C chamber and warns at 61 °C. That covers LDO's Class H 180 °C motors and SIBOOR's 42STH48 Motor 1.8 Degree (Class H 185 °C). The allowance is not a vendor rating — it leaves at least 120 °C of the insulation class for winding rise — so treat 60 °C as the ceiling, not as proof for a hotter chamber. The Phytron ZSS 43.200.2,5 publishes −30 to +80 °C ambient (Class F), so it covers a 60–80 °C chamber; check its lower torque, 8-lead wiring and cost first. When the warning clears, the BOM prints the basis it was checked against.

**Outside the heated chamber** describes a printer built so the motors sit beyond the heated volume — longer rails or a longer belt path through the chamber wall, as RatRig does. The chamber temperature then does not set the motor rating, so the warning does not apply. This is a declaration, not a measurement: with the chamber hot, measure the air at each motor and keep it within the vendor's published ambient range, including heat conducted through the shaft and belt. Nothing else in `printer.cfg` changes.

### Bed thermistor

Pick the sensor fitted to the bed plate (Generic 3950, Semitec 104GT-2 or 104NT-4, EPCOS 100K, Honeywell 100K, NTC MGB18). Its Klipper name is written to `[heater_bed] sensor_type`; leaving it blank keeps the `REPLACE_WITH_YOUR_THERMISTOR` placeholder, which `--strict` fails on. A PT1000 needs its own amplifier section and is not offered here.

### XY pulleys and filament

The XY `rotation_distance` comes from the printer profile (40 mm, a 20T GT2 pulley). Select 16T to use 32 mm instead if your XY motors drive 16T pulleys; both axes share the value. `filament_diameter` is 1.750 mm by default; select 2.85 mm only for a 3 mm-filament setup.

### Bed heater power

DC (the default) means a 24 V bed pad switched by the mainboard's bed output. AC means a mains silicone heater switched by an SSR, with the board bed output driving the SSR's DC control input. The choice changes `WIRING_AND_BOM.md` only: `printer.cfg` keeps the same `[heater_bed]` section either way, and the bed output is still the pin Klipper switches. An AC bed needs a fuse or breaker, an SSR on a heatsink, mains-rated wire, a thermal fuse and protective earth bonding; `WIRING_AND_BOM.md` lists those parts and the wiring order, sized for the selected mains voltage.

### Bed and hotend heater wattage

`WIRING_AND_BOM.md` sizes the 24 V PSU from the heater ratings and the selected parts, then gives the branch fuses (bed, mainboard, toolhead), the PSU feed fuse and wire, the distribution block and the PSU's own mains input: the current it draws at the selected mains voltage, an inlet fuse or breaker, and a warning when the bed and supplies together exceed the 80 % rule for a typical 15 A (120 V) or 16 A (230 V) branch. A DC bed is sized from its wattage at 24 V (the current is watts ÷ 24), and the plan states the board's BED output as the wattage it can switch (240 W on a 10 A output); a bed above that is shown with the external MOSFET and fuse its wiring needs. An AC bed is sized from its mains wattage and voltage instead, so the board's BED limit does not apply: the board only switches the SSR control. A DC bed above roughly 350 W is shown both ways: one supply for everything, or a separate bed supply plus the smaller supply for the rest. Leave both blank to use the typical bed heater for the selected size (250 mm: 250 W DC / 300 W AC; 300 mm: 360 W DC / 500 W AC; 350 mm: 490 W DC / 750 W AC) and a 100 W hotend. A custom bed is estimated from its area. Always prefer the label on the heater you actually have, especially for a DC bed above roughly 350 W, which needs its own supply or an external MOSFET.

### Motor supply voltage

24 V (the default) runs the motors, board, bed, hotend and fans from one supply. 48 V is only offered where the board's recorded driver map names an HV-rated part for its HV sockets, because `printer.cfg` has to name the driver each socket takes: the Kraken's onboard TMC2160, the Leviathan's two TMC5160 sockets, and the TMC5160 maps for the Octopus Pro, Manta M8P, Octopus Max EZ, Super8/Super8 Pro (all sockets), Super 8 HV (all eight sockets), Spider 2.2 and 3.0 (X and Y sockets only, M1/M2) and Spider King (X, X2 and Y, three of its four 55 V sockets) qualify. Spider 1.0/1.1 has no 60 V socket, so that board version rejects 48 V. A board with an HV input but no recorded HV driver map is rejected until its sockets are mapped, so its driver sections never claim to be 48 V. The 48 V rail feeds those driver sockets only, so the board input, bed, hotend, fans and toolhead (including its extruder motor) still need 24 V. The generated `printer.cfg` configures TMC5160 for the HV sockets; fit that module there. A TMC2209 (29 V) or TMC2208/TMC2240 (36 V) module must not go in an HV socket. Set the board's driver voltage jumpers to HV and bond the 48 V supply's 0 V to the 24 V rail's 0 V. Choosing 48 V on a board without that input is rejected, and `WIRING_AND_BOM.md` then shows two supplies with their own fuse and wire sizes.

### Wiring and BOM

`WIRING_AND_BOM.md` is generated from the same selections as `printer.cfg` and covers the bed heater and its supporting parts (AC or DC), the 24 V PSU budget, every mainboard connection chosen (steppers, endstops, probe, heaters, thermistors, fans, lights, bed, host link) and the toolhead link: native CAN, a USB-to-CAN adapter, USB data with a separate power harness, or direct wiring back to the mainboard when no toolhead board is selected. It ends with a bill of materials (chosen parts and the supporting hardware still to buy), a before-power checklist and any pin-data warnings. Treat it as a planning document and check the pin against the board silkscreen before connecting anything.

### Build area X/Y/Z

These are the software travel limits. By default X and Y follow the bed size and Z follows the family preset. Override them if your frame allows more or less travel than a square bed implies. Overrides or a custom bed derive the QGL/Z-tilt geometry from the new dimensions, keeping probe points on the bed; verify it against your frame or enter measured values in the advanced form fields (`--gantry-corners`, `--z-positions` and `--level-points` on the CLI).

### Frame fit check

This is an optional measured check, not a frame design. Enter the frame's outer size (outside faces of the extrusions) or its clear inner opening in X, Y and Z, the usable rail travel, the X and Y gantry cut lengths, and the clearance around every toolhead. Add the extrusion width (20 for 2020, 30 for 3030) when you want the outer and inner sizes converted, and an edge clearance if you want space left at each bed edge.

Toolhead clearance is measured from the nozzle to each edge of the carriage with the fans, probe and cable chain fitted: `name,left,right,front,back[,height]` in millimetres. Add one line per toolhead, so a toolchanger reports each one. `left + right` is the X envelope and `front + back` is the Y envelope. The older `--toolhead-width`/`--toolhead-depth` pair is a shorthand for one centred toolhead; do not combine it with per-toolhead lines.

Chamber equipment is entered as `name,wall,width,depth,height[,quantity]`, where wall is `left`, `right`, `front`, `rear`, `floor`, `ceiling` or `external`. Width, depth and height are the item's X, Y and Z envelope. A rear-wall PTC heater or carbon filter adds its depth to the required Y opening; a side fan adds its width to the required X opening. Items on the same wall use the largest protrusion, not the sum, because they can sit side by side. Their widths still have to fit along that wall, and floor/ceiling items have an area check. An external item such as a CPAP blower is recorded but not counted inside the chamber; check its hose route and port separately. Typical entries are `PTC heater,rear,120,60,140,1`, `carbon filter,rear,120,60,120,1`, `circulation fan,left,25,120,120,2`, `CPAP blower,external,120,100,80,1`, `electronics bay,external,400,300,150,1`, `spool holder,external,250,250,200,1`, `camera,ceiling,40,40,30,1` and `toolhead dock,right,80,120,150,1`; measure your own parts rather than treating these as recommendations.

The required opening is `max(bed, build, rail travel) + toolhead left/right (or front/back) clearance + wall equipment protrusion + 2 x margin`. The report compares that with the clear opening in X and Y, compares the rail travel with the build width and depth, compares each gantry cut length with the opening it has to span, checks the sum of equipment widths on each wall, checks floor/ceiling footprint area, and checks the tallest toolhead or chamber item against the inner frame height. It writes `FRAME_FIT.md` beside the config and adds any failure to the bundle warnings. All values come from you, the selected profile, or the explicit derived minimum; nothing is inferred from the bed size alone.

The check deliberately stops at measured clearances. It does not choose 2020/3030/4040, validate beam deflection, lay out mounts, size airflow or heater power, or check the bed stack, gantry, cable chain, electronics bay, panels or doors. It also does not certify that 2020 or 2040 is strong enough: section, orientation, span, joint stiffness, bracing and panel shear all affect deflection, and bracing cannot replace beam depth in the bending direction. Those remain design decisions for your printer's CAD/BOM and, for structure, an engineer. The chamber height check compares the tallest item with the inner frame height; it is not a full Z-stack check. Outer and inner measurements are converted with `outer = inner + 2 x extrusion width`; if you supply both, the report checks them against each other. Rail travel is usable carriage travel, not the rail's overall length, and gantry lengths are compared with the clear opening, so the joint or corner overlap still depends on your frame.

### Extrusion cut list

The cut list can start from measured outside frame X/Y/Z or derive a minimum outside size from the fit requirement. With `--frame-derive`, the outside X/Y come from the required opening (`max(bed, build, rail travel) + toolhead and wall clearance + 2 x margin`) plus the profile's transverse thickness, and outside Z comes from `--frame-inner-z` plus twice the profile's vertical thickness. It is a minimum, not a recommendation, and it does not add a structural safety factor. The cut list uses the selected bed, build/travel limits, toolhead clearance and chamber items that already drive `FRAME_FIT.md`. Physical endstop switch positions are not frame dimensions; the endstop defines the travel limit you enter, and that limit is what the opening check uses.

The generator writes `CUT_LIST.md` when the outside frame X/Y/Z (measured or derived), an extrusion profile or width, and a joint convention are available. It lists four X rails, four Y rails and four corner posts, plus any measured X/Y gantry beams, with the total frame extrusion length. Choose the joint explicitly with `--frame-joint`:

- `x_continuous` (default): the four X rails run the full outside width and cap the posts; Y rails and posts are cut to fit between them.
- `y_continuous`: the four Y rails run the full outside depth; X rails and posts fit between them.
- `corner_cube`: all twelve members butt into eight cubes of `--frame-corner-cube <mm>`.

`--frame-profile` selects `2020` (20 x 20 mm), `2040_upright` (20 mm transverse, 40 mm vertical), `2040_flat` (40 mm transverse, 20 mm vertical), `3030` or `4040`. The profile changes the fitted member lengths: for example, a 2040-upright X-continuous frame subtracts 20 mm at each Y end and 40 mm at each post end. Selecting a profile does not select a structurally adequate section.

The arithmetic is visible in the report. It assumes square ends and does not include saw kerf, tapping depth, panel grooves or deliberate end clearance; add those before cutting. A mitred frame needs a different plan. The cut list is not a structural check, so it does not answer whether 2020/2040 is strong enough for your span and bracing.

### Z rotation distance

The distance Z moves in one motor revolution: 8 mm for a TR8x8 leadscrew, 4 for TR8x4, 2 for TR8x2, and 40 mm for the Voron 2.4 Z belts. A wrong value scales every Z move and ruins the first layer. The advanced form field (`--z-rotation-distance`) replaces the profile value; blank keeps the profile.

### Z gear ratio

The belt or gear reduction between the Z motor and the screw or belt, written like `80:16` (80 teeth driven by a 16-tooth pulley). The Voron 2.4 uses 80:16; a directly coupled leadscrew has none. Blank keeps the profile, and `none` removes it (`--z-gear-ratio`).

### X/Y motion limits

Klipper has one velocity and acceleration limit for X and Y moves, so the form groups them under **X and Y axis**. `--max-velocity` is the speed ceiling in mm/s (a CoreXY frame usually runs 300–500 mm/s; rigidity and hotend flow set the real limit). `--max-accel` is acceleration in mm/s² (3000–8000 after input shaping). `--square-corner-velocity` is how much speed is kept through a corner in mm/s (5–10 is typical). All three are single `[printer]` values: Klipper applies them to every X and Y move, so there is no per-axis field to set. Blank keeps the profile value. Input shaping is the one per-axis measurement: `SHAPER_CALIBRATE` graphs X and Y separately and prints a recommended acceleration for each, so set `max_accel` to the lower of the two axes' recommendations and raise it only after both axes pass a test print.

### Z motion limits

Z has its own limits because a moving bed limits speed and a leadscrew limits acceleration. `--max-z-velocity` is Z speed in mm/s (8–15 on a moving bed, faster on a flying gantry) and `--max-z-accel` is Z acceleration in mm/s² (200–500 is typical). Blank keeps the profile value. All motion fields have a **?** button explaining the choice and the effect of getting it wrong.

### X, Y and Z motors

The motors on X, Y and Z do not change the generated motion settings: `run_current` stays whatever the mainboard data sets. What this choice adds is a safety check. Pick the motor fitted to each axis (the listed models use the vendor's rated current per phase) or choose Custom and enter the rated current printed on the motor label or datasheet. If the board's `run_current` is above that rating, the bundle's warnings name the axis and both values, so you can lower `run_current` or fit the motor the design expects. The catalog lists both 1.8° (200 steps per revolution) and 0.9° (400 steps) motors; picking a 0.9° motor writes `full_steps_per_rotation: 400` to every X, Y or Z stepper section, because without it that axis moves half the commanded distance. A custom rating assumes a 1.8° motor. Motors marked **(HT)** carry `chamber_rated: true`; their `insulation_class_c` and published ambient range come from the vendor, with `null` where no ambient figure is published. A published maximum ambient is authoritative; without one, a chamber-rated Class H motor gets the 60 °C engineering allowance described under Enclosure. The choice is recorded under `motion_motors` in `manifest.json`, and `VERIFY.md` repeats the ratings so you can check them against the labels.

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

### Z switch position

By default Z homes with the selected probe through `probe:z_virtual_endstop`, and `[safe_z_home]` moves to the bed centre first. Choose `endstop` only if you have a physical Z endstop wired; selecting `none` or `sensorless` forces this automatically. A physical switch also defaults to the bed centre, so the toolhead always homes Z over the middle of the bed. Choose **Custom X/Y position** only when your switch is elsewhere, and enter the measured millimetres in the form (or pass `--z-endstop-x` and `--z-endstop-y` on the CLI). `G32` and `PRINT_START` home X/Y, move to the safe position, home Z, level (`QUAD_GANTRY_LEVEL` or `Z_TILT_ADJUST`), then run `G28 Z0`, so the final home returns to the probe, switch or bed centre.

### Essential Start Macros

`printer.cfg` includes a separate `essential_macros.cfg` when this is enabled, so the macros can be copied, edited or replaced without touching the machine configuration. It contains `PRINT_START` (heat the bed, soak, home, level, mesh, heat the hotend), `PRINT_END` (retract, park, heaters and motors off), a calculated `[bed_mesh]` and commented `[input_shaper]` values. The bed-mesh bounds come from the bed size, build limits and probe offsets, the probe count scales with the mesh, and the mesh is omitted when no Z probe is fitted. Tune everything after the basic checks pass. With it disabled the bundle has only `printer.cfg`, and slicer macros are yours to add.

### Bed heat soak

The number of seconds `PRINT_START` waits after the bed reaches temperature before homing and meshing, so the frame and bed settle. 120 s is the default and 0 skips it. Set it when generating with `--bed-soak` (it is part of the Essential Start Macros section in the form), edit `variable_soak` in `essential_macros.cfg` afterwards, or override it per print with `SOAK=` from the slicer.

## Output

### Bundle name

Names the output folder and downloaded artifact. Only letters, numbers, hyphens and underscores are used.

### Generated files

`printer.cfg` is the configuration to copy into `~/printer_data/config/`. `essential_macros.cfg` holds the start macros, bed mesh and input shaper and must sit next to it, because `printer.cfg` includes it. `FIRMWARE.md`, `VERIFY.md`, `WIRING_AND_BOM.md` and `manifest.json` are references for setup, commissioning, wiring and rebuilds.

### What still needs a computer

Copying files to the host, flashing firmware, finding serial/CAN IDs and calibration require a terminal. See [HOST_SETUP.md](HOST_SETUP.md).
