"""Static checks for the guided GitHub Pages web form."""

from __future__ import annotations

import unittest
from pathlib import Path


class WebFormTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.site = Path(__file__).resolve().parent.parent / "docs"

    def test_site_files_exist(self):
        for name in ("index.html", "app.js", "styles.css"):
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
            "../generate.py", "../corexycfg/model.py", "../data/printers.json",
            "printer.cfg", "FIRMWARE.md", "VERIFY.md", "manifest.json",
            "Machine and size", "Probe and homing",
        ):
            self.assertIn(token, app)

    def test_readme_documents_pages_form(self):
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("### Guided web form (GitHub Pages)", readme)
        self.assertIn("docs/index.html", readme)
        self.assertIn("Pyodide", readme)
        self.assertIn("**Hosting:**", readme)


if __name__ == "__main__":
    unittest.main()
