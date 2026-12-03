"""Build the Klipper MCU dictionaries the config-load tests need.

Klipper resolves `spi_bus` and `i2c_bus` names, and pin names, from the
firmware's own protocol dictionary: `spi4` exists only in a chip build that
enables it, so the Leviathan config (X/Y drivers on `spi4`, exactly as Klipper's
own reference sets them) cannot load against an STM32F407 dictionary. The load
tests therefore use one dictionary per mainboard MCU from `data/boards.json`,
plus an RP2040 one for the USB toolhead boards.

    python tools/klipper_dicts.py <klipper checkout> <output directory>

Each dictionary is Klipper's `out/klipper.dict` after building the matching
`test/configs/<chip>.config`.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# Board MCU (data/boards.json) -> Klipper test config. The H723Z6 is the same
# silicon as the H723 with a package suffix, so the two share a build.
MCU_CONFIGS = {
    "STM32F407": "stm32f407",
    "STM32F429": "stm32f429",
    "STM32F446": "stm32f446",
    "STM32G0B1": "stm32g0b1",
    "STM32H723": "stm32h723",
    "STM32H723Z6": "stm32h723",
}
TOOLHEAD_CONFIG = "rp2040"
CONFIGS = sorted(set(MCU_CONFIGS.values()) | {TOOLHEAD_CONFIG})
DICT_SUFFIX = ".dict"


def run(command: list[str], cwd: Path) -> None:
    result = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True)
    if result.returncode:
        tail = "\n".join((result.stdout + result.stderr).splitlines()[-20:])
        raise SystemExit(f"{' '.join(command)} failed in {cwd}:\n{tail}")


def build(klipper: Path, out: Path) -> list[Path]:
    """Build every dictionary into ``out`` and return their paths."""
    out.mkdir(parents=True, exist_ok=True)
    built: list[Path] = []
    for name in CONFIGS:
        source = klipper / "test" / "configs" / f"{name}.config"
        if not source.is_file():
            raise SystemExit(f"{source} is missing; is {klipper} a Klipper checkout?")
        print(f"==> {name}", flush=True)
        (klipper / ".config").write_text(
            source.read_text(encoding="utf-8"), encoding="utf-8"
        )
        run(["make", "olddefconfig"], klipper)
        run(["make", "-s"], klipper)
        target = out / f"{name}{DICT_SUFFIX}"
        target.write_bytes((klipper / "out" / "klipper.dict").read_bytes())
        run(["make", "clean"], klipper)
        built.append(target)
    return built


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(
            "usage: python tools/klipper_dicts.py <klipper checkout> <output dir>",
            file=sys.stderr,
        )
        return 2
    built = build(Path(argv[1]).resolve(), Path(argv[2]).resolve())
    print(f"built {len(built)} dictionaries in {argv[2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
