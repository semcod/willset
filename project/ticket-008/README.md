# Ticket 008: Optional uritime-urtlog bridge and extra for willset URN settings audit

- **ID**: ticket-008
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-11-20
- **Authorization**: SESSION_EXECUTION_AUTHORIZATION (autonomous pilot rollout of optional uritime-urtlog integration and publication)

## Goal and scope

Add a zero-mandatory-dependency, strictly opt-in `willset.urtlog_bridge` module activated only when `URTLOG_STATE_DIR` is set and `urtlog` is importable, paired with `[project.optional-dependencies] urtlog = ["uritime-urtlog>=0.3.0"]` in `pyproject.toml`:

- Hook `Store.define()` and `Store.set()` fail-open after SQLite commit to emit redacted lifecycle events into `UrtLogStore` (never logging raw values or secrets).
- Register explicit target resource URNs, `urn:willset:registry:definitions`, and `willman://operation/willset.settings/v1` into `UnifiedRegistry`.

## Acceptance criteria

- [x] AC-01: No-op when `URTLOG_STATE_DIR` is unset and fail-open when `urtlog` is absent; zero mandatory runtime dependencies.
- [x] AC-02: Live `Store.define()` and `Store.set()` emit redacted events to `UrtLogStore` and register URNs + operation URI in `UnifiedRegistry` while keeping `store.verify()["ok"] is True`.
- [x] AC-03: Full test suite and `./project/governance-check.sh` pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
