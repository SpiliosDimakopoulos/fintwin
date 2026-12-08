#!/usr/bin/env bash
# Behaviour test of archive_gate.sh, no network: a stub `gh` first on PATH answers from FAKE_AGG (aggregate
# conclusions, one per attempt, comma-separated), FAKE_STARTED (run_started_at) and FAKE_REL
# (1 = the release exists, 0 = not found, anything else = an API error).
set -u
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin"
cat > "$tmp/bin/gh" <<'STUB'
#!/usr/bin/env bash
case "$1 $2" in
  "api "*"/jobs?filter=all&per_page=100") [ -n "${FAKE_AGG:-}" ] && tr ',' '\n' <<< "$FAKE_AGG" ;;
  "api "*) [ -n "${FAKE_STARTED:-}" ] && echo "$FAKE_STARTED" ;;
  "release view")
    case "${FAKE_REL:-0}" in
      1) exit 0 ;;
      0) echo "release not found" >&2; exit 1 ;;
      *) echo "HTTP 403: Resource not accessible by integration" >&2; exit 1 ;;
    esac ;;
  *) exit 2 ;;
esac
STUB
chmod +x "$tmp/bin/gh"

pass=0
check() {  # name, expected exit, expected ok ("" = no ok line), env assignments...
  local name=$1 want_rc=$2 want_ok=$3; shift 3
  local out="$tmp/out" rc ok
  : > "$out"
  env PATH="$tmp/bin:$PATH" GITHUB_OUTPUT="$out" GITHUB_REPOSITORY=o/r TRIGGER_RUN_ID=42 \
      EVENT=workflow_run FAKE_STARTED=2026-12-14T06:00:00Z "$@" bash "$here/archive_gate.sh" >/dev/null 2>&1
  rc=$?
  ok=$(sed -n 's/^ok=//p' "$out")
  if [ "$rc" = "$want_rc" ] && [ "$ok" = "$want_ok" ]; then
    pass=$((pass + 1))
  else
    echo "FAIL $name: exit $rc (want $want_rc), ok='$ok' (want '$want_ok')"
  fi
}

check dispatch          0 true  EVENT=workflow_dispatch
check success-new       0 true  FAKE_AGG=success FAKE_REL=0
check success-released  0 false FAKE_AGG=success FAKE_REL=1
check failure           1 ""    FAKE_AGG=failure
check cancelled         1 ""    FAKE_AGG=cancelled
check empty-skipped     1 ""    FAKE_AGG=
check rerun-attempt     0 true  FAKE_AGG=success,skipped FAKE_REL=0
check no-start-date     1 ""    FAKE_AGG=success FAKE_STARTED= FAKE_REL=0
check release-api-error 1 ""    FAKE_AGG=success FAKE_REL=x

# the week label must match archive_predictions.py (ISO year-week of the build date)
[ "$(date -u -d 2026-12-14T06:00:00Z +%G-%V)" = "2026-51" ] || { echo "FAIL week label"; exit 1; }

echo "archive_gate: $pass/9 ok"
[ "$pass" = 9 ]
