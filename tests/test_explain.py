"""Structured rejection reasons: --explain and the guided form rely on them."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from corexycfg.model import Catalog, ConfigError
from generate import main


class ExplainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = Catalog()

    def reject(self, **kwargs) -> ConfigError:
        with self.assertRaises(ConfigError) as caught:
            self.catalog.resolve(**kwargs)
        return caught.exception

    def test_unknown_board_names_the_field_and_value(self):
        error = self.reject(
            printer_id="flying_gantry",
            revision_id="r2_d",
            bed=300,
            board_id="not_a_board",
            variant_id=None,
            firmware_id=None,
        )
        self.assertEqual(error.reason, "unknown-board")
        self.assertEqual(error.field, "board")
        self.assertEqual(error.details["board"], "not_a_board")
        self.assertEqual(error.as_dict()["message"], str(error))

    def test_awd_without_four_xy_slots_explains_the_missing_role(self):
        error = self.reject(
            printer_id="flying_gantry",
            revision_id="r2_d",
            bed=350,
            board_id="monster8_v2_0",
            variant_id=None,
            firmware_id=None,
            xy_drive="awd",
        )
        self.assertEqual(error.reason, "awd-slots")
        self.assertEqual(error.field, "board")
        self.assertEqual(error.details["missing"], "x1")

    def test_awd_without_a_toolhead_points_at_the_toolhead_step(self):
        error = self.reject(
            printer_id="flying_gantry",
            revision_id="r2_d",
            bed=350,
            board_id="octopus_v1_1",
            variant_id=None,
            firmware_id=None,
            xy_drive="awd",
        )
        self.assertEqual(error.reason, "awd-needs-toolhead")
        self.assertEqual(error.field, "toolhead")
        self.assertEqual(error.details["board"], "octopus_v1_1")

    def test_awd_sensorless_is_rejected_as_a_homing_choice(self):
        error = self.reject(
            printer_id="flying_gantry",
            revision_id="r2_d",
            bed=350,
            board_id="octopus_v1_1",
            variant_id=None,
            firmware_id=None,
            xy_drive="awd",
            xy_homing="sensorless",
        )
        self.assertEqual(error.reason, "awd-endstops")
        self.assertEqual(error.field, "probe")

    def test_unsupported_z_count_lists_what_the_printer_allows(self):
        error = self.reject(
            printer_id="moving_bed",
            revision_id=None,
            bed=300,
            board_id="octopus_v1_1",
            variant_id=None,
            firmware_id=None,
            z_motors=5,
        )
        self.assertEqual(error.reason, "z-motor-option")
        self.assertEqual(error.field, "printer")
        self.assertEqual(error.details["allowed"], [2, 3, 4])

    def test_every_reason_is_a_lowercase_code(self):
        error = self.reject(
            printer_id="flying_gantry",
            revision_id="r2_d",
            bed=300,
            board_id="octopus_v1_1",
            variant_id=None,
            firmware_id=None,
            probe_id="not_a_probe",
        )
        self.assertRegex(error.reason, r"^[a-z][a-z0-9-]*$")
        payload = error.as_dict()
        self.assertEqual(payload["reason"], "unknown-probe")
        self.assertEqual(set(payload), {"reason", "message", "field", "details"})


class CliExplainTests(unittest.TestCase):
    def run_main(self, argv):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            code = main(argv)
        return code, stderr.getvalue()

    def test_explain_prints_a_json_reason_on_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, err = self.run_main(
                [
                    "--printer", "flying_gantry", "--bed", "300",
                    "--board", "not_a_board", "--explain",
                    "--out", str(Path(tmp) / "bundle"),
                ]
            )
        self.assertEqual(code, 2)
        reason_line = next(
            line for line in err.splitlines() if line.startswith("reason: ")
        )
        payload = json.loads(reason_line.removeprefix("reason: "))
        self.assertEqual(payload["reason"], "unknown-board")
        self.assertEqual(payload["details"], {"board": "not_a_board"})

    def test_without_explain_the_error_stays_plain(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, err = self.run_main(
                [
                    "--printer", "flying_gantry", "--bed", "300",
                    "--board", "not_a_board",
                    "--out", str(Path(tmp) / "bundle"),
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("error:", err)
        self.assertNotIn("reason:", err)

    def test_explain_stays_quiet_when_the_selection_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, err = self.run_main(
                [
                    "--printer", "flying_gantry", "--bed", "300",
                    "--board", "octopus_v1_1", "--explain",
                    "--out", str(Path(tmp) / "bundle"),
                ]
            )
        self.assertEqual(code, 0)
        self.assertNotIn("reason:", err)


class GuidedFormTests(unittest.TestCase):
    def test_form_asks_for_a_reason_and_renders_it(self):
        app = (Path(__file__).resolve().parent.parent / "docs/app.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("args.push('--explain')", app)
        self.assertIn("reason: ", app)
        self.assertIn("focusReason", app)


if __name__ == "__main__":
    unittest.main()
