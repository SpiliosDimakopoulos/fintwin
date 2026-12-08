#!/usr/bin/env bash
# Gate of predictions-archive.yml: should this run archive the week?
#   EVENT=workflow_dispatch                      -> ok=true  (a manual or watchdog catch-up archive)
#   aggregate job of the data run not success    -> exit 1   (red, never a silent skip; S5 marks the week as a gap later)
#   success, predictions-<week> already released -> ok=false (a re-run of the data run; the release is immutable)
#   success, release clearly not found           -> ok=true
#   any lookup error (API, permission, no date)  -> exit 1
# Only aggregate counts: a web-only break (job `parity`) still archives the week.
# Env: EVENT, TRIGGER_RUN_ID, GITHUB_REPOSITORY, GITHUB_OUTPUT (and GH_TOKEN for gh). Uses only gh and GNU date.
# Test: .github/scripts/test_archive_gate.sh
set -uo pipefail

if [ "${EVENT:-}" = "workflow_dispatch" ]; then
  echo "ok=true" >> "$GITHUB_OUTPUT"
  exit 0
fi

# filter=all: a "re-run failed jobs" attempt (e.g. parity only) may not list the aggregate job of an earlier attempt
jobs_url="repos/$GITHUB_REPOSITORY/actions/runs/$TRIGGER_RUN_ID/jobs?filter=all&per_page=100"
c=$(gh api "$jobs_url" --jq '.jobs[] | select(.name == "aggregate") | .conclusion') || c=""
if ! grep -qx success <<< "$c"; then
  echo "data run $TRIGGER_RUN_ID: aggregate is '${c:-none}', not success: nothing to archive this week" >&2
  exit 1
fi

started=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$TRIGGER_RUN_ID" --jq .run_started_at) || started=""
# an empty date would silently mean "today" to GNU date
if [ -z "$started" ] || ! week=$(date -u -d "$started" +%G-%V); then
  echo "cannot read the start date of run $TRIGGER_RUN_ID" >&2
  exit 1
fi

if rel=$(gh release view "predictions-$week" -R "$GITHUB_REPOSITORY" 2>&1); then
  echo "predictions-$week already released; this re-run archives nothing (immutable release)"
  echo "ok=false" >> "$GITHUB_OUTPUT"
  exit 0
fi
# only a clear "not found" means not archived yet; any other error must not pass as absent
if ! grep -qi "not found" <<< "$rel"; then
  echo "cannot tell whether predictions-$week exists: $rel" >&2
  exit 1
fi
echo "ok=true" >> "$GITHUB_OUTPUT"
