# Ticket 016: Add optional read-only ApiFit CLI preview profile for willset

- **ID**: ticket-016
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-20

## Goal and scope

Add a pure-stdlib optional read-only ApiFit CLI preview profile for `willset`:
- `operations/willset/apifit_ask.py`: exposes `registry()`, `preview()`, and `main()` conforming to `wellmanifest.api-registry/v1` with 5 read-only CLI endpoints (`willset.version`, `willset.list`, `willset.history`, `willset.verify`, `willset.get`), fail-closed loading when `apifit.ask` is absent, and strict argv validation rejecting mutating subcommands (`init`, `define`, `set`, `sql`, `invoke`, `worker`, `task`, `serve`) or `--db`/`--write` flags.
- `operations/tests/apifit/requirements.txt`: offline wheelhouse pin (`--no-index`, `apifit==0.4.1`).
- `operations/tests/test_apifit_ask.py`: unit and optional live round-trip tests covering read-only constraints, fail-closed missing dependency, tampered argv rejection, and Polish/English prompt compilation.

## Acceptance criteria

- [x] AC-01: Read-only registry, strict argv validator, and CLI preview implemented using pure stdlib modules.
- [x] AC-02: `pytest` suite passes both without `apifit` and with `apifit.ask` on `PYTHONPATH`.
- [x] AC-03: `./project/governance-check.sh --base origin/main --head HEAD` and `wellman check` pass with 0 errors in worktree.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 48/100 |
| Complexity | M |
| Estimated effort | 50 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
