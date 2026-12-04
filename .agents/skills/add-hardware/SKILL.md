---
name: add-hardware
description: Add and verify new 3D printer mainboards, toolhead boards, probes, or mechanical components in corexy-klipper-config-gen while keeping pin parity, schema accuracy, and generated docs in sync.
---

# Add hardware

Use this skill when adding a mainboard, toolhead board, probe or mechanical
component to `data/`, or when correcting an existing entry's pins.

- Pull the upstream vendor or Klipper `.cfg` into `reference/` first, so the
  parity tests in `tests/test_reference_parity.py` compare the new entry against
  the source it was transcribed from.
- Match firmware prose to `bootloader_offset_kib` and `clock_mhz`. A board that
  reuses a driver socket declares `z_motors_max` and `shared_sockets` instead of
  duplicating pins, and an intentional pin difference goes into
  `WIRING_VARIANTS` with the reason, never a skipped assertion.
- Run `python tools/check_sources.py`, `python tools/sync_docs.py`,
  `python tools/build_compat.py`, then `python tools/build_compat.py --check`.
- Run `python -m unittest discover -s tests`, plus
  `python generate.py --matrix --out out/matrix --fail-on-errors` when the change
  can affect rendering.
- Update `PROGRESS.md` (under 80 lines), keep one topic per commit, and push
  `main` with the Codebuff trailer from `AGENTS.md`.
