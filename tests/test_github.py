"""Tests for GitHub-hosted generation (Actions form and Codespaces)."""

from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path


PINNED_ACTION = re.compile(
    "uses:[ ]+[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}[ ]+#[ ]+v[0-9]+([.][0-9]+)*$"
)

# Not part of the repository: dependencies, virtualenvs and caches can ship their
# own action.yml files that this project does not control.
IGNORED_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}


def find_action_files(root):
    """Every action.yml/action.yaml in the repository, outside dependencies."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in IGNORED_DIRS]
        found.extend(
            Path(dirpath) / name
            for name in filenames
            if name in ("action.yml", "action.yaml")
        )
    return sorted(found)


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
            "actions/upload-artifact@",
        ):
            self.assertIn(token, workflow)

    def _assert_actions_pinned(self, paths, kind):
        """Every remote uses: line must name a 40-hex SHA and a '# vX.Y.Z' comment.

        Local composite references (``uses: ./...``) are skipped: they carry no
        tag that can move and already point at the commit that defines them.
        Returns how many remote uses: lines were checked.
        """
        checked = 0
        for path in paths:
            for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("- "):
                    line = line[2:].strip()
                if not line.startswith("uses:"):
                    continue
                if line.startswith("uses: ./"):
                    continue
                checked += 1
                with self.subTest(kind=kind, file=path.name, line=number, text=line):
                    self.assertRegex(
                        line,
                        PINNED_ACTION,
                        f"{path.name}:{number} must pin the action to a 40-hex commit "
                        f"SHA with a '# vX.Y.Z' comment",
                    )
        return checked

    def test_every_action_is_pinned_to_a_sha_with_a_version(self):
        """Every uses: line in every workflow carries a 40-hex SHA and a version comment."""
        workflows = sorted((self.root / ".github/workflows").glob("*.yml"))
        self.assertTrue(workflows, "no workflow files found")
        checked = self._assert_actions_pinned(workflows, "workflow")
        self.assertGreaterEqual(checked, 10, "expected the workflows to use actions")

    def test_composite_actions_pin_every_remote_use(self):
        """Composite action.yml files follow the same rule as workflows.

        ``.github/workflows`` is not the only place an action is named, and
        ``.github/actions`` is not the only place a composite action lives: any
        directory can be used as ``uses: ./<path>``, so the whole tree is
        scanned. Dependency and cache directories are skipped, since their
        contents are not this project's to pin.
        """
        self._assert_actions_pinned(find_action_files(self.root), "composite action")


    def test_workflow_choices_match_data(self):
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        data = json.loads((self.root / "data/probes.json").read_text(encoding="utf-8"))
        for probe in data["probes"]:
            self.assertIn(f"- '{probe['id']}'", workflow)

    def test_workflow_offers_the_can_adapters(self):
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        data = json.loads(
            (self.root / "data/can_adapters.json").read_text(encoding="utf-8")
        )
        self.assertIn("can_adapter:", workflow)
        self.assertIn('args+=(--can-adapter "$CAN_ADAPTER")', workflow)
        self.assertIn("CAN_ADAPTER: ${{ inputs.can_adapter }}", workflow)
        for adapter in data["adapters"]:
            self.assertIn(f"- '{adapter['id']}'", workflow)

    def test_workflow_covers_build_area_hotend_fan_and_rgb(self):
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        components = json.loads(
            (self.root / "data/toolhead_components.json").read_text(encoding="utf-8")
        )
        self.assertIn("build_area:", workflow)
        self.assertIn("BUILD_AREA: ${{ inputs.build_area }}", workflow)
        self.assertNotIn("build_x:", workflow)
        self.assertIn('args+=(--hotend-fan "$HOTEND_FAN")', workflow)
        self.assertIn('args+=(--rgb "$RGB")', workflow)
        for fan in components["hotend_fans"]:
            self.assertIn(f"- '{fan['id']}'", workflow)
        for rgb in components["rgb"]:
            self.assertIn(f"- '{rgb['id']}'", workflow)

    def test_generate_workflow_input_limit(self):
        import re
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        inputs = re.findall(r"^      [a-z_]+:$", workflow, re.MULTILINE)
        self.assertLessEqual(len(inputs), 25)
        self.assertIn("probe:", workflow)

    def test_workflow_offers_both_printer_families(self):
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        for printer in ("flying_gantry", "moving_bed"):
            self.assertIn(f"- '{printer}'", workflow)
        self.assertNotIn("custom_flying", workflow)
        self.assertNotIn("custom_moving", workflow)
        self.assertNotIn("- 'custom'", workflow)

    def test_workflow_validates_build_area_before_generating(self):
        workflow = (self.root / ".github/workflows/generate.yml").read_text(encoding="utf-8")
        self.assertIn("name: Validate build area", workflow)
        self.assertIn("build_area must be XxYxZ", workflow)
        self.assertLess(
            workflow.index("name: Validate build area"),
            workflow.index("name: Generate bundle"),
        )

    def test_cross_platform_ci_exists(self):
        workflow = (self.root / ".github/workflows/test.yml").read_text(encoding="utf-8")
        for token in ("ubuntu-latest", "ubuntu-24.04-arm", "macos-latest",
                      "windows-latest", "python -m unittest discover", "python generate.py"):
            self.assertIn(token, workflow)

    def test_klipper_is_pinned_and_drift_is_watched(self):
        script = (self.root / "tools/clone_klipper.sh").read_text(encoding="utf-8")
        pinned = re.search(r"^PINNED=([0-9a-f]{40})", script, re.MULTILINE)
        self.assertIsNotNone(pinned, "clone_klipper.sh must pin a 40-character commit")
        workflow = (self.root / ".github/workflows/test.yml").read_text(encoding="utf-8")
        self.assertIn("tools/clone_klipper.sh", workflow)
        self.assertNotIn(
            "git clone --depth 1 https://github.com/Klipper3d/klipper.git", workflow
        )
        drift = (self.root / ".github/workflows/klipper-latest.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("--latest", drift)
        self.assertIn("cron:", drift)
        # A red scheduled run must not be silent, and a green one must clear it:
        # the failure job opens or updates an issue, the success job closes it.
        for token in (
            "if: failure()",
            "issues: write",
            "gh issue create",
            "gh issue comment",
            "if: success()",
            "gh issue close",
        ):
            self.assertIn(token, drift)
        guide = (self.root / "docs/HOST_SETUP.md").read_text(encoding="utf-8")
        self.assertIn(pinned.group(1)[:7], guide)

    def test_advanced_and_browser_workflows_exist(self):
        advanced = (self.root / ".github/workflows/generate-advanced.yml").read_text(encoding="utf-8")
        self.assertIn("cli_args", advanced)
        self.assertIn("python generate.py", advanced)
        browser = (self.root / ".github/workflows/browser-tests.yml").read_text(encoding="utf-8")
        self.assertIn("npx playwright install", browser)
        self.assertIn("npm run test:browser", browser)
        config = (self.root / "playwright.config.js").read_text(encoding="utf-8")
        for token in ("iphone-webkit", "android-chromium", "iPhone 13", "Pixel 5",
                      "/index.html"):
            self.assertIn(token, config)
        spec = (self.root / "tests/browser/form.spec.js").read_text(encoding="utf-8")
        for token in ("help-box", "downloads a", "help"):
            self.assertIn(token, spec)

    def test_live_smoke_workflow_exists(self):
        workflow = (self.root / ".github/workflows/live-smoke.yml").read_text(encoding="utf-8")
        for token in ("pages-build-deployment", "corexycfg/__init__.py",
                      "corexycfg/flags.py", "corexycfg/geometry.py",
                      "corexycfg/ingest.py", "data/printers.json",
                      "data/machines.json", "data/flags.json", "sw.js",
                      "nema14_pancake_20", "./corexycfg/flags.py",
                      "./data/machines.json"):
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
        self.assertIn("## Run it now", readme)
        self.assertIn("https://cnctrix.github.io/corexy-klipper-config-gen/", readme)
        self.assertIn("https://github.com/CNCTrix/corexy-klipper-config-gen/actions/workflows/generate.yml", readme)
        self.assertIn("Codespaces", readme)
        self.assertIn("### On a phone — tap a link", readme)
        self.assertIn("### On a computer — terminal commands", readme)
        self.assertIn("https://cnctrix.github.io/corexy-klipper-config-gen/", readme)
        self.assertIn(".github/workflows/generate.yml", readme)
        self.assertIn("## Platform support", readme)
        self.assertIn("Raspberry Pi", readme)


if __name__ == "__main__":
    unittest.main()
