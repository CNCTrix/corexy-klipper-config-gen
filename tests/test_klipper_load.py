"""Load generated configs with Klipper's own printer loader.

``ConfigFileReader`` only checks syntax. These tests run ``klippy.py`` in batch
mode against a simulated MCU dictionary, so Klipper's real configuration
loading applies: unknown sections and options, missing kinematics pieces and
board requirements fail here instead of on a printer. The ``axis:`` option that
``generic_cartesian`` needs on each carriage is exactly the kind of requirement
a syntax-only parse cannot catch.

Klipper takes pin and bus names from the firmware, so every config is loaded
with a dictionary built for the chip it actually targets: one per mainboard MCU
for all 864 ``--matrix`` bundles, and one per toolhead chip (RP2040, STM32F072,
STM32G0B1, STM32G431) for every toolhead board, each of its variants and connections. Loads run
parallel (``KLIPPER_LOAD_JOBS``, default up to 8) because each is its own
``klippy`` process; a load that hangs reports the end of Klipper's log, and
three of them end the run (``KLIPPER_LOAD_TIMEOUT``,
``KLIPPER_LOAD_MAX_TIMEOUTS``).

Set ``KLIPPER_DIR`` to a Klipper checkout plus ``KLIPPER_DICTS`` to a directory
of dictionaries built by ``tools/klipper_dicts.py`` (what CI and
``tools/host_check.sh`` do). One dictionary per chip is the only way to load a
config: Klipper resolves bus names against the MCU it was compiled for. Without
both variables the tests skip so the ordinary suite stays dependency free —
except when ``KLIPPER_REQUIRE_LOAD=1``, which CI and the host check set so a
skipped load test fails instead of looking green.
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
from corexycfg.render import render_macros_cfg, render_printer_cfg  # noqa: E402

KLIPPER_DIR = os.environ.get("KLIPPER_DIR")
KLIPPER_DICTS = os.environ.get("KLIPPER_DICTS")
# Set by CI and tools/host_check.sh: a skipped load test is a failure there.
REQUIRE_LOAD = os.environ.get("KLIPPER_REQUIRE_LOAD") == "1"

# A board that takes every connection type, for the toolhead loads.
BASE = {
    "printer_id": "flying_gantry",
    "revision_id": "r2_d",
    "bed": "300",
    "board_id": "octopus_v1_1",
    "variant_id": None,
    "firmware_id": None,
}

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


class KlipperLoadTests(unittest.TestCase):
    @classmethod
    def skip_or_fail(cls, reason: str) -> None:
        """Skip locally, but never in CI or the host check."""
        if REQUIRE_LOAD:
            raise RuntimeError(
                f"{reason} (KLIPPER_REQUIRE_LOAD=1, so a skipped load test is a"
                f" failure)"
            )
        raise unittest.SkipTest(reason)

    @classmethod
    def dictionary_file(cls, directory: Path, config: str) -> Path:
        path = directory / f"{config}{klipper_dicts.DICT_SUFFIX}"
        if not path.is_file():
            raise RuntimeError(
                f"{path} is missing; build the dictionaries with"
                f" tools/klipper_dicts.py"
            )
        return path

    @classmethod
    def setUpClass(cls) -> None:
        if not (KLIPPER_DIR and KLIPPER_DICTS):
            cls.skip_or_fail(
                "set KLIPPER_DIR plus KLIPPER_DICTS to load configs with Klipper"
            )
        cls.klipper = Path(KLIPPER_DIR).resolve()
        if not (cls.klipper / "klippy" / "klippy.py").is_file():
            cls.skip_or_fail(f"{cls.klipper} is not a Klipper checkout")
        cls.dictionaries: dict[str, Path] = {}
        cls.toolhead_dictionaries: dict[str, Path] = {}
        directory = Path(KLIPPER_DICTS).resolve()
        for mcu, config in klipper_dicts.MCU_CONFIGS.items():
            cls.dictionaries[mcu] = cls.dictionary_file(directory, config)
        for config in set(klipper_dicts.TOOLHEAD_CHIPS.values()):
            cls.toolhead_dictionaries[config] = cls.dictionary_file(directory, config)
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
        mcu = selection.firmware.get("mcu")
        path = self.dictionaries.get(mcu)
        if path is None:
            self.fail(
                f"no Klipper dictionary for {mcu}; add it to tools/klipper_dicts.py"
            )
        return path

    def toolhead_dictionary_for(self, selection) -> Path | None:
        """The dictionary built for this bundle's toolhead chip."""
        toolhead = getattr(selection, "toolhead", None)
        if not toolhead:
            return None
        chip = (toolhead.get("firmware") or {}).get("mcu")
        config = klipper_dicts.toolhead_config(chip)
        if config is None:
            self.fail(
                f"{toolhead['id']} names no MCU in data/toolheads.json, so no"
                f" Klipper dictionary can be chosen for it"
            )
        path = self.toolhead_dictionaries.get(config)
        if path is None:
            self.fail(
                f"no Klipper dictionary for {config}; add it to"
                f" tools/klipper_dicts.py"
            )
        return path

    @staticmethod
    def rendered(selection) -> str:
        text = render_printer_cfg(selection, "2026-01-01")
        macros = render_macros_cfg(selection, "2026-01-01")
        if macros:
            text = text.replace("[include essential_macros.cfg]", macros.rstrip())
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

    def load(
        self,
        name: str,
        text: str,
        dictionary: Path,
        toolhead_dictionary: Path | None,
    ) -> tuple[int, str]:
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
            if toolhead_dictionary is None:
                raise AssertionError(f"{name} has [mcu {mcu_name}] but no dictionary")
            dictionaries.extend(["-d", f"{mcu_name}={toolhead_dictionary}"])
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
            self.toolhead_dictionary_for(selection),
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
        self.assertGreaterEqual(len(selections), 860, "the matrix shrank")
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

    def test_every_toolhead_loads_with_its_own_dictionary(self):
        unnamed = []
        failures = []
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            chip = (toolhead.get("firmware") or {}).get("mcu")
            if klipper_dicts.toolhead_config(chip) is None:
                unnamed.append(f"{toolhead_id} ({chip})")
                continue
            for variant_id in self.catalog.toolhead_variant_options(toolhead_id):
                for connection in toolhead["connections"]:
                    selection = self.catalog.resolve(
                        **BASE,
                        toolhead_id=toolhead_id,
                        toolhead_variant_id=(
                            None if variant_id == "default" else variant_id
                        ),
                        connection=connection,
                    )
                    name = f"{toolhead_id}-{variant_id}-{connection}"
                    code, detail = self.load(
                        f"toolhead-{name}",
                        self.rendered(selection),
                        self.dictionary_for(selection),
                        self.toolhead_dictionary_for(selection),
                    )
                    if code:
                        failures.append((name, self.error_lines(detail)[-700:]))
        self.assertEqual(
            unnamed,
            [],
            "these toolheads name no loadable MCU, so no dictionary can be built;"
            " record the chip in data/toolheads.json and map it in"
            " tools/klipper_dicts.py",
        )
        if failures:
            report = "\n\n".join(
                f"--- {name}\n{detail}"
                for name, detail in failures[:SHOWN_FAILURES]
            )
            self.fail(
                f"Klipper rejected {len(failures)} toolhead config(s):\n\n{report}"
            )

    def test_rebuilt_and_custom_bundles_load(self):
        """A manifest round-trip and CLI-only overrides must not break loading."""
        from generate import (
            build_parser,
            resolve_args,
            selection_from_manifest,
            write_bundle,
        )

        selections = list(matrix_selections(self.catalog))
        picks = [selections[index] for index in (0, 300, 600, len(selections) - 1)]
        failures = []
        with tempfile.TemporaryDirectory() as tmp:
            for index, selection in enumerate(picks):
                manifest = write_bundle(
                    selection, Path(tmp) / f"rebuilt{index}", "2026-12-03"
                )
                rebuilt = selection_from_manifest(self.catalog, manifest)
                code, detail = self.load(
                    f"rebuilt{index}",
                    self.rendered(rebuilt),
                    self.dictionary_for(rebuilt),
                    self.toolhead_dictionary_for(rebuilt),
                )
                if code != 0:
                    failures.append((rebuilt.slug, self.error_lines(detail)[-600:]))
        customs = (
            (
                "custom-geometry",
                [
                    "--printer", "flying_gantry", "--bed", "250",
                    "--board", "octopus_v1_1", "--build-x", "200",
                    "--build-y", "260", "--build-z", "180",
                ],
            ),
            (
                "no-starters",
                [
                    "--printer", "moving_bed", "--bed", "300",
                    "--board", "octopus_v1_1", "--no-starters",
                ],
            ),
        )
        for label, argv in customs:
            selection = resolve_args(self.catalog, build_parser().parse_args(argv))
            code, detail = self.load(
                label,
                self.rendered(selection),
                self.dictionary_for(selection),
                self.toolhead_dictionary_for(selection),
            )
            if code != 0:
                failures.append((label, self.error_lines(detail)[-600:]))
        self.assertEqual(failures, [], f"rebuilt or custom bundles failed: {failures}")

    def test_loader_rejects_a_carriage_without_axis(self):
        # Negative control: proves this check catches the requirement that a
        # syntax-only parse accepts.
        selection = self.awd_configs()[0]
        text = self.rendered(selection)
        broken = re.sub(r"^axis: [xyz]\n", "", text, flags=re.MULTILINE)
        self.assertNotEqual(text, broken, "no carriage axis to remove")
        code, detail = self.load(
            "awd-without-carriage-axis",
            broken,
            self.dictionary_for(selection),
            self.toolhead_dictionary_for(selection),
        )
        self.assertNotEqual(
            code, 0, "Klipper loaded an AWD config with no carriage axis"
        )
        self.assertIn("axis", detail.lower(), detail[-4000:])


if __name__ == "__main__":
    unittest.main()
