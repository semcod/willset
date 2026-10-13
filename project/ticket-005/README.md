# Ticket 005: Upgrade new-project governance adoption to 0.20.97

- **ID**: ticket-005
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-10-13

## Goal and scope

The first CI run on willset (PR #1, after the repository was published on
2026-10-13) failed `governance / enforce`. The managed 0.20.45 workflow runs
`standard_pack_check.py --strict` regardless of the `audit` mode in
`.governance/standard-adoption.json`, so the `baseline` profile's missing
packs fail every PR. Current new-project lets the adopter's mode decide.

This ticket applies the pinned updater from wellmanifest/new-project
`c6587635bafb054241fd71fd22793af47acae83b` (0.20.97, the revision
wellmanifest/data-plane adopted):

```sh
python3 <new-project@c6587635>/scripts/create_adoption_lock.py \
  --target-root . --source-revision c6587635bafb054241fd71fd22793af47acae83b --upgrade
```

`--check` then reports `up-to-date`. `pyproject.toml` `[tool.wellmanifest]` is
regenerated from the new lock (GOV-PACKAGING-002). No managed file is edited by
hand.

`governance / remote lifecycle` also needs the repository setting
`delete_branch_on_merge=true`, which is the owner's action.

## Acceptance criteria

- [x] AC-01: Scope is approved by a human owner (owner request 2026-10-13).
- [ ] AC-02: The pinned updater's `--check` reports `up-to-date`.
- [ ] AC-03: `./project/governance-check.sh` passes.

## Tracking boundary

This directory contains the minimal reviewed intent.
