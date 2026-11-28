"""Development helper: parse downloaded reference printer.cfg files into JSON.

Not part of the generator runtime. Run manually when refreshing reference data.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "parsed"
OUT.mkdir(exist_ok=True)


def parse(path: Path) -> dict:
    sections: dict[str, dict[str, str]] = {}
    current = None
    pending_key = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            sections.setdefault(current, {})
            pending_key = None
            continue
        if ":" not in line or current is None:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if value:
            sections[current][key] = value
            pending_key = key
        elif pending_key:
            sections[current][pending_key] += "\n" + raw.rstrip()
    return sections


for cfg in sorted(HERE.glob("*.cfg")):
    data = parse(cfg)
    (OUT / (cfg.stem + ".json")).write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"{cfg.name}: {len(data)} sections")
