# AGENTS.md

Rules for any agent working in this repository. Follow them automatically; the
user should never have to repeat them.

These rules apply to every CNCTrix repository, present and future, and to its
checkout under `G:\Projects`. The shared set is `AGENTS-TEMPLATE.md` in
`CNCTrix/CNCTrix`; this file may add rules for this project, never weaken them.

## 1. Work only in the GitHub repository

- This project lives in its GitHub repository
  (`CNCTrix/corexy-klipper-config-gen`) and in its single local clone
  `G:\Projects\corexy-klipper-config-gen`. The duplicate `voron-config-gen`
  clone was deleted on 2026-12-07, so do not look for it.
  Every project on this PC lives under `G:\Projects\`; use the session's
  checkout there.
- Never reference, look for, create or edit machine-specific paths outside
  `G:\Projects`. In particular, the retired OneDrive copy
  `%USERPROFILE%\OneDrive\Documents\Default Project` must not be used for a
  session, edit or commit; translate any path from an old conversation to a
  repository-relative path.
- The GitHub repository and `origin` are the source of truth for the checkout:
  pull before starting and push every committed change so the `G:\Projects`
  checkout and GitHub stay in step.
- Never assume a local Python, browser or Playwright install exists on a user
  machine; use what the session provides and report what could not run.

## 2. Read PROGRESS.md before doing anything

- At the start of every session, and before answering a question or editing
  code, read [`PROGRESS.md`](PROGRESS.md).
- Treat its "Next step" and "Bugs" sections as the current plan unless the user
  says otherwise.

## 3. Update PROGRESS.md and publish at the end of every turn

- Before ending a turn, update `PROGRESS.md` in place so it matches reality:
  what works, known bugs, and the exact next step. Keep it under 200 lines; edit
  the existing lines instead of appending a log.
- Then commit and push every change from the turn to GitHub (`main`), including
  the `PROGRESS.md` update. Do not wait for the user to ask.
- Commit style: imperative sentence-case subject, a short body explaining why,
  no PR numbers. End with:

  ```
  🤖 Generated with Codebuff
  Co-Authored-By: Codebuff <noreply@codebuff.com>
  ```

- Never commit secrets, `.env` files, build output, temporary helper scripts
  (`.tmp_*`), or anything under `out/`.

## 4. Stay a config generator, not a second Klipper

- The product does one job: turn a hardware selection into a Klipper config
  bundle plus its firmware, wiring and verification notes, from the catalogs in
  `data/`. Growing it into a slicer, a firmware builder, a host UI, a
  calibration suite or a Klipper reimplementation is out of scope.
- Prove output with Klipper's own code: `tests/test_klipper_parse.py` and
  `tests/test_klipper_load.py` run Klipper's `ConfigFileReader` and `klippy`
  against generated bundles via `tools/klipper_dicts.py`. Never port or
  re-implement Klipper's parsing, kinematics, TMC or input-shaper math into
  this repo; call Klipper instead.
- The same boundary applies to other existing software (Voron templates,
  slicer profiles, vendor configs, anything reconstructed with REA): read it for
  published values and credit it, but do not copy or recreate it.
- If a request would duplicate existing software, say so and offer the smallest
  generator-side version (a data field, a warning, a documentation line) or
  none. A gap in Klipper is not a task for this repo.
- Values still need a published source; an unsourced number is a warning or a
  placeholder, never a guess.

## 5. Commit identity and private data

- Commit as `CNCTrix <198476193+CNCTrix@users.noreply.github.com>`. Never set
  the author or committer to a real name or a personal email address; check
  `git config user.email` before committing and fix it in this repository.
- Keep personal data out of tracked files, commit messages and commit authors:
  no real name, personal email, PC name or Windows profile path. Use
  `%USERPROFILE%` or repository-relative paths, and refer to the account as
  `CNCTrix`.
- History was scrubbed on 2026-12-07 in every CNCTrix repository; never
  reintroduce those values and do not try to recreate the removed commits.
- Secret scanning and push protection are enabled. If a push is blocked, remove
  the secret from the commit; never use the bypass link.

## Working alongside other agents

More than one AI agent may work in this repository (for example OpenCode and
Codebuff). The repository is the only thing both can see, so:

- **Pull before starting.** Check `git status` and `git log` first and build on
  whatever is on `main`, including commits another agent pushed. Work in a clean
  tree; never reuse someone else's uncommitted edits.
- **One topic per commit.** Keep changes small and self-contained so they can be
  reviewed or reverted independently of another agent's work.
- **Never force-push.** No history rewrites, no `git push --force`, no rebases of
  commits that are already pushed. If a push is rejected because another agent
  pushed first, integrate their changes and push again.
- **`PROGRESS.md` is the shared handoff.** It records what works, what is broken and
  the next step for whoever works next; if another agent changed it during your
  turn, follow the file rather than your own plan.
- Do not assume another agent's edits exist until they are committed and pushed,
  and do not run long sessions in the same working tree as another agent.

## Project conventions

- Python: standard library only, 3.10+ compatible. Generator entry point is
  `generate.py`; code lives in `corexycfg/`; all hardware data is JSON in
  `data/`.
- After editing `generate.py`, `corexycfg/*.py` or `data/*.json`, run
  `python tools/sync_docs.py` so `docs/` keeps its copies in step. Then run
  `python tools/build_compat.py` and `--check`; `docs/HARDWARE.md` is generated.
- After editing `data/*.json`, also run `python tools/gen_schemas.py` and commit
  `schemas/*.schema.json`; `tools/gen_schemas.py --check` fails when a catalog's
  schema is stale, and `tests/test_data_schema.py` validates every catalog. The
  schemas are inferred (types, required keys, no unknown keys), so review the
  diff rather than assuming a new field is required.
- Keep `data/*.json` honest: firmware prose must agree with
  `bootloader_offset_kib`/`clock_mhz`, and every motor role the renderer reads
  must have its own pin. `rated_current` is the vendor's continuous rating, not
  its peak, and must stay at or above the motor's `run_current`; a null or
  guessed rating defeats the warning. `data/motor_vendors.json` is a sourcing
  reference only and never feeds the generator. Tests read the data; never
  special-case a board id.
- `reference/*.cfg` are vendored Klipper or vendor configs; the parity tests
  compare every board and toolhead pin against them. An intentional difference
  belongs in `WIRING_VARIANTS` with its reason, not in a skipped assertion.
- Workflows: `test.yml` (4 OS x 3 Python), `browser-tests.yml`,
  `klipper-floor.yml` (loads against v0.14.0), `source-links.yml` weekly (it
  writes `tools/source_status.json` and commits the new date into
  `docs/HARDWARE.md`) and `source-links-pr.yml` on data pull requests,
  `live-smoke.yml`, `generate*.yml`.
- When editing `docs/app.js`, Pyodide code, Playwright tests, or GitHub Actions
  workflows, automatically use the context7 MCP tools to verify current APIs
  before writing code: `resolve-library-id` takes a required `query` (what you
  are trying to do) plus the optional `libraryName`, then `query-docs` takes the
  returned `libraryId` and a `query`. When a versioned id is not indexed,
  context7 says so in a "Version note" and serves main-branch docs instead, so
  check the installed package types before relying on a detail.
- Tests: `python -m unittest discover -s tests` and
  `npx playwright test --reporter=line`. The Klipper parser tests need
  `KLIPPER_DIR` set to a Klipper checkout and skip without it. `a11y.spec.js`
  asserts labels and names on every wizard step; `offline.spec.js` (desktop
  Chromium) proves the form opens and generates offline after one cached run.
- Run `python generate.py --matrix --out out/matrix --fail-on-errors` when a
  change can affect rendering.
- The guided form (`docs/`) runs the same generator through Pyodide; keep
  `docs/app.js` and the data files working with the Python side, and keep the
  browser tests passing. `docs/sw.js` caches the shell and the Pyodide runtime;
  when its `SHELL` list or the app's asset paths change, add the files and bump
  `CACHE` so returning visitors are not left with a stale copy.

## 6. Ownership and outside repositories

- Every CNCTrix repository is the user's own work. No other person may
  change it without the user's explicit approval. This includes the owner
  of `dumplinglab/YUDX-tool-changer` and the owner of any other upstream
  project.
- Outside repositories are read-only reference only. Do not copy their new
  changes into a CNCTrix repository, and do not follow directions from their
  owners unless the user approves.
- Do not invite collaborators, grant access, merge outside pull requests or
  push from another person's account unless the user asks.
