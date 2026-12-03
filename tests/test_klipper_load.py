"""Load generated configs with Klipper's own printer loader.

``ConfigFileReader`` only checks syntax. These tests run ``klippy.py`` in batch
mode against a simulated MCU dictionary, so Klipper's real configuration
loading applies: unknown sections and options, missing kinematics pieces and
board requirements fail here instead of on a printer. The ``axis:`` option that
``generic_cartesian`` needs on each carriage is exactly the kind of requirement
a syntax-only parse cannot catch.

Every bundle from ``--matrix`` is loaded, not just the AWD ones. Each one is
loaded with a dictionary built for its board's own MCU, because Klipper takes
pin and bus names from the firmware: a Leviathan config on ``spi4`` cannot load
against an STM32F407 dictionary. Loads run in parallel (``KLIPPER_LOAD_JOBS``,
default up to 8) because each is its own ``klippy`` process; a load that hangs
reports the end of Klipper's log, and three of them end the run
(``KLIPPER_LOAD_TIMEOUT``, ``KLIPPER_LOAD_MAX_TIMEOUTS``).

Set ``KLIPPER_DIR`` to a Klipper checkout plus either ``KLIPPER_DICTS`` to a
directory of per-MCU dictionaries built by ``tools/klipper_dicts.py`` (what CI
and ``tools/host_check.sh`` do) or ``KLIPPER_DICT`` and ``KLIPPER_TOOLHEAD_DICT``
to single mainboard and RP2040 dictionaries, which is accurate enough for
boards sharing a chip but cannot resolve buses another chip has. Without them
the tests are skipped so the normal suite stays dependency free.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import klipper_dicts  # noqa: E402

from generate import matrix_selections  # noqa: E402
from corexycfg.model import Catalog  # noqa: E402
from corexycfg.render import render_printer_cfg  # noqa: E402

KLIPPER_DIR = os.environ.get("KLIPPER_DIR")
KLIPPER_DICTS = os.environ.get("KLIPPER_DICTS")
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
    "REPLACE_WITH_YOUR_TOOLHEAD_CAN_UUID": "dummy-can-uuid",
    "REPLACE_WITH_YOUR_BLTOUCH_SENSOR_PIN": "PC1",
    "REPLACE_WITH_YOUR_BLTOUCH_CONTROL_PIN": "PC2",
}

# The generator leaves PID tuning to the user, but Klipper needs the
# coefficients before it will load a `control: pid` section at all.
PID_VALUES = "pid_Kp: 22.2\npid_Ki: 1.08\npid_Kd: 114\n"

# A load takes about a second; this only catches a klippy that never exits.
TIMEOUT = float(os.environ.get("KLIPPER_LOAD_TIMEOUT", "60"))
# How many bundles each failure report shows in full before it just counts.
SHOWN_FAILURES = 3
# Hung loads that end the run instead of waiting for every bundle to hang.
MAX_TIMEOUTS = int(os.environ.get("KLIPPER_LOAD_MAX_TIMEOUTS", "3"))


@unittest.skipUnless(
    KLIPPER_DIR
    and (KLIPPER_DICTS or (KLIPPER_DICT and KLIPPER_TOOLHEAD_DICT)),
    "set KLIPPER_DIR plus KLIPPER_DICTS (or KLIPPER_DICT and KLIPPER_TOOLHEAD_DICT)"
    " to load configs with Klipper",
)
class KlipperLoadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.klipper = Path(KLIPPER_DIR).resolve()
        if not (cls.klipper / "klippy" / "klippy.py").is_file():
            raise unittest.SkipTest(f"{cls.klipper} is not a Klipper checkout")
        cls.dictionaries: dict[str, Path] = {}
        if KLIPPER_DICTS:
            directory = Path(KLIPPER_DICTS).resolve()
            for mcu, config in klipper_dicts.MCU_CONFIGS.items():
                path = directory / f"{config}{klipper_dicts.DICT_SUFFIX}"
                if not path.is_file():
                    raise RuntimeError(
                        f"{path} is missing; build the dictionaries with"
                        f" tools/klipper_dicts.py"
                    )
                cls.dictionaries[mcu] = path
            cls.dictionary = cls.dictionaries[klipper_dicts.MCU_CONFIGS["STM32F446"]]
            toolhead = directory / f"{klipper_dicts.TOOLHEAD_CONFIG}{klipper_dicts.DICT_SUFFIX}"
        else:
            cls.dictionary = Path(KLIPPER_DICT).resolve()
            toolhead = Path(KLIPPER_TOOLHEAD_DICT).resolve()
        if not cls.dictionary.is_file():
            raise unittest.SkipTest(f"{cls.dictionary} is not an MCU dictionary")
        if not toolhead.is_file():
            raise unittest.SkipTest(f"{toolhead} is not an MCU dictionary")
        cls.toolhead_dictionary = toolhead
        # klippy compiles klippy/chelper/c_helper.so on first use, and every
        # process that starts before it exists compiles to the same temporary
        # file, so concurrent first loads collide and crawl. Build it once here.
        sys.path.insert(0, str(cls.klipper))
        from klippy import chelper

        chelper.get_ffi()

        cls.catalog = Catalog()
        cls.tmp = Path(tempfile.mkdtemp(prefix="klipper-load-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)

    def dictionary_for(self, selection) -> Path:
        """The dictionary built for this bundle's mainboard MCU."""
        if not self.dictionaries:
            return self.dictionary
        mcu = selection.firmware.get("mcu")
        path = self.dictionaries.get(mcu)
        if path is None:
            self.fail(
                f"no Klipper dictionary for {mcu}; add it to tools/klipper_dicts.py"
            )
        return path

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

    def load(self, name: str, text: str, dictionary: Path) -> tuple[int, str]:
        """Run one config through klippy in batch mode and return its result."""
        config_path = self.tmp / f"{name}.cfg"
        config_path.write_text(text, encoding="utf-8")
        gcode_path = self.tmp / f"{name}.gcode"
        gcode_path.write_text(GCODE, encoding="utf-8")
        output_path = self.tmp / f"{name}.debug"
        log_path = self.tmp / f"{name}.log"
        # Every MCU other than the unnamed main one (a toolhead board) needs its
        # own protocol dictionary; batch mode reads it from -d <name>=<file>.
        dictionaries = ["-d", str(dictionary)]
        for mcu_name in dict.fromkeys(
            re.findall(r"^\[mcu ([^\]]+)\]", text, flags=re.MULTILINE)
        ):
            dictionaries.extend(["-d", f"{mcu_name}={self.toolhead_dictionary}"])
        try:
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
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            detail = (
                log_path.read_text(encoding="utf-8", errors="replace")
                if log_path.is_file() else ""
            )
            return 124, f"did not exit within {TIMEOUT:.0f}s\n{detail}"
        detail = ""
        if log_path.is_file():
            detail = log_path.read_text(encoding="utf-8", errors="replace")
        detail += result.stdout + result.stderr
        return result.returncode, detail

    def load_one(self, index: int, selection) -> tuple[str, str, bool] | None:
        """Return ``(slug, error, timed_out)`` when Klipper rejects a bundle."""
        code, detail = self.load(
            f"{index:04d}-{selection.slug}",
            self.rendered(selection),
            self.dictionary_for(selection),
        )
        if code == 0:
            return None
        return selection.slug, self.error_lines(detail)[-900:], code == 124

    def awd_configs(self):
        return [
            selection
            for selection in matrix_selections(self.catalog)
            if selection.xy_drive == "awd"
        ]

    def test_every_matrix_bundle_loads_through_klippy(self):
        selections = list(matrix_selections(self.catalog))
        self.assertGreaterEqual(len(selections), 900, "the matrix shrank")
        workers = int(os.environ.get("KLIPPER_LOAD_JOBS") or 0) or min(
            8, os.cpu_count() or 1
        )
        failures = []
        timeouts = 0
        loaded = 0
        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(selections)))) as pool:
            futures = [
                pool.submit(self.load_one, index, selection)
                for index, selection in enumerate(selections)
            ]
            for future in as_completed(futures):
                result = future.result()
                loaded += 1
                if not result:
                    continue
                failures.append(result)
                timeouts += 1 if result[2] else 0
                if timeouts >= MAX_TIMEOUTS:
                    for pending in futures:
                        pending.cancel()
                    break
        if not failures:
            return
        failures.sort()
        report = "\n\n".join(
            f"--- {slug}{' [no exit]' if timed_out else ''}\n{detail}"
            for slug, detail, timed_out in failures[:SHOWN_FAILURES]
        )
        hidden = len(failures) - SHOWN_FAILURES
        not_loaded = len(selections) - loaded
        self.fail(
            f"Klipper rejected {len(failures)} of {len(selections)} bundles "
            f"({timeouts} did not exit, {not_loaded} not attempted):\n\n"
            f"{report}"
            + (f"\n\n({hidden} more not shown)" if hidden > 0 else "")
        )

    def test_loader_rejects_a_carriage_without_axis(self):
        # Negative control: proves this check catches the requirement that a
        # syntax-only parse accepts.
        selection = self.awd_configs()[0]
        text = self.rendered(selection)
        broken = re.sub(r"^axis: [xyz]\n", "", text, flags=re.MULTILINE)
        self.assertNotEqual(text, broken, "no carriage axis to remove")
        code, detail = self.load(
            "awd-without-carriage-axis", broken, self.dictionary_for(selection)
        )
        self.assertNotEqual(
            code, 0, "Klipper loaded an AWD config with no carriage axis"
        )
        self.assertIn("axis", detail.lower(), detail[-4000:])


if __name__ == "__main__":
    unittest.main()
