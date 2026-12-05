# Data model and extension guide

All data lives in two JSON files. There are no external dependencies, and the
runtime never reads the `reference/` directory — it is kept only as provenance.

## `data/printers.json`

```
printers[]
  id, name, short_label, kinematics, leveling ("quad_gantry_level" | "z_tilt"), z_motors
  derive_geometry  optional; derive leveling geometry from the build instead of sizes
  revisions[]      id, label, notes
  defaults         speeds, distances, microsteps, homing and leveling settings
  sizes            "250" | "300" | "350":
                     xy_max, x_max, y_max, z_max,
                     gantry_corners + points   (flying-gantry CoreXY)
                     z_positions + points      (moving-bed CoreXY)
                     park                      (derived rear-park coordinates)
                     bed_heaters: {dc_watts, ac_watts}
                                                typical bed heater for the size
```

`bed_heaters` supplies the planning wattage `WIRING_AND_BOM.md` uses when
`--bed-watts` is left blank. They are typical, not a kit specification: a
custom bed is estimated from its area instead (0.4 W/cm2 DC, 0.6 W/cm2 AC).

`xy_max` is the preset square-bed limit; `x_max` and `y_max` are the per-axis
travel limits used by `[stepper_x]` and `[stepper_y]`, and `z_max` is the Z
travel limit. The CLI `--build-x/y/z` overrides these at generation time and
`--bed` accepts non-preset values. A custom bed, an X/Y build override, or a
profile with `derive_geometry` regenerates the QGL/Z-tilt corners, Z positions
and points from the final dimensions (the probe points are clamped to the bed),
with a warning to measure them. `--gantry-corners`, `--z-positions` and
`--level-points` replace the derived values and are recorded under
`selection.geometry` in `manifest.json`.

The printer profile's `defaults` block supplies the Z rotation distance, gear
ratio and motion limits. `--z-rotation-distance`, `--z-gear-ratio`, the five
motion-limit flags and the advanced form fields override them; a `none` gear
ratio clears the profile value. Overrides are recorded as `selection.machine`
in `manifest.json` so `--from-manifest` can reproduce the bundle exactly.

`--frame-outer-x/y/z`, `--frame-inner-x/y/z`, `--rail-travel-x/y`,
`--gantry-x/y`, `--toolhead-clearance`, `--toolhead-width/depth`,
`--chamber-item`, `--extrusion-width` and `--frame-margin` are optional measured
inputs for the frame fit check. They are recorded under `selection.frame` and
reproduced by `--from-manifest`. `selection.frame.toolheads` and
`selection.frame.chamber_items` are lists of canonical strings:
`name,left,right,front,back[,height]` and
`name,wall,width,depth,height[,quantity]`. `corexycfg.geometry` converts an outer
size and a clear opening with `outer = inner + 2 x extrusion`, then compares the
opening, rail travel and gantry cut lengths with
`max(bed, build, rail travel) + toolhead clearance + wall equipment protrusion + 2 x margin`.
Wall length, floor/ceiling area and inner height are checked separately. The
report is `FRAME_FIT.md`; it is a planning check, not a frame design or mounting
layout, and the generator never invents a frame dimension.

`selection.frame.joint` (`x_continuous`, `y_continuous` or `corner_cube`) and
`selection.frame.corner_cube` select the extrusion joint. `selection.frame.profile`
names a `2020`, `2040_upright`, `2040_flat`, `3030` or `4040` profile, and
`selection.frame.derive` makes the outside size a minimum built from the fit's
required opening plus the profile dimensions. When the outside X/Y/Z, extrusion
width or profile, and joint are present, `corexycfg.geometry.frame_cut_list`
derives four X rails, four Y rails and four posts (plus any measured gantry
beams) and `CUT_LIST.md` records the arithmetic. These are calculated cuts for
the stated joint, not a structural check; kerf, tapping, panel grooves, mitres
and the bed/gantry layout are outside it.

`leveling` selects both the emitted Klipper section and the command used in the
`G32` macro. `z_motors` determines how many `stepper_*` sections are rendered;
`xy_drives` and `z_motor_options` list the combinations the form offers, and
`xy_drive` (`ab` or `awd`) picks regular CoreXY or `generic_cartesian`. AWD boards
add `x1` and `y1` driver roles next to `x` and `y`; the board must have a matching
`z0` … `zN-1` set of pin entries. On an eight-driver board `x1`/`y1` reuse the E0
and spare sockets, so `corexycfg.model.awd_needs_toolhead` reports it and the
generator requires a toolhead board that drives the extruder.

## `data/boards.json`

```
boards[]
  id, name, confidence ("verified" | "derived"), sources[], notes[]
  host                        optional note for M8P CB1/CM4 setups
  firmware_options[]
    id, label, mcu, bootloader, clock, note
  driver
    type (tmc2209 | tmc5160), mode (uart | spi_bus | spi_software)
    sense_resistor             {default: ...} or {xy: ..., z: ..., e: ...}
    run_current                {xy: ..., z: ..., e: ...}
    extra                      shared Klipper driver options
    spi                        {miso, mosi, sclk} for spi_software
    per_motor                  optional overrides keyed by motor name
    hv                         optional 48 V driver: type (tmc5160/tmc2160),
                               mode, spi_bus or spi pins, sense_resistor,
                               roles (default: every socket)
  pins
    x, y, z0, z1, z2, z3, e    {step_pin, dir_pin, enable_pin, endstop_pin, driver_pin}
    e also has heater_pin, sensor_pin
    bed                        {heater_pin, sensor_pin}
    probe_pin, fan_pin, hotend_fan_pin, controller_fan_pin, caselight_pin
  variants[]
    id, label, firmware        firmware option id used by default
    override                   deep-merged over pins / driver / supply above
  supply                      every board records its input; driver_hv is null
                              when the board has no high-voltage driver input
    board_input               e.g. "12/24 V"
    driver_hv                 e.g. "48 V (HV input)", or null when there is none
    hv_drivers                optional count, when only some driver sockets are HV
    bed_output_amps           optional; the vendor's BED output rating
    note, source              what HV feeds and where the rating comes from
```

`z0` renders as `[stepper_z]`; `e` renders as `[extruder]`.

`supply.driver_hv` records that the board has an HV driver input, but 48 V also
needs the driver that fills its HV sockets: the base `type`
(`tmc5160`/`tmc2160`), a `per_motor` override, or a `driver.hv` block. `hv`
names the HV module (`tmc5160` or `tmc2160`), its mode and pins (`spi_bus`, or
`spi` with miso/mosi/sclk for software SPI), its `sense_resistor`, and the
`roles` it fills (omit `roles` when every socket takes the module). The
generator uses it only for a 48 V build, so the board's 24 V output keeps its
TMC2209 sections; a board with an HV input but no recorded HV driver map stays
on 24 V, and the error names the missing map. The 48 V rail feeds the driver sockets only, so
the board input, bed, hotend and fans stay on 24 V and `WIRING_AND_BOM.md` shows
both supplies. `hv_drivers` records boards where only some sockets are high
voltage (Leviathan's two TMC5160s) and is the number of HV sockets: the roles
using an HV driver must not exceed it, but the map may leave an HV socket empty
(the Spider King's fourth 55 V socket carries no role). A variant can override
`supply` as well as pins and driver data: the Spider 1.0/1.1 variant sets
`driver_hv: null` because only v2.2 and v3.0 have 60 V driver sockets. A board
without the block, or with `driver_hv: null`, rejects 48 V. `bed_output_amps` is the vendor's BED output rating; the plan
shows it as the wattage a 24 V DC bed may draw (amps × 24 V), and without it uses
10 A as a stated planning threshold. An AC bed is sized from mains wattage and
voltage instead, so the board's BED limit does not apply to it. Only add `supply` values from
a vendor specification; do not guess them.

## `data/toolheads.json`

```
toolheads[]
  id, manufacturer, name, confidence, sources[], notes[]
  connections[]               ["can", "usb"] - subset selectable with --connection
  variants[]                  optional driver overrides, e.g. tmc2209 / tmc2240
  firmware
    mcu, bootloader, clock, can_pins, usb_pins, can_speed
    bootloader_offset_kib, clock_mhz   numbers the prose must agree with
  hardware_verified           optional YYYY-MM-DD a board was measured pin by pin
  driver
    type (tmc2209 | tmc2240 | tmc5160), mode (uart | spi_bus | spi_software)
    driver_pin, spi_bus | spi{miso,mosi,sclk}, sense_resistor, run_current, extra
  pins
    extruder                  {step_pin, dir_pin, enable_pin, driver_pin, heater_pin, sensor_pin}
    fan_pin, hotend_fan_pin, neopixel_pin, probe_pin, endstop_x, endstop_y
    adxl                      {chip, cs_pin, spi_bus | spi{miso,mosi,sclk}, axes_map?}
                              omit if none; axes_map defaults to x,y,z
                              axes_map_confirmed: optional YYYY-MM-DD proof date
```

Pins are stored **without** an MCU prefix. The renderer adds `toolhead:` (with
Klipper's `!`, `^` and `~` modifiers preserved) and emits `[mcu toolhead]` using
`canbus_uuid` for CAN or `serial` for USB. A toolhead probe pin replaces the
mainboard probe pin; a toolhead fan pin replaces the mainboard fan pin. Endstop
pins are emitted as commented alternatives.

## `data/can_adapters.json`

```
adapters[]
  id, manufacturer, name, mcu, firmware, sources[], notes[]
```

USB-to-CAN adapters used when a mainboard has no native CAN bus
(`can.native` is `false` or `unknown`). They are host-side hardware: the
renderer only documents them in `printer.cfg`, `FIRMWARE.md`, `VERIFY.md` and `WIRING_AND_BOM.md`,
and never emits a Klipper section for them. Select with `--can-adapter`; it is
rejected unless the toolhead uses `--connection can`.

## `data/mains.json`

```
mains[]
  id, label, voltage, frequency
```

The wall supplies the generator can size for: 100 V / 50 or 60 Hz (Japan), 110 V /
60 Hz (Taiwan), 120 V / 60 Hz and 240 V / 60 Hz split-phase (North America),
127 V / 60 Hz (Brazil), 220 V / 60 Hz (South Korea) and 230 V / 50 Hz (Europe, UK,
Australia, most of Asia and Africa). Select with `--mains`; the default is
`na_120_60`. Only the AC bed parts (SSR, fuse, wire) and the PSU input note use
it: `printer.cfg` is unaffected, and the bed wattage is read as the heater's
rating at the selected voltage.

## `data/thermistors.json`

```
thermistors[]
  id, label, sensor_type, note, source
```

Klipper `sensor_type` names for the bed sensor. Select with `--bed-thermistor`;
when it is omitted `[heater_bed]` keeps the `REPLACE_WITH_YOUR_THERMISTOR`
placeholder. A PT1000 needs a MAX31865 amplifier and is not offered here. The
hotend thermistor still comes from `data/toolhead_components.json`.

## `data/probes.json`

```
probes[]
  id, name, section (probe | bltouch | beacon | cartographer | none | sensorless)
  uses_pin, needs_control_pin, virtual_endstop
  x_offset, y_offset, serial_placeholder (serial probes), source, notes
```

Select with `--probe`; override pins/offsets with `--probe-pin`,
`--probe-control-pin`, `--probe-x-offset` and `--probe-y-offset`. Sensorless
homing emits a commented TMC StallGuard example rather than active settings.

## `data/toolhead_designs.json` and `data/toolhead_components.json`

`toolhead_designs.json` holds **mechanical** toolhead designs (Stealthburner, A4T,
Dragon Burner, Xol, etc.) with designer name, project URL, licence, compatible
printers, typical cooling/RGB notes and suggested component ids, including the typical
hotend fan size. It is derived from
the curated [Awesome-Toolheads](https://github.com/SartorialGrunt0/Awesome-Toolheads)
list. This is mechanical metadata only — it does not contain electronics pin maps.

`toolhead_components.json` holds the selectable components:

```
extruders[]  id, name, gear_ratio, rotation_distance, full_steps_per_rotation, run_current, source, notes
hotends[]    id, name, max_temp, thermistor, nozzle_diameter, source, notes
motors[]     id, name, full_steps_per_rotation, run_current, rated_current, source, notes
fans[]       id, name, count, source
hotend_fans[]  id, name, size, source
rgb[]        id, name, chain_count, color_order, source
```

`rated_current` is the vendor's continuous rating, not its peak. For the
extruder, `extruders[].run_current` is the component maker's recommendation and
`motors[].run_current` is the selected motor's setting; the generator writes the
lower of the two so neither is exceeded. A `run_current` above the motor's
rating produces a compatibility warning, as does a driver current above 80% of
its TMC rating.

A design may carry `hotend_fan`, the id of its typical heatsink fan (for example
`hotend_4010` on Stealthburner); that becomes the default when no `--hotend-fan`
is given.

Select with `--toolhead-design`, `--extruder`, `--hotend`, `--motor`, `--fans`,
`--hotend-fan` and `--rgb`. Values are editable starting points; the generator
warns that they must be calibrated and verified on the printer.

## `data/motion_motors.json`

```
motors[]  id, name, rated_current, full_steps_per_rotation, source, notes
          chamber_rated, insulation_class_c, min_ambient_c, max_ambient_c,
          temperature_source        optional; high-temperature motors only
```

The X, Y and Z stepper motors. `rated_current` is the vendor's rated current
per phase (1.5 A for a generic NEMA 17, 1.68 A for the LDO 42STH40-1684AC, and
so on). `full_steps_per_rotation` is 200 for a 1.8° motor and 400 for a 0.9°
motor; any value other than 200 is written as `full_steps_per_rotation` to that
axis's `[stepper_*]` sections (including each AWD stepper), because Klipper
otherwise assumes 200 and the axis moves half the commanded distance. Select
one per axis with `--x-motor`, `--y-motor` and `--z-motor`, or pass a custom
rating from the motor label with `--x-rated-current`, `--y-rated-current` or
`--z-rated-current`; a catalog id and a custom rating are mutually exclusive,
and a custom rating assumes a 1.8° motor. The rating is a safety check only:
when the board's `run_current` for that driver role is higher,
`selection.compat_warnings` names the axis and the generator never changes
`run_current`.

`chamber_rated` marks a motor the vendor sells for high-temperature or enclosed
3D-printer use. With `--xy-motor-mount chamber` (the default), the enclosure
warning clears when both the selected X and Y motors include the `--chamber-temp`
value in a published `max_ambient_c` (and, when present, `min_ambient_c`). A
published maximum is authoritative. When `max_ambient_c` is `null`, a
chamber-rated Class H motor (insulation 180 °C or higher) gets a documented
60 °C engineering allowance in `corexycfg.model`; that is a conservative policy,
not a vendor ambient rating, and it warns above 60 °C. With
`--xy-motor-mount outside`, the motors are declared to sit outside the heated
volume, so the chamber check does not apply; the bundle instead asks for the
local air at the motors to be measured. `insulation_class_c` records the
vendor's class, and `temperature_source` links the data. The StepperOnline
17HS19-2504S-H, for example, is Class H 180 °C but its drawing rates ambient at
-10 to +50 °C, so it clears a 50 °C chamber and warns at 60 °C. The Phytron ZSS
43.200.2,5 is Class F 155 °C but rated -30 to +80 °C ambient, so it covers an
80 °C chamber. The LDO HT motors and SIBOOR's 42STH48 Motor 1.8 Degree
(2504 Class H, 185 °C) publish no ambient figure, so they use the 60 °C Class H
allowance.

`data/motor_vendors.json` is a sourcing reference: each vendor's NEMA 17 and
NEMA 14 lineups, their role (manufacturer, OEM, kit supplier) and any known kit
models. It never feeds the generator; the extruder motor selector only offers
models in `toolhead_components.json`, because those are the ones with published
rated currents.

## `manifest.json`

Every bundle records how it was produced so a configuration can be audited or
rebuilt later:

```
schema_version       layout version of this file (currently 1)
generator_version    generator release that wrote the bundle
generated_on         ISO date the bundle was written
selection            printer, revision, bed/build area, board, variant, firmware,
                     toolhead, wiring (direct, can or usb), connection, can_adapter,
                     homing, probe, components
                     (extruder, hotend, motor, fans, hotend_fan, rgb)
                     motion_motors (per axis: a catalog id or custom rating)
                     probe_pins/probe_offsets, diag_pins, z_endstop, bed_soak,
                     frame (optional outer/inner/rail/gantry measurements,
                            joint/corner_cube, per-toolhead clearances and
                            chamber equipment; CUT_LIST.md when cuts apply)
                     power (bed type and watts, hotend_watts, psu_voltage,
                            enclosed, chamber_temp and xy_motor_mount)
                     geometry (gantry_corners, z_positions or points overrides)
                     machine (z_rotation_distance, z_gear_ratio and motion limits)
assumptions          toolhead_accelerometer: chip and axes_map the bundle was
provenance           klipper (pinned commit) and data_sha256 of data/*.json
                     rendered with; an audit trail, not a rebuild input
pin_data_confidence  how well the board pin data is sourced (verified/partial)
sources              config files and vendor references the bundle is based on
validation           errors, warnings and the user input still required
```

`schema_version` changes only when the layout changes in a way that can break a
reader: a field renamed, removed, or changed from a value to an object. Adding a
new field does not need a bump. Consumers should check it before reading
`selection`:

```python
import json
manifest = json.loads(open("manifest.json").read())
if manifest.get("schema_version") != 1:
    raise SystemExit("bundle written by a newer generator; regenerate it")
```

Bump `MANIFEST_SCHEMA_VERSION` in `generate.py` and the number above together
when that happens.

A bundle can be regenerated from its own manifest, for example after the pin data
or firmware notes change:

```
python generate.py --from-manifest out/my-printer/manifest.json
python generate.py --from-manifest out/my-printer/manifest.json --out out/rebuilt
```

Without `--out` the bundle is written to `out/<config-name>`; the printer, board,
toolhead, adapter, components, probe pin and offsets, DIAG pins, Z endstop XY and
bed soak all come from the file. A recorded value that merely restates the probe
or family default is not passed back, so a later data change still updates it.

## Adding a board

1. Obtain the official upstream template (or Klipper generic file if no upstream
   template exists) and place it in `reference/`. Record the URL and commit or
   date in `docs/RESEARCH.md`.
2. Extract pin values. The helpers `reference/_extract.py` and
   `reference/_summary.py` produce a compact view of every section.
3. Add a `boards.json` entry. Use `variants` for board revisions whose pins or
   MCU differ (Octopus Pro V1.0 MCU variants, Spider 2.2, Octopus Pro V1.1).
4. Set `confidence: "derived"` if no official upstream template backs the data.
   The renderer and validator will then warn users automatically.
5. Add a test that asserts a few distinctive pins and the firmware option.

## Adding a printer revision

If a revision changes only harnessing or part locations, add a `revisions[]`
entry with an explicit "no electrical differences encoded" note. If it changes
pins or geometry, model it as a board variant or a size override with a cited
source — do not silently change defaults.

## Validation rules

`corexycfg/validate.py` checks:

- duplicate or missing sections, malformed entries and unresolved `None` values
- bed-size consistency (`position_max` matches the selected size table)
- required sections for the chosen leveling method
- pins reused by multiple roles (warning)
- placeholder values that require user input
- board-confidence and ambiguous-variant warnings
- compatibility warnings: unsupported extruder/hotend for a design, fan mismatch,
  unmapped toolhead-board/design pairing, build area vs bed size

Structural validation is necessary but not sufficient. Klipper's own
[Configuration checks](https://www.klipper3d.org/Config_checks.html) remain the
final authority before a printer is powered on.
