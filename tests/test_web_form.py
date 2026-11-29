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
            "loadPyodide", "generate.main(list(argv))",
            "./generate.py", "./corexycfg/model.py", "./data/printers.json",
            "printer.cfg", "FIRMWARE.md", "VERIFY.md", "manifest.json",
            "Machine and size", "Probe and homing",
            "chat-knowledge.json", "helpLink", "target=\"_blank\"",
            "chatAnswer", "initChat", "assistant", "askAI", "chat-key", "sessionStorage",
            "rawData", "dataFiles", "toolhead_designs", "toolhead_components",
            "advanced-mode", "activeSteps",
        ):
            self.assertIn(token, app)

    def test_chat_knowledge_covers_every_topic(self):
        entries = json.loads((self.site / "chat-knowledge.json").read_text(encoding="utf-8"))
        ids = {entry["id"] for entry in entries}
        expected = {
            "printer_family", "revision", "bed_size", "build_area", "mainboard",
            "board_variant", "firmware", "toolhead_board", "connection",
            "toolhead_variant", "toolhead_design", "extruder", "hotend", "motor",
            "fans", "rgb", "probe", "probe_pins", "xy_homing", "z_homing",
            "starters", "output_name", "generated_files", "pc_steps",
        }
        self.assertTrue(expected.issubset(ids))
        for entry in entries:
            self.assertTrue(entry["answer"])
            self.assertTrue(entry["link"].startswith("https://github.com/"))

    def test_readme_documents_pages_form(self):
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("### Guided web form (GitHub Pages)", readme)
        self.assertIn("docs/index.html", readme)
        self.assertIn("Pyodide", readme)
        self.assertIn("**Hosting:**", readme)
        self.assertIn("chat helper", readme)
        self.assertIn("FIELD_GUIDE.md", readme)


if __name__ == "__main__":
    unittest.main()
