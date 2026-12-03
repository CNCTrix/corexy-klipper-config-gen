import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def patch(path, pairs):
    p = ROOT / path
    text = p.read_text(encoding="utf-8", newline="")
    nl = "\r\n" if "\r\n" in text else "\n"
    for old, new in pairs:
        old = old.replace("\n", nl)
        new = new.replace("\n", nl)
        assert text.count(old) == 1, f"{path}: {old[:80]!r} found {text.count(old)}x"
        text = text.replace(old, new)
    p.write_text(text, encoding="utf-8", newline="")


# ---------------- chat knowledge ----------------
knowledge_path = ROOT / "docs" / "chat-knowledge.json"
entries = json.loads(knowledge_path.read_text(encoding="utf-8"))
if not any(e["id"] == "can_adapter" for e in entries):
    index = next(i for i, e in enumerate(entries) if e["id"] == "connection")
    entries.insert(index + 1, {
        "id": "can_adapter",
        "title": "USB-to-CAN adapter",
        "keywords": ["can adapter", "usb to can", "u2c", "utoc", "ucan", "pican", "bridge"],
        "answer": (
            "Only needed when the mainboard has no native CAN bus. Pick an adapter from "
            "BigTreeTech, Mellow (FLY), FYSETC or Isik's Tech in the print-head step; the "
            "generator records it and labels the host-side CAN setup. Onboards with native "
            "CAN (Octopus, Manta M8P V1.1, Monster8, Max EZ) do not need one."
        ),
        "link": "https://github.com/CNCTrix/corexy-klipper-config-gen/blob/main/docs/FIELD_GUIDE.md#can-adapter",
    })
    knowledge_path.write_text(
        json.dumps(entries, indent=2, ensure_ascii=False).replace("\n", "\r\n") + "\r\n",
        encoding="utf-8",
        newline="",
    )

# ---------------- FIELD_GUIDE ----------------
patch("docs/FIELD_GUIDE.md", [
    (
        "### Toolhead variant\n",
        "### CAN adapter\n\n"
        "Only needed when the chosen mainboard has no native CAN bus, for example the\n"
        "Fysetc Spider. Pick a USB-to-CAN adapter (BigTreeTech U2C, Mellow FLY-UTOC 1/3,\n"
        "FYSETC UCAN, Isik's Tech PiCAN or ToqueCAN) and the bundle records it in\n"
        "`printer.cfg`, `FIRMWARE.md` and `VERIFY.md`. The adapter lives between the\n"
        "Klipper host's USB port and the CAN bus, so it never appears as a Klipper MCU\n"
        "section. Boards with native CAN are not offered an adapter.\n\n"
        "### Toolhead variant\n",
    ),
])

# ---------------- DATA_MODEL ----------------
patch("docs/DATA_MODEL.md", [
    (
        "## `data/probes.json`",
        "## `data/can_adapters.json`\n"
        "\n"
        "```\n"
        "adapters[]\n"
        "  id, manufacturer, name, mcu, firmware, sources[], notes[]\n"
        "```\n"
        "\n"
        "USB-to-CAN adapters used when a mainboard has no native CAN bus\n"
        "(`can.native` is `false` or `unknown`). They are host-side hardware: the\n"
        "renderer only documents them in `printer.cfg`, `FIRMWARE.md` and `VERIFY.md`,\n"
        "and never emits a Klipper section for them. Select with `--can-adapter`; it is\n"
        "rejected unless the toolhead uses `--connection can`.\n"
        "\n"
        "## `data/probes.json`",
    ),
    (
        "Select with `--toolhead-design`, `--extruder`, `--hotend`, `--motor`, `--fans`,\n`--hotend-fan` and `--rgb`.",
        "Select with `--toolhead-design`, `--extruder`, `--hotend`, `--motor`, `--fans`,\n`--hotend-fan` and `--rgb`.",
    ),
])

# ---------------- README ----------------
patch("README.md", [
    (
        "toolhead design, extruder, hotend, motor, part-cooling fan, hotend fan, LEDs, probe pins, homing method and macros.",
        "toolhead design, extruder, hotend, motor, part-cooling fan, hotend fan, LEDs, CAN adapter, probe pins, homing method and macros.",
    ),
    (
        "| Toolhead electronics | `--toolhead`, `--toolhead-variant`, `--connection` |",
        "| Toolhead electronics | `--toolhead`, `--toolhead-variant`, `--connection`, `--can-adapter` |",
    ),
    (
        "4. Add a toolhead electronics board with `--toolhead`, `--toolhead-variant` and\n   `--connection can|usb` if you have one on the print head.",
        "4. Add a toolhead electronics board with `--toolhead`, `--toolhead-variant` and\n"
        "   `--connection can|usb` if you have one on the print head. With CAN on a\n"
        "   mainboard that has no native CAN bus, add `--can-adapter`.",
    ),
    (
        "See [`data/toolheads.json`](data/toolheads.json).\n",
        "See [`data/toolheads.json`](data/toolheads.json).\n"
        "\n"
        "### USB-to-CAN adapters\n"
        "\n"
        "When the selected toolhead board uses CAN but the mainboard has no native CAN\n"
        "bus (for example the Fysetc Spider), the form's print-head step asks for a\n"
        "USB-to-CAN adapter. `--can-adapter` selects the same thing from the CLI:\n"
        "\n"
        "- **BigTreeTech:** U2C V2.1\n"
        "- **Mellow (FLY):** FLY-UTOC 1, FLY-UTOC 3\n"
        "- **FYSETC:** UCAN\n"
        "- **Isik's Tech:** PiCAN, ToqueCAN\n"
        "\n"
        "The adapter connects the host's USB port to the CAN bus, so it is documented in\n"
        "`printer.cfg`, `FIRMWARE.md` and `VERIFY.md` but has no Klipper section. Boards\n"
        "with native CAN are never offered one. See [`data/can_adapters.json`](data/can_adapters.json).\n",
    ),
    (
        "- Hotend fan differing from the size the design normally uses\n",
        "- Hotend fan differing from the size the design normally uses\n"
        "- A CAN toolhead on a mainboard without native CAN and no USB-to-CAN adapter\n",
    ),
    (
        "| [`data/probes.json`](data/probes.json) | Probe definitions, section names, offsets and sources. |",
        "| [`data/probes.json`](data/probes.json) | Probe definitions, section names, offsets and sources. |\n"
        "| [`data/can_adapters.json`](data/can_adapters.json) | USB-to-CAN adapters for mainboards without native CAN. |",
    ),
    (
        "| Klipper sample configs | Hermit Crab CAN and generic EBB mappings | [Klipper config directory](https://github.com/Klipper3d/klipper/tree/master/config) |",
        "| Klipper sample configs | Hermit Crab CAN and generic EBB mappings | [Klipper config directory](https://github.com/Klipper3d/klipper/tree/master/config) |\n"
        "| USB-to-CAN adapters | BTT U2C, Mellow FLY-UTOC 1/3, FYSETC UCAN and Isik's Tech PiCAN/ToqueCAN product documentation | [BTT U2C](https://github.com/bigtreetech/U2C) · [Mellow FLY-UTOC](https://mellow.klipper.cn/en/docs/ProductDoc/ExtensionBoard/fly-utoc) · [FYSETC UCAN](https://github.com/FYSETC/UCAN) · [PiCAN](https://docs.isiks.tech/pican/manual/) · [ToqueCAN](https://docs.isiks.tech/toquecan/manual/) |",
    ),
])

# ---------------- RESEARCH ----------------
patch("docs/RESEARCH.md", [
    (
        "## 9. Risks / constraints carried into the design",
        "## 11. USB-to-CAN adapters\n"
        "\n"
        "CAN toolhead boards need a CAN interface on the host. Mainboards with a native\n"
        "transceiver provide it; the rest need a USB-to-CAN adapter between the host's USB\n"
        "port and the bus. `data/boards.json` records that capability in `can.native`, and\n"
        "`data/can_adapters.json` lists the adapters:\n"
        "\n"
        "| Adapter | MCU | Source |\n"
        "| --- | --- | --- |\n"
        "| BigTreeTech U2C V2.1 | STM32F072 | [BTT U2C](https://github.com/bigtreetech/U2C) |\n"
        "| Mellow FLY-UTOC 1 / UTOC 3 | STM32F072 / APM32F072 | [Mellow FLY-UTOC](https://mellow.klipper.cn/en/docs/ProductDoc/ExtensionBoard/fly-utoc) |\n"
        "| FYSETC UCAN | STM32F072CBT6 | [FYSETC UCAN](https://github.com/FYSETC/UCAN) |\n"
        "| Isik's Tech PiCAN | STM32F072 | [PiCAN manual](https://docs.isiks.tech/pican/manual/) |\n"
        "| Isik's Tech ToqueCAN | STM32F072 | [ToqueCAN manual](https://docs.isiks.tech/toquecan/manual/) |\n"
        "\n"
        "Adapters run Candlelight (gs_usb) firmware to appear as a Linux `can0`\n"
        "interface, or Klipper's USB-to-CAN bridge firmware to act as a CAN node. They\n"
        "never appear in `printer.cfg` as an MCU, so the generator only documents them.\n"
        "The selection is rejected without a CAN toolhead, and a board with native CAN\n"
        "gets a warning if an adapter is chosen anyway.\n"
        "\n"
        "## 9. Risks / constraints carried into the design",
    ),
])

# ---------------- browser test ----------------
patch("tests/browser/form.spec.js", [
    (
        "test('advanced mode sets the bed heat soak in the generated config'",
        "test('a CAN toolhead on a board without CAN asks for an adapter', async ({ page }) => {\n"
        "  await page.goto('/index.html');\n"
        "  await expect(page.locator('#wizard')).toBeVisible();\n"
        "  await page.locator('#advanced-mode').check();\n"
        "  await page.selectOption('#board', 'spider');\n"
        "  await page.locator('#next').click();\n"
        "  await expect(page.locator('#toolhead')).toBeVisible();\n"
        "  await page.selectOption('#toolhead', 'btt_ebb36_42_can_v1_2');\n"
        "  await expect(page.locator('#can_adapter')).toBeVisible();\n"
        "  await page.selectOption('#connection', 'can');\n"
        "  await expect(page.locator('#can_adapter option[value=\"fysetc_ucan\"]')).toHaveCount(1);\n"
        "  await page.selectOption('#can_adapter', 'fysetc_ucan');\n"
        "  await toReview(page);\n"
        "  await expect(page.locator('#step')).toContainText('CAN adapter: fysetc_ucan');\n"
        "});\n\n"
        "test('a mainboard with native CAN is not asked for an adapter', async ({ page }) => {\n"
        "  await page.goto('/index.html');\n"
        "  await expect(page.locator('#wizard')).toBeVisible();\n"
        "  await page.locator('#advanced-mode').check();\n"
        "  await page.selectOption('#board', 'octopus_v1_1');\n"
        "  await page.locator('#next').click();\n"
        "  await page.selectOption('#toolhead', 'btt_ebb36_42_can_v1_2');\n"
        "  await page.selectOption('#connection', 'can');\n"
        "  await expect(page.locator('#can_adapter')).toHaveCount(0);\n"
        "});\n\n"
        "test('advanced mode sets the bed heat soak in the generated config'",
    ),
])

print("docs and browser tests patched")
