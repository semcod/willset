# Ticket 013: Expose --version flag in willset CLI (#10)

- **ID**: ticket-013
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-08

## Goal and scope

Expose `-V` / `--version` CLI version introspection on `willset` (`operations/willset/cli.py`) using `willset.__version__` and cover it with unit tests (`operations/tests/test_cli_version.py`) to resolve `PYTHON-DIST-002` (closes #10).

## Acceptance criteria

- [x] AC-01: `willset --version` and `willset -V` print `willset <__version__>` and exit `0`.
- [x] AC-02: `operations/tests/test_cli_version.py` and the full repository test suite pass; `PYTHON-DIST-002` is cleared and `./project/governance-check.sh` passes.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
