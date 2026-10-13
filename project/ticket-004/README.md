# Ticket 004: Data-plane pilot: hash-chained append-only audit with verify and benchmark

- **ID**: ticket-004
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-10-13

## Goal and scope

Pilot of the wellmanifest/data-plane audit pattern in willset, requested by the
owner on 2026-10-13 ("wdrazaj nowy pilot"), with a benchmark proving the change
does not regress and refinement where it did.

- Schema 2: `audit.event_hash` hash chain, append-only triggers, migration of
  schema 1 databases with their history.
- `Store.verify()` and `willset verify`: chain and revision replay against
  `definitions` and `stored_values`; exit 1 on any problem.
- `operations/benchmarks/integrity.py`: before/after benchmark with
  regression thresholds (`--check`).

## Benchmark and refinement

The first variant (a separate `audit_chain` table) wrote one extra page per
commit: 3.24 instead of 2.21 WAL frames per `set`, +21% storage. A view-based
variant removed the extra page but executed more SQLite VM instructions
(+94 per `set`). The delivered variant computes the link inside the inserting
statement:

| Metric | Before | After |
|---|---|---|
| WAL frames per `set` | 2.21 | 2.23 |
| SQLite VM instructions per `set` (insert) | 166 | 199 |
| Bytes per `set` after checkpoint | 573 | 573 |
| `set` CPU p50, disk, 3 rounds | 714 µs | 637 µs |
| `define` CPU p50, disk | 563 µs | 642 µs |
| `get` CPU p50 | 19 µs | 20 µs |
| `verify`, 110 records | — | 1.8 ms |

On tmpfs, where fsync is free, `set` costs about 17 µs more CPU (66 → 83 µs,
median of 9 interleaved rounds). The host was heavily loaded (load average
about 60), so wall-clock times were not comparable; the thresholds use CPU,
storage and verify only. All five `--check` thresholds pass.

## Acceptance criteria

- [x] AC-01: Scope is approved by a human owner (owner request 2026-10-13).
- [ ] AC-02: The test suite passes, including tamper, drift, migration and
      two-writer cases in `operations/tests/test_audit_chain.py`.
- [ ] AC-03: `integrity.py --check` passes against main.
- [ ] AC-04: `./project/governance-check.sh` passes.

`test_cli_and_private_uds_worker` is flaky under heavy host load on main as
well (its worker does not stop within 5 s); this ticket does not change it.

## Tracking boundary

This directory contains the minimal reviewed intent.
