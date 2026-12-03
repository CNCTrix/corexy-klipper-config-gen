"""Build the Klipper MCU dictionaries the config-load tests need.

Klipper resolves `spi_bus` and `i2c_bus` names, and pin names, from the
firmware's own protocol dictionary: `spi4` exists only in a chip build that
enables it, so the Leviathan config (X/Y drivers on `spi4`, exactly as Klipper's
own reference sets them) cannot load against an STM32F407 dictionary. The same
holds for toolhead boards, which are RP2040, STM32F072, STM32G0B1 or
STM32G431 designs rather than one chip.

So the load tests use one dictionary per mainboard MCU from `data/boards.json`
and one per toolhead chip from `data/toolheads.json`:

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

# Toolhead chip -> Klipper test config. Toolhead MCU text may carry a package
# suffix ("STM32G431CBT3") or an alternative ("RP2040 (V2 may be STM32G0B1)");
# toolhead_config() picks the first chip named.
TOOLHEAD_CHIPS = {
    "RP2040": "rp2040",
    "STM32F072": "stm32f072",
    "STM32G0B1": "stm32g0b1",
    "STM32G431": "stm32g431",
}

# Klipper ships no test config for the STM32F072 that six toolhead boards use;
# its STM32F070 config differs only in the chip selection line.
DERIVED_CONFIGS = {
    "stm32f072": ("stm32f070", {"CONFIG_MACH_STM32F070=y": "CONFIG_MACH_STM32F072=y"}),
}

# Toolheads whose data names no MCU ("see board documentation"), so no
# dictionary can be chosen for them. The audit test fails if this set and the
# catalog disagree, so a newly added unnamed board cannot slip through.
UNKNOWN_TOOLHEAD_MCUS = frozenset(
    {
        "mellow_sb2040_pro_v3",
        "mellow_sht36_lis3dh",
        "mellow_sht36_pro",
        "mellow_sht36_v2",
        "mellow_sht36_v3",
    }
)

CONFIGS = sorted(set(MCU_CONFIGS.values()) | set(TOOLHEAD_CHIPS.values()))
DICT_SUFFIX = ".dict"


def toolhead_config(mcu: str | None) -> str | None:
    """Klipper test config for a toolhead MCU description, or None if unnamed."""
    text = (mcu or "").upper()
    best: tuple[int, str] | None = None
    for chip in TOOLHEAD_CHIPS:
        index = text.find(chip)
        if index < 0:
            continue
        if best is None or index < best[0] or (index == best[0] and len(chip) > len(best[1])):
            best = (index, chip)
    return TOOLHEAD_CHIPS[best[1]] if best else None


def run(command: list[str], cwd: Path) -> None:
    result = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True)
    if result.returncode:
        tail = "\n".join((result.stdout + result.stderr).splitlines()[-20:])
        raise SystemExit(f"{' '.join(command)} failed in {cwd}:\n{tail}")


def source_config(klipper: Path, name: str) -> str:
    """Klipper's test config for one chip, derived where Klipper lacks it."""
    if name in DERIVED_CONFIGS:
        base, replacements = DERIVED_CONFIGS[name]
        path = klipper / "test" / "configs" / f"{base}.config"
        if not path.is_file():
            raise SystemExit(f"{path} is missing; is {klipper} a Klipper checkout?")
        text = path.read_text(encoding="utf-8")
        for old, new in replacements.items():
            if old not in text:
                raise SystemExit(f"{path} does not contain {old}")
            text = text.replace(old, new)
        return text
    path = klipper / "test" / "configs" / f"{name}.config"
    if not path.is_file():
        raise SystemExit(f"{path} is missing; is {klipper} a Klipper checkout?")
    return path.read_text(encoding="utf-8")


def build(klipper: Path, out: Path) -> list[Path]:
    """Build every dictionary into ``out`` and return their paths."""
    out.mkdir(parents=True, exist_ok=True)
    built: list[Path] = []
    for name in CONFIGS:
        text = source_config(klipper, name)
        print(f"==> {name}", flush=True)
        (klipper / ".config").write_text(text, encoding="utf-8")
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
