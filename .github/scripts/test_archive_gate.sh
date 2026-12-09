#!/usr/bin/env bash
# Behaviour test of archive_gate.sh, no network: a stub `gh` first on PATH answers from FAKE_AGG (aggregate jobs as
# "attempt conclusion completed_at", comma-separated), FAKE_JOBS_ERR (1 = the job listing fails) and FAKE_REL
# (FAKE_REL_WEEK: only that week's release exists; 1 = the release exists with all assets, 2 = exists but misses the parquet, d = draft, 0 = not found,
# r = the repository is not found, anything else = an API error).
set -u
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin"
cat > "$tmp/bin/gh" <<'STUB'
#!/usr/bin/env bash
case "$1 $2" in
  "api --paginate")
    [ "${FAKE_JOBS_ERR:-0}" = 1 ] && { echo "HTTP 502" >&2; exit 1; }
    [ -n "${FAKE_AGG:-}" ] && tr ',' '\n' <<< "$FAKE_AGG"; exit 0 ;;
  "release view")
    w=${3#predictions-}
    [ -n "${FAKE_REL_WEEK:-}" ] && [ "$w" != "$FAKE_REL_WEEK" ] && { echo "release not found" >&2; exit 1; }
    case "${FAKE_REL:-0}" in
      1) printf '%s\n' "manifest_$w.json" "predictions_$w.parquet" "inputs_$w.zip" "manifest_$w.json.ots" ;;
      2) printf '%s\n' "manifest_$w.json" "inputs_$w.zip" ;;
      d) echo DRAFT ;;
      0) echo "release not found" >&2; exit 1 ;;
      r) echo "HTTP 404: Not Found (https://api.github.com/repos/o/r/releases/tags/x)" >&2; exit 1 ;;
      *) echo "HTTP 403: Resource not accessible by integration" >&2; exit 1 ;;
    esac ;;
  *) exit 2 ;;
esac
STUB
chmod +x "$tmp/bin/gh"

pass=0
n=0
check() {  # name, expected exit, expected ok ("" = no ok line), env assignments...
  local name=$1 want_rc=$2 want_ok=$3; shift 3
  local out="$tmp/out" rc ok
  : > "$out"
  n=$((n + 1))
  env PATH="$tmp/bin:$PATH" GITHUB_OUTPUT="$out" GITHUB_REPOSITORY=o/r TRIGGER_RUN_ID=42 \
      EVENT=workflow_run "$@" bash "$here/archive_gate.sh" > "$tmp/log" 2>&1
  rc=$?
  ok=$(sed -n 's/^ok=//p' "$out")
  if [ "$rc" = "$want_rc" ] && [ "$ok" = "$want_ok" ]; then
    pass=$((pass + 1))
  else
    echo "FAIL $name: exit $rc (want $want_rc), ok='$ok' (want '$want_ok'): $(tail -1 "$tmp/log")"
  fi
}

T=2026-12-14T06:40:00Z
check dispatch            0 true  EVENT=workflow_dispatch
check success-new         0 true  "FAKE_AGG=1 success $T" FAKE_REL=0
check success-released    0 false "FAKE_AGG=1 success $T" FAKE_REL=1
check incomplete-release  1 ""    "FAKE_AGG=1 success $T" FAKE_REL=2
check draft-release       1 ""    "FAKE_AGG=1 success $T" FAKE_REL=d
check failure             1 ""    "FAKE_AGG=1 failure $T"
check cancelled           1 ""    "FAKE_AGG=1 cancelled $T"
check empty-skipped       1 ""    FAKE_AGG=
check jobs-api-error      1 ""    FAKE_JOBS_ERR=1
check rerun-attempt       0 true  "FAKE_AGG=1 success $T,2 skipped null" FAKE_REL=0
check superseded-success  1 ""    "FAKE_AGG=1 success $T,2 failure $T" FAKE_REL=0
check no-finish-date      1 ""    "FAKE_AGG=1 success null" FAKE_REL=0
check release-api-error   1 ""    "FAKE_AGG=1 success $T" FAKE_REL=x
check repo-not-found      1 ""    "FAKE_AGG=1 success $T" FAKE_REL=r
check output-unwritable   1 ""    "FAKE_AGG=1 success $T" FAKE_REL=0 GITHUB_OUTPUT=/nonexistent/dir/out

# week binding: a run started Sunday 23:50 whose aggregate (the export, meta.generated) finished Monday 00:20 belongs
# to Monday's week, and the gate must look up THAT release: W51 released -> no-op, even though W50 is not
check sunday-start-monday-export 0 false "FAKE_AGG=1 success 2026-12-14T00:20:00Z" FAKE_REL=1 FAKE_REL_WEEK=2026-51
[ "$(date -u -d 2026-12-14T00:20:00Z +%G-%V)" = "2026-51" ] || { echo "FAIL week label Monday"; exit 1; }
[ "$(date -u -d 2026-12-13T23:50:00Z +%G-%V)" = "2026-50" ] || { echo "FAIL week label Sunday"; exit 1; }

echo "archive_gate: $pass/$n ok"
[ "$pass" = "$n" ]
