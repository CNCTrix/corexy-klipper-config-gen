"""Load generated configs with Klipper's own printer loader.

``ConfigFileReader`` only checks syntax. These tests run ``klippy.py`` in batch
mode against a simulated MCU dictionary, so Klipper's real configuration
loading applies: unknown sections and options, missing kinematics pieces and
board requirements fail here instead of on a printer. The ``axis:`` option that
``generic_cartesian`` needs on each carriage is exactly the kind of requirement
a syntax-only parse cannot catch.

Set ``KLIPPER_DIR`` to a Klipper checkout, ``KLIPPER_DICT`` to a mainboard MCU
protocol dictionary and ``KLIPPER_TOOLHEAD_DICT`` to an RP2040 one for the
toolhead boards AWD needs on eight-driver mainboards (Klipper's
``out/klipper.dict`` after each ``make``). CI builds both before running this
module; without them the tests are skipped so the normal suite stays dependency
free.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from generate import matrix_selections
from corexycfg.model import Catalog
from corexycfg.render import render_printer_cfg

KLIPPER_DIR = os.environ.get("KLIPPER_DIR")
KLIPPER_DICT = os.environ.get("KLIPPER_DICT")
KLIPPER_TOOLHEAD_DICT = os.environ.get("KLIPPER_TOOLHEAD_DICT")

# A no-op command: klippy exits when the batch input ends, and this keeps the
# run from depending on an empty file's end-of-file handling.
GCODE = "M400\n"

# The generator deliberately leaves these for the user to fill in. Klipper's
# loader rejects an unknown thermistor name, so the load test substitutes real
# values; they cannot mask a wiring or kinematics problem.
PLACEHOLDERS = {
    "REPLACE_WITH_YOUR_THERMISTOR": "EPCOS 100K B57560G104F",
    "REPLACE_WITH_YOUR_MCU_ID": "dummy-mcu-id",
    "REPLACE_WITH_YOUR_TOOLHEAD_ID": "dummy-toolhead-id",
}

# The generator leaves PID tuning to the user, but Klipper needs the
# coefficients before it will load a `control: pid` section at all.
PID_VALUES = "pid_Kp: 22.2\npid_Ki: 1.08\npid_Kd: 114\n"


@unittest.skipUnless(
    KLIPPER_DIR and KLIPPER_DICT and KLIPPER_TOOLHEAD_DICT,
    "set KLIPPER_DIR, KLIPPER_DICT and KLIPPER_TOOLHEAD_DICT to load configs with Klipper",
)
class KlipperLoadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.klipper = Path(KLIPPER_DIR).resolve()
        cls.dictionary = Path(KLIPPER_DICT).resolve()
        cls.toolhead_dictionary = Path(KLIPPER_TOOLHEAD_DICT).resolve()
        if not (cls.klipper / "klippy" / "klippy.py").is_file():
            raise unittest.SkipTest(f"{cls.klipper} is not a Klipper checkout")
        if not cls.dictionary.is_file():
            raise unittest.SkipTest(f"{cls.dictionary} is not an MCU dictionary")
        if not cls.toolhead_dictionary.is_file():
            raise unittest.SkipTest(
                f"{cls.toolhead_dictionary} is not an MCU dictionary"
            )
        cls.catalog = Catalog()
        cls.tmp = Path(tempfile.mkdtemp(prefix="klipper-load-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)

    @staticmethod
    def rendered(selection) -> str:
        text = render_printer_cfg(selection, "2026-01-01")
        for placeholder, value in PLACEHOLDERS.items():
            text = text.replace(placeholder, value)
        return text.replace("control: pid\n", "control: pid\n" + PID_VALUES)

    @staticmethod
    def error_lines(detail: str) -> str:
        lines = [
            line
            for line in detail.splitlines()
            if "error" in line.lower() or "shutdown" in line.lower()
        ]
        return "\n".join(lines[-40:]) or detail[-2000:]

    def load(self, name: str, text: str) -> tuple[int, str]:
        """Run one config through klippy in batch mode and return its result."""
        config_path = self.tmp / f"{name}.cfg"
        config_path.write_text(text, encoding="utf-8")
        gcode_path = self.tmp / f"{name}.gcode"
        gcode_path.write_text(GCODE, encoding="utf-8")
        output_path = self.tmp / f"{name}.debug"
        log_path = self.tmp / f"{name}.log"
        # Every MCU other than the unnamed main one (a toolhead board) needs its
        # own protocol dictionary; batch mode reads it from -d <name>=<file>.
        dictionaries = ["-d", str(self.dictionary)]
        for mcu_name in dict.fromkeys(
            re.findall(r"^\[mcu ([^\]]+)\]", text, flags=re.MULTILINE)
        ):
            dictionaries.extend(["-d", f"{mcu_name}={self.toolhead_dictionary}"])
        result = subprocess.run(
            [
                sys.executable,
                str(self.klipper / "klippy" / "klippy.py"),
                str(config_path),
                "-i", str(gcode_path),
                "-o", str(output_path),
                *dictionaries,
                "-l", str(log_path),
            ],
            cwd=str(self.klipper),
            capture_output=True,
            text=True,
            timeout=300,
        )
        detail = ""
        if log_path.is_file():
            detail = log_path.read_text(encoding="utf-8", errors="replace")
        detail += result.stdout + result.stderr
        return result.returncode, detail

    def awd_configs(self):
        return [
            selection
            for selection in matrix_selections(self.catalog)
            if selection.xy_drive == "awd"
        ]

    def test_awd_configs_load_through_klippy(self):
        selections = self.awd_configs()
        self.assertTrue(selections, "the matrix has no AWD bundle")
        for selection in selections:
            with self.subTest(config=selection.slug):
                code, detail = self.load(selection.slug, self.rendered(selection))
                self.assertEqual(
                    code,
                    0,
                    f"Klipper rejected {selection.slug}:\n"
                    f"{self.error_lines(detail)}",
                )

    def test_loader_rejects_a_carriage_without_axis(self):
        # Negative control: proves this check catches the requirement that a
        # syntax-only parse accepts.
        selection = self.awd_configs()[0]
        text = self.rendered(selection)
        broken = re.sub(r"^axis: [xyz]\n", "", text, flags=re.MULTILINE)
        self.assertNotEqual(text, broken, "no carriage axis to remove")
        code, detail = self.load("awd-without-carriage-axis", broken)
        self.assertNotEqual(
            code, 0, "Klipper loaded an AWD config with no carriage axis"
        )
        self.assertIn("axis", detail.lower(), detail[-4000:])


if __name__ == "__main__":
    unittest.main()
