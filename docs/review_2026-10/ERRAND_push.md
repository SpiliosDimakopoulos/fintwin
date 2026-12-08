# Errand: push the weekly-build fix (one press) — deadline 2027-01-12

Why the deadline: the B4 Q1 2027 round needs an archive whose asof falls in the first 14 days of the quarter
(2027-01-01..2027-01-14, docs/growth/B4_PROSPECTIVE.md). The last chance is the Monday 2027-01-11 data run, so the
fix must be on main by 2027-01-12 at the latest for a re-run inside the window, else the round is VOID.

One command, ends by itself (PowerShell, no prompt):

    powershell -NoProfile -ExecutionPolicy Bypass -File C:/Users/USER/AppData/Local/idea-worktrees/20261208-063432-comp-project/docs/review_2026-10/errand_push.ps1

What it does: (1) switches the Zenodo webhook off (no DOI for weekly predictions-* releases; existing records stay);
(2) checks the branch is origin/main plus the fix commits only (no rev5 commit), pushes it as fix/weekly-build, opens
the PR, waits for CI, merges; (3) dispatches data.yml once — when green, predictions-archive runs by itself and its
manifest carries the derived gap marker for 2026-47..2026-50 (missed, not re-run); the Tuesday watchdog cron
dispatches the archive if the chain did not fire; (4) dispatches the watchdog in fixture mode, which opens and closes
one test issue. Done = marker C:/Users/USER/AppData/Local/fintwin-ops/errand_push.done.

Already done without him: the daily master report task `FinTwin-master-report` (08:30, script
master_report_task.ps1 copied to C:/Users/USER/AppData/Local/fintwin-ops-task.ps1), which records A1/A2/A4/A5/A8
into the idea's outcome proof and raises one repair errand only when a failure stays open.
