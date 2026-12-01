# Ticket 009: Enable coordination.idleTakeover policy in governance manifest

- **ID**: ticket-009
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-11-30

## Goal and scope

Enable `coordination.idleTakeover` (`enabled: true`, `idleMinutes: 15`,
`leaseMinutes: 120`) in `.governance/manifest.json` so stale leases can be
safely handed over via `.governance/idle_takeover.py`.

SESSION_EXECUTION_AUTHORIZATION: User authorized autonomous execution, testing, and protected PR publication in active session.

## Acceptance criteria

- [x] AC-01: `.governance/manifest.json` configures `coordination.idleTakeover` (`enabled: true`, `idleMinutes: 15`, `leaseMinutes: 120`) valid against `.governance/manifest.schema.json`.
- [x] AC-02: `pytest`, `./project/governance-check.sh --base origin/main`, and `wellman check` pass with `0` errors.

## Evidence

- Enabled `coordination.idleTakeover` in `.governance/manifest.json`.
- Verified `idle_takeover.py observe`, `pytest`, `./project/governance-check.sh --base origin/main`, and `wellman check`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
