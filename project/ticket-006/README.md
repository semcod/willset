# Ticket 006: Fix PERF-AUDIT findings in store and benchmark runner

- **ID**: ticket-006
- **Owner**: tom
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-10-17

## Goal and scope

Remediate AST performance audit (`PERF-AUDIT-*`) findings in `operations/willset/store.py` and `operations/benchmarks/integrity.py`, and adopt Wellmanifest standard packs in `.governance/standard-adoption.json`.

## Acceptance criteria

- [x] AC-01: `audit_repository` reports 0 findings across the repository.
- [x] AC-02: `.governance/standard_pack_check.py` reports 0 findings and all unit tests pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
