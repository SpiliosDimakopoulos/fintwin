#!/usr/bin/env bash
# Gate of predictions-archive.yml: should this run archive the week?
#   EVENT=workflow_dispatch                               -> ok=true  (a manual or watchdog catch-up archive)
#   newest attempt that ran `aggregate` is not success    -> exit 1   (red, never a silent skip)
#   success, predictions-<week> released with all assets -> ok=false (a re-run of the data run; immutable release)
#   success, predictions-<week> draft or missing an asset -> exit 1   (an incomplete archive is a visible failure)
#   success, release clearly not found                    -> ok=true
#   any lookup error (API, permission, no date, output)   -> exit 1
# Only aggregate counts: a web-only break (job `parity`) still archives the week. The week is the ISO week of the
# moment aggregate finished (the export stamps meta.generated = that UTC date, which archive_predictions.py uses),
# not of the run start: a run started Sunday 23:50 that exports on Monday archives Monday's week.
# Env: EVENT, TRIGGER_RUN_ID, GITHUB_REPOSITORY, GITHUB_OUTPUT (and GH_TOKEN for gh). Uses only gh and GNU date.
# Test: .github/scripts/test_archive_gate.sh
set -uo pipefail

out() { echo "$1" >> "$GITHUB_OUTPUT" || { echo "cannot write $1 to GITHUB_OUTPUT" >&2; exit 1; }; }

if [ "${EVENT:-}" = "workflow_dispatch" ]; then
  out "ok=true"
  exit 0
fi

# filter=all lists the aggregate job of every attempt; a "re-run failed jobs" attempt shows it as skipped, so the
# newest attempt that really ran it decides (a later failed aggregate supersedes an earlier success)
jobs_url="repos/$GITHUB_REPOSITORY/actions/runs/$TRIGGER_RUN_ID/jobs?filter=all&per_page=100"
if ! lines=$(gh api --paginate "$jobs_url" --jq '.jobs[] | select(.name == "aggregate") | "\(.run_attempt) \(.conclusion) \(.completed_at)"'); then
  echo "cannot list the jobs of data run $TRIGGER_RUN_ID" >&2
  exit 1
fi
last=$(sort -n <<< "$lines" | awk '$2 != "skipped" && $2 != "null" && $2 != ""' | tail -n 1)
read -r _ c finished <<< "$last"
if [ "${c:-}" != success ]; then
  echo "data run $TRIGGER_RUN_ID: aggregate is '${c:-none}', not success: nothing to archive this week" >&2
  exit 1
fi

# an empty date would silently mean "today" to GNU date
if [ -z "${finished:-}" ] || [ "$finished" = null ] || ! week=$(date -u -d "$finished" +%G-%V); then
  echo "cannot read when aggregate of run $TRIGGER_RUN_ID finished" >&2
  exit 1
fi

tag="predictions-$week"
if rel=$(gh release view "$tag" -R "$GITHUB_REPOSITORY" --json isDraft,assets \
         --jq 'if .isDraft then "DRAFT" else .assets[].name end' 2>&1); then
  missing=""
  for a in "manifest_$week.json" "predictions_$week.parquet" "inputs_$week.zip"; do
    grep -Fxq -- "$a" <<< "$rel" || missing="$missing $a"
  done
  if [ -n "$missing" ] || grep -qx DRAFT <<< "$rel"; then
    echo "$tag exists but is incomplete (draft or missing:$missing): fix it by hand, never overwrite (B4)" >&2
    exit 1
  fi
  echo "$tag already released; this re-run archives nothing (immutable release)"
  out "ok=false"
  exit 0
fi
# only gh's exact "release not found" means not archived yet; a missing repo or any other error must not pass
if ! grep -qx "release not found" <<< "$rel"; then
  echo "cannot tell whether $tag exists: $rel" >&2
  exit 1
fi
out "ok=true"
