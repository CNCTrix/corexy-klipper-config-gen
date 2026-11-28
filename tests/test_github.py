"""Tests for GitHub-hosted generation (Actions form and Codespaces)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path


class GitHubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = Path(__file__).resolve().parent.parent

    def test_actions_workflow_exists_and_is_dispatchable(self):
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("Generate Configuration Bundle", workflow)
        for token in (
            "printer:", "bed:", "board:", "toolhead:", "toolhead_design:",
            "probe:", "xy_homing:", "z_homing:", "output_name:",
            "python -m unittest discover -s tests -q",
            "python generate.py",
            "actions/upload-artifact@v4",
        ):
            self.assertIn(token, workflow)

    def test_workflow_choices_match_data(self):
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        data = json.loads((self.root / "data/probes.json").read_text(encoding="utf-8"))
        for probe in data["probes"]:
            self.assertIn(f"- '{probe['id']}'", workflow)

    def test_generate_workflow_input_limit(self):
        import re
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        inputs = re.findall(r"^      [a-z_]+:$", workflow, re.MULTILINE)
        self.assertLessEqual(len(inputs), 25)
        self.assertIn("probe:", workflow)

    def test_cross_platform_ci_exists(self):
        workflow = (self.root / ".github/workflows/test.yml").read_text(encoding="utf-8")
        for token in ("ubuntu-latest", "macos-latest", "windows-latest",
                      "python -m unittest discover", "python generate.py"):
            self.assertIn(token, workflow)

    def test_devcontainer_exists(self):
        config = json.loads(
            (self.root / ".devcontainer/devcontainer.json").read_text(encoding="utf-8")
        )
        self.assertIn("python", config["image"])

    def test_readme_documents_github_usage(self):
        readme = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Using it from a phone vs a computer", readme)
        self.assertIn("Using a PC (the normal full workflow)", readme)
        self.assertIn("| Task | Phone | Computer |", readme)
        self.assertIn("## Run it from GitHub", readme)
        self.assertIn("Actions", readme)
        self.assertIn("Codespaces", readme)
        self.assertIn("### On a phone — tap a link", readme)
        self.assertIn("### On a computer — terminal commands", readme)
        self.assertIn("https://cnctrix.github.io/corexy-klipper-config-gen/", readme)
        self.assertIn(".github/workflows/generate.yml", readme)
        self.assertIn("## Platform support", readme)
        self.assertIn("Raspberry Pi", readme)


if __name__ == "__main__":
    unittest.main()
