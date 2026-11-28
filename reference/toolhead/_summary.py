"""Development helper: compact summary of downloaded toolhead configs."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEYS = ("step_pin", "dir_pin", "enable_pin", "uart_pin", "cs_pin", "spi_bus",
        "heater_pin", "sensor_pin", "pin", "endstop_pin", "sensor_type",
        "cs_pin", "control_pin", "run_current", "sense_resistor")


def parse(path):
    sections = {}
    current = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            if current is None and line.lower().startswith("# to use"):
                pass
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            sections.setdefault(current, {})
            continue
        if ":" in line and current:
            k, v = line.split(":", 1)
            sections[current][k.strip()] = v.strip().split("#")[0].strip()
    return sections


for cfg in sorted(HERE.glob("*.cfg")):
    print("=" * 78)
    print(cfg.name)
    for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines()[:8]:
        if line.startswith("#"):
            print("  " + line)
    data = parse(cfg)
    for section in ("mcu", "extruder", "tmc2209 extruder", "tmc2240 extruder",
                    "tmc5160 extruder", "probe", "bltouch", "fan",
                    "heater_fan hotend_fan", "heater_fan toolhead_fan",
                    "adxl345", "neopixel sb_leds", "filament_motion_sensor motion_sensor",
                    "stepper_x", "stepper_y"):
        if section in data:
            vals = data[section]
            picked = [f"{k}={vals[k]}" for k in KEYS if k in vals]
            print(f"  [{section}] " + " ".join(picked))
