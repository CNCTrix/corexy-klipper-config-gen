"""Pairwise compatibility checks across all variable choices."""

from __future__ import annotations

import unittest

from corexycfg.model import Catalog
from corexycfg.render import render_printer_cfg
from corexycfg.validate import validate_config


class CompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()
        cls.today = "2026-11-28"

    def render(self, **kwargs):
        base = dict(
            printer_id="flying_gantry",
            revision_id="r2_d",
            bed="300",
            board_id="octopus_v1_1",
            variant_id="default",
            firmware_id="f446_12mhz",
        )
        base.update(kwargs)
        selection = self.catalog.resolve(**base)
        config = render_printer_cfg(selection, self.today)
        return selection, config, validate_config(config, selection)

    def test_every_board_with_every_toolhead_board(self):
        checked = 0
        for board_id, board in self.catalog.boards.items():
            for toolhead_id in self.catalog.toolheads:
                variant = self.catalog.toolhead_variant_options(toolhead_id)[0]
                connection = self.catalog.connection_options(toolhead_id)[0]
                max_z = int(board.get("z_motors_max", 4))
                limited = max_z < 4 or bool(board.get("shared_sockets"))
                _, _, report = self.render(
                    printer_id="moving_bed" if limited else "flying_gantry",
                    board_id=board_id,
                    variant_id=board["variants"][0]["id"],
                    firmware_id=board["firmware_options"][0]["id"],
                    toolhead_id=toolhead_id,
                    toolhead_variant_id=variant,
                    connection=connection,
                    **({"z_motors": max_z, "revision_id": None} if limited else {}),
                )
                self.assertEqual(report.errors, [], f"{board_id} + {toolhead_id}: {report.errors}")
                checked += 1
        self.assertEqual(checked, len(self.catalog.boards) * len(self.catalog.toolheads))

    def test_every_design_with_every_mainboard(self):
        checked = 0
        for design_id in self.catalog.design_options():
            for board_id, board in self.catalog.boards.items():
                max_z = int(board.get("z_motors_max", 4))
                limited = max_z < 4 or bool(board.get("shared_sockets"))
                _, _, report = self.render(
                    printer_id="moving_bed" if limited else "flying_gantry",
                    board_id=board_id,
                    variant_id=board["variants"][0]["id"],
                    firmware_id=board["firmware_options"][0]["id"],
                    toolhead_design_id=design_id,
                    **(
                        {
                            "z_motors": max_z,
                            "revision_id": None,
                            "toolhead_id": "btt_ebb_sb2209_usb",
                            "connection": "usb",
                        }
                        if limited
                        else {}
                    ),
                )
                self.assertEqual(report.errors, [], f"{design_id} + {board_id}: {report.errors}")
                checked += 1
        self.assertEqual(checked, len(self.catalog.design_options()) * len(self.catalog.boards))

    def test_every_design_with_every_toolhead_board(self):
        checked = 0
        for design_id in self.catalog.design_options():
            for toolhead_id in self.catalog.toolheads:
                variant = self.catalog.toolhead_variant_options(toolhead_id)[0]
                connection = self.catalog.connection_options(toolhead_id)[0]
                _, _, report = self.render(
                    toolhead_id=toolhead_id,
                    toolhead_variant_id=variant,
                    connection=connection,
                    toolhead_design_id=design_id,
                )
                self.assertEqual(report.errors, [], f"{design_id} + {toolhead_id}: {report.errors}")
                checked += 1
        self.assertEqual(checked, len(self.catalog.design_options()) * len(self.catalog.toolheads))

    def test_every_extruder_and_hotend_with_every_design(self):
        checked = 0
        for design_id in self.catalog.design_options():
            for extruder_id in self.catalog.component_options("extruders"):
                _, _, report = self.render(
                    toolhead_design_id=design_id, extruder_id=extruder_id
                )
                self.assertEqual(report.errors, [], f"{design_id} + {extruder_id}: {report.errors}")
                checked += 1
            for hotend_id in self.catalog.component_options("hotends"):
                _, _, report = self.render(
                    toolhead_design_id=design_id, hotend_id=hotend_id
                )
                self.assertEqual(report.errors, [], f"{design_id} + {hotend_id}: {report.errors}")
                checked += 1
        designs = len(self.catalog.design_options())
        expected = designs * (
            len(self.catalog.component_options("extruders"))
            + len(self.catalog.component_options("hotends"))
        )
        self.assertEqual(checked, expected)

    def test_incompatible_extruder_and_hotend_warn(self):
        selection, _, report = self.render(
            toolhead_design_id="stealthburner",
            extruder_id="bmg_standard",
            hotend_id="chube_compact",
        )
        joined = " ".join(report.warnings)
        self.assertIn("does not list", joined)
        self.assertTrue(any("BMG / Bondtech gears" in w for w in report.warnings))

    def test_compatible_defaults_do_not_warn(self):
        _, _, report = self.render(toolhead_design_id="stealthburner")
        self.assertFalse(any("does not list" in w for w in report.warnings))

    def test_build_larger_than_bed_warns(self):
        _, _, report = self.render(build_x="400")
        self.assertTrue(any("exceeds the bed size" in w for w in report.warnings))


if __name__ == "__main__":
    unittest.main()
