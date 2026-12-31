# Ticket 017: Stop the settings server on every SIGTERM

- **ID**: ticket-017
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-31

## Goal and scope

`willset serve` sometimes ignored SIGTERM and kept running: 2 of 120 stops sent right after a
client left. The handler raises `KeyboardInterrupt`, but Python drops an exception that is
raised while a connection's files are being closed. A signal that arrives just before
`accept()` blocks has the same effect. A service manager then has to kill the server, and
`test_cli_and_private_uds_worker` fails at random on a loaded host.

The handler now also records the request, and `accept()` waits at most half a second.
Found while preparing the OneDev check of this repository (PLF-45004).

## Acceptance criteria

- [x] AC-01: The server stops after SIGTERM also when the exception was lost.
- [x] AC-02: The exit code 130 and the removal of the socket stay as they were.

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
| Estimated effort | 47 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
