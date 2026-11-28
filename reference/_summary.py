"""Development helper: compact pin-map summary of parsed reference configs."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEYS = ("step_pin", "dir_pin", "enable_pin", "uart_pin", "cs_pin", "spi_bus",
        "endstop_pin", "heater_pin", "sensor_pin", "pin")

for path in sorted((HERE / "parsed").glob("*.json")):
    data = json.loads(path.read_text(encoding="utf-8"))
    print("=" * 70)
    print(path.stem)
    for section in ("stepper_x", "stepper_y", "stepper_z", "stepper_z1",
                    "stepper_z2", "stepper_z3", "extruder", "probe",
                    "heater_bed", "fan", "mcu"):
        if section not in data:
            continue
        vals = data[section]
        picked = [f"{k}={vals[k]}" for k in KEYS if k in vals]
        print(f"  [{section}] " + " ".join(picked))
