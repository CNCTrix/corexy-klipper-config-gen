"""Parse generated configs with Klipper's own config parser.

The cases cover every bundle produced by ``--matrix`` plus every toolhead,
connection, component, probe and homing choice, so a board or option that
renders a section Klipper rejects fails here instead of on a printer.

Set KLIPPER_DIR to a Klipper checkout to run these tests; CI does that on one
Linux job. Without it they are skipped so the normal suite stays dependency
free.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from generate import matrix_selections
from corexycfg.model import Catalog, awd_needs_toolhead
from corexycfg.render import render_macros_cfg, render_printer_cfg

KLIPPER_DIR = os.environ.get("KLIPPER_DIR")

BASE = {
    "printer_id": "flying_gantry",
    "revision_id": "r2_d",
    "bed": "300",
    "board_id": "octopus_v1_1",
    "variant_id": None,
    "firmware_id": None,
}


@unittest.skipUnless(KLIPPER_DIR, "set KLIPPER_DIR to a Klipper checkout")
class KlipperParseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        sys.path.insert(0, str(Path(KLIPPER_DIR).resolve()))
        from klippy.configfile import ConfigFileReader

        cls.reader_class = ConfigFileReader
        cls.catalog = Catalog()
        cls.tmp = Path(tempfile.mkdtemp(prefix="klipper-parse-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)

    def parse(self, selection):
        text = render_printer_cfg(selection, "2026-01-01")
        # Klipper follows the include; inline the macros so the parse covers them.
        macros = render_macros_cfg(selection, "2026-01-01")
        if macros:
            text = text.replace("[include essential_macros.cfg]", macros.rstrip())
        path = self.tmp / f"{selection.slug}.cfg"
        path.write_text(text, encoding="utf-8")
        reader = self.reader_class()
        data = reader.read_config_file(str(path))
        return reader.build_fileconfig(data, str(path)), text

    def assert_config(self, selection) -> None:
        fileconfig, text = self.parse(selection)
        z_section = "stepper z" if selection.xy_drive == "awd" else "stepper_z"
        for section in ("printer", "mcu", z_section, "extruder", "heater_bed"):
            self.assertTrue(fileconfig.has_section(section), section)
        self.assert_no_duplicates(text, fileconfig)

    def assert_no_duplicates(self, text, fileconfig) -> None:
        # Klipper's parser silently merges repeated sections and repeated options,
        # so the rendered text needs its own check: a duplicated block would parse
        # here and then silently override pins on a real printer.
        headers = re.findall(r"^\[([^\]]+)\]\s*$", text, re.MULTILINE)
        self.assertEqual(
            len(fileconfig.sections()), len(headers), "repeated section header"
        )
        options: dict[str, set[str]] = {}
        current = None
        for line in text.splitlines():
            if line.startswith("["):
                current = line.strip().strip("[]")
                options.setdefault(current, set())
                continue
            if not current or not line or line[0] in " 	#":
                continue
            if ":" not in line:
                continue
            key = line.split(":", 1)[0].strip()
            self.assertNotIn(
                key, options[current], f"duplicate option {key} in [{current}]"
            )
            options[current].add(key)

    def test_every_matrix_bundle_parses(self):
        count = 0
        for selection in matrix_selections(self.catalog):
            with self.subTest(config=selection.slug):
                self.assert_config(selection)
            count += 1
        self.assertGreaterEqual(count, 360)

    def test_awd_configs_parse(self):
        boards = [
            board_id
            for board_id, board in self.catalog.boards.items()
            if "x1" in board["pins"] and "y1" in board["pins"]
        ]
        self.assertTrue(boards, "no board exposes x1/y1 driver roles")
        for board_id in boards:
            # Eight-driver boards only reach AWD with the extruder on a toolhead.
            toolhead = (
                {"toolhead_id": "btt_ebb_sb2209_usb", "connection": "usb"}
                if awd_needs_toolhead(self.catalog.boards[board_id])
                else {}
            )
            selection = self.catalog.resolve(
                **{**BASE, "board_id": board_id}, xy_drive="awd", **toolhead
            )
            with self.subTest(board=board_id):
                self.assert_config(selection)
                _, text = self.parse(selection)
                for axis in ("x", "y", "z"):
                    header = f"[carriage carriage_{axis}]"
                    self.assertIn(header, text)
                    block = text.split(header, 1)[1].split("[", 1)[0]
                    # Klipper's generic kinematics needs axis: on a carriage
                    # whose name is not simply x, y or z.
                    self.assertIn(f"axis: {axis}", block)

    def test_every_toolhead_and_connection_parses(self):
        for toolhead_id, toolhead in self.catalog.toolheads.items():
            for connection in toolhead["connections"]:
                with self.subTest(toolhead=toolhead_id, connection=connection, board="octopus_v1_1"):
                    self.assert_config(
                        self.catalog.resolve(
                            **BASE, toolhead_id=toolhead_id, connection=connection
                        )
                    )
                if connection != "can":
                    continue
                with self.subTest(toolhead=toolhead_id, connection=connection, board="spider"):
                    self.assert_config(
                        self.catalog.resolve(
                            **{**BASE, "board_id": "spider"},
                            toolhead_id=toolhead_id,
                            connection=connection,
                            can_adapter_id="fysetc_ucan",
                        )
                    )

    def test_every_design_parses(self):
        for design_id in self.catalog.design_options():
            with self.subTest(design=design_id):
                self.assert_config(
                    self.catalog.resolve(**BASE, toolhead_design_id=design_id)
                )

    def test_every_component_choice_parses(self):
        kinds = {
            "extruders": "extruder_id",
            "hotends": "hotend_id",
            "motors": "motor_id",
            "fans": "fans_id",
            "hotend_fans": "hotend_fan_id",
            "rgb": "rgb_id",
        }
        for kind, argument in kinds.items():
            for item in self.catalog.components[kind]:
                with self.subTest(kind=kind, choice=item["id"]):
                    self.assert_config(
                        self.catalog.resolve(**BASE, **{argument: item["id"]})
                    )

    def test_every_probe_and_homing_choice_parses(self):
        for probe_id in self.catalog.probe_options():
            with self.subTest(probe=probe_id):
                self.assert_config(self.catalog.resolve(**BASE, probe_id=probe_id))
        for xy_homing in ("endstop", "sensorless"):
            for z_homing in ("probe", "endstop"):
                with self.subTest(xy_homing=xy_homing, z_homing=z_homing):
                    self.assert_config(
                        self.catalog.resolve(
                            **BASE, xy_homing=xy_homing, z_homing=z_homing
                        )
                    )

    def test_build_area_and_optional_parts_parse(self):
        cases = {
            "custom_bed": {"bed": "150"},
            "custom_build": {"build_x": "240", "build_y": "240", "build_z": "200"},
            "no_starters": {"starters": False},
            "moving_bed": {"printer_id": "moving_bed", "revision_id": "r2"},
        }
        for name, overrides in cases.items():
            with self.subTest(case=name):
                self.assert_config(self.catalog.resolve(**{**BASE, **overrides}))


if __name__ == "__main__":
    unittest.main()
