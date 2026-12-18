"""Static checks for the guided GitHub Pages web form."""

from __future__ import annotations

import json
import unittest
from pathlib import Path


class WebFormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.site = Path(__file__).resolve().parent.parent / "docs"

    def test_site_files_exist(self):
        for name in ("index.html", "app.js", "styles.css", "FIELD_GUIDE.md",
                     "chat-knowledge.json", ".nojekyll"):
            self.assertTrue((self.site / name).exists(), name)

    def test_form_has_wizard_elements(self):
        html = (self.site / "index.html").read_text(encoding="utf-8")
        for token in ("id=\"wizard\"", "id=\"step\"", "id=\"next\"",
                      "id=\"back\"", "id=\"generate\"", "id=\"result\""):
            self.assertIn(token, html)

    def test_app_runs_real_generator(self):
        app = (self.site / "app.js").read_text(encoding="utf-8")
        for token in (
            "loadPyodide", "generate.main(list(argv))", "--fail-on-errors",
            "pyStderr", "rc !== 0", "hotend_fans", "--hotend-fan",
            "--psu-voltage", "driver_hv",
            "state.z_homing = 'endstop'",
            "./generate.py", "./corexycfg/flags.py", "./corexycfg/model.py", "./data/printers.json",
            "./data/machines.json",
            "printer.cfg", "essential_macros.cfg", "FIRMWARE.md", "VERIFY.md",
            "WIRING_AND_BOM.md", "FRAME_FIT.md", "manifest.json",
            "--frame-outer-x", "--toolhead-width",
            "Machine and size", "Probe and homing",
            "chat-knowledge.json", "helpButton", "bindHelpButtons", "data-field",
            "help-box", "custom_bed_size", "rawData", "dataFiles",
            "toolhead_designs", "toolhead_components", "advanced-mode", "activeSteps",
        ):
            self.assertIn(token, app)

    def test_chat_knowledge_covers_every_topic(self):
        entries = json.loads((self.site / "chat-knowledge.json").read_text(encoding="utf-8"))
        ids = {entry["id"] for entry in entries}
        self.assertTrue(any("axes_map" in entry["answer"] for entry in entries))
        expected = {
            "printer_family", "bed_size", "build_area", "mainboard",
            "board_variant", "firmware", "toolhead_board", "connection",
            "toolhead_variant", "toolhead_design", "extruder", "hotend", "motor",
            "fans", "hotend_fan", "rgb", "probe", "probe_pins", "xy_homing", "z_homing",
            "starters", "output_name", "generated_files", "pc_steps",
            "accelerometer", "pin_confidence", "draft_or_complete",
            "z_rotation_distance", "z_gear_ratio", "max_velocity", "max_accel",
            "max_z_velocity", "max_z_accel", "square_corner_velocity",
            "z_endstop_position", "bed_soak", "motion_motors",
            "bed_power", "bed_watts", "hotend_watts", "psu_voltage", "wiring",
            "frame_fit",
        }
        self.assertTrue(expected.issubset(ids))
        for entry in entries:
            self.assertTrue(entry["answer"])
            self.assertTrue(entry["link"].startswith("https://github.com/"))

    def test_docs_runtime_copies_match(self):
        root = self.site.parent
        self.assertEqual(
            (root / "generate.py").read_bytes(),
            (self.site / "generate.py").read_bytes(),
        )
        for name in ("__init__.py", "flags.py", "geometry.py", "ingest.py", "model.py", "render.py", "validate.py"):
            self.assertEqual(
                (root / "corexycfg" / name).read_bytes(),
                (self.site / "corexycfg" / name).read_bytes(),
                name,
            )
        for path in sorted((root / "data").glob("*.json")):
            self.assertEqual(
                path.read_bytes(),
                (self.site / "data" / path.name).read_bytes(),
                f"{path.name} is stale; run python tools/sync_docs.py",
            )

    def test_readme_documents_pages_form(self):
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("### Guided web form (GitHub Pages)", readme)
        self.assertIn("docs/index.html", readme)
        self.assertIn("Pyodide", readme)
        self.assertIn("**Hosting:**", readme)
        self.assertIn("same page", readme)
        self.assertIn("FIELD_GUIDE.md", readme)


if __name__ == "__main__":
    unittest.main()
