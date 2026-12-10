"""Watchdog of the weekly pipeline (data -> predictions-archive): alert, one retry, early warning, self-recovery.

Run by .github/workflows/watchdog.yml (free on GitHub Actions; needs only issues:write and actions:write):
  python scripts/watchdog.py event       # after every data / predictions-archive run (workflow_run)
  python scripts/watchdog.py cron        # Tuesdays: freshness of the archive, chain check, archive catch-up
  python scripts/watchdog.py fixture     # proof that alerting works: opens and closes one test issue

Decisions are pure functions over plain data (tested in tests/test_watchdog.py, no network); `gh` I/O is at the end.
Memory = the body of ONE issue labelled `ops-ledger`: one JSON line per completed run. Rules that use it:
at most one automatic re-run per ISO week, and none when the failure has the same signature as the previous
recorded failure (the re-run did not cure it last time) - then it escalates at once.
Learning: every failure is classified by INCIDENT_CLASSES (signature -> class -> action). From the ledger, each class's
automatic re-runs are graded by what happened next (did the re-run attempt go green?). A class whose re-runs fixed
less than half of >= 3 attempts is demoted to alert-only; one that fixed >= 80% is trusted with one extra re-run.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
from typing import Any

WATCHED = ("data", "predictions-archive")  # add a workflow here and in watchdog.yml's workflow_run list
RETRYABLE = ("data",)  # a skipped archive re-skips; it heals when data goes green (cron catch-up below)
TIMEOUT_WARN_MIN = 63.0  # 70% of the 90-minute job limits of data.yml
STALE_DAYS = 8
LEDGER_TITLE = "FinTwin ops ledger (watchdog memory, do not edit by hand)"
LEDGER_KEEP = 200
FENCE = "```"

# The failure memory: first matching row wins, matched against "<signature> <conclusion>" (lower case, numbers as <n>).
# A new kind of incident = ONE row here + ONE case in tests/test_watchdog.py::CLASS_CASES. Actions: rerun | alert-only.
INCIDENT_CLASSES: list[tuple[str, str, str, int]] = [
    # name                     signature regex                                        action        max auto re-runs
    ("startup-failure", r"startup_failure", "alert-only", 0),  # the workflow file itself is broken
    ("dispatch-failed", r"^watchdog/dispatch", "alert-only", 0),  # the watchdog's own recovery was refused
    ("ots-timeout", r"^predictions-archive/release/anchor", "alert-only", 0),  # the release still publishes
    ("gate-incomplete-release", r"^predictions-archive/gate/", "alert-only", 0),  # gate red with green data
    ("cancelled-at-timeout", r"/(cancelled|timed_out)\b", "rerun", 1),  # 11-02, 11-09: a job hit its time limit
    ("sec-throttle", r"\bsec\b|edgar|throttl|rate.?limit|<n> too many", "rerun", 1),
    ("data-job-failure", r"^data/", "rerun", 1),  # any other data break: one re-run, then escalate
]
UNKNOWN_CLASS = ("unknown", "", "alert-only", 0)
LEARN_MIN, DEMOTE_BELOW, TRUST_FROM = 3, 0.5, 0.8


# ---------- pure decisions ----------


def iso_week(ts: str) -> str:
    y, w, _ = dt.date.fromisoformat(ts[:10]).isocalendar()
    return f"{y}-{w:02d}"


def minutes(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    f = "%Y-%m-%dT%H:%M:%SZ"
    return round((dt.datetime.strptime(b, f) - dt.datetime.strptime(a, f)).total_seconds() / 60, 1)


def normalise(text: str) -> str:
    """Signature text without run-specific numbers, hashes and paths, so the same break matches across weeks."""
    t = re.sub(r"[0-9a-f]{7,40}", "<h>", text.lower())
    t = re.sub(r"\d+(\.\d+)?", "<n>", t)
    return re.sub(r"\s+", " ", t).strip()[:160]


def make_row(workflow: str, run: dict, jobs: list[dict]) -> dict:
    """One ledger row from the workflow_run payload and its jobs (`gh run view --json jobs`)."""
    durations = [(minutes(j.get("startedAt"), j.get("completedAt")), j.get("name", "?")) for j in jobs]
    slow_min, slow_job = max(durations, default=(0.0, ""))
    bad = next((j for j in jobs if j.get("conclusion") in ("failure", "cancelled", "timed_out")), None)
    sig = ""
    if bad:
        step = next(
            (s.get("name", "?") for s in bad.get("steps", []) if s.get("conclusion") in ("failure", "cancelled")), ""
        )
        sig = normalise(f"{workflow}/{bad.get('name', '?')}/{step}/{bad.get('conclusion')}")
    return {
        "week": iso_week(run["created_at"]),
        "workflow": workflow,
        "run_id": run["id"],
        "attempt": run.get("run_attempt", 1),
        "event": run.get("event", ""),
        "conclusion": run.get("conclusion") or "unknown",
        "signature": sig,
        "slowest_job": slow_job,
        "duration_min": slow_min,
        "retried": False,
    }


def classify(row: dict) -> tuple[str, str, str, int]:
    text = f"{row.get('signature', '')} {row.get('conclusion', '')}"
    return next((c for c in INCIDENT_CLASSES if re.search(c[1], text)), UNKNOWN_CLASS)


def outcome(rows: list[dict], name: str) -> tuple[int, int]:
    """(automatic re-runs of this class, how many of them went green): the re-run is the next ledger row of the
    same workflow and run id. A re-run with no row yet is not counted."""
    attempts = fixed = 0
    for i, r in enumerate(rows):
        if not r.get("retried") or classify(r)[0] != name:
            continue
        nxt = next((x for x in rows[i + 1 :] if x["workflow"] == r["workflow"] and x["run_id"] == r["run_id"]), None)
        if nxt is not None:
            attempts += 1
            fixed += nxt["conclusion"] == "success"
    return attempts, fixed


def upstream_only(row: dict, rows: list[dict] = ()) -> bool:  # type: ignore[assignment]
    """A skipped archive, or the archive's gate red while the newest data run's aggregate side failed (confirmed from
    the ledger, never assumed from the step name): the data row carries the alert. A gate failure after green data
    (API error, incomplete release) is a real archive failure."""
    if row["workflow"] == "predictions-archive" and row["conclusion"] == "skipped":
        return True
    if row["signature"].startswith("predictions-archive/gate/"):
        data = [r for r in rows if r["workflow"] == "data"]
        return bool(data) and data[-1]["conclusion"] != "success" and not re.match(r"data/(parity|deploy)/", data[-1]["signature"])
    return False


def failed(row: dict, rows: list[dict] = ()) -> bool:  # type: ignore[assignment]
    return row["conclusion"] != "success" and not upstream_only(row, rows)


def decide(rows: list[dict], row: dict) -> dict:
    """Returns {alert, retry, escalate, heal, reason}: dedupe, green/heal, upstream, then the incident class's action,
    graded by its own past outcomes (demoted or trusted), then the one-re-run-per-week rule."""
    no = {"alert": False, "retry": False, "escalate": False, "heal": False}
    key = (row["workflow"], row["run_id"], row.get("attempt", 1))
    if any((r["workflow"], r["run_id"], r.get("attempt", 1)) == key for r in rows):
        return {**no, "reason": "duplicate event (this attempt is already in the ledger)"}
    ok = row["conclusion"] == "success"
    same_week = [r for r in rows if r["workflow"] == row["workflow"] and r["week"] == row["week"]]
    failed_before = any(failed(r, rows) for r in same_week)
    if ok:
        return {**no, "heal": failed_before, "reason": "green"}
    if upstream_only(row, rows):
        return {**no, "reason": "skipped (upstream failed)"}
    name, _, action, max_retries = classify(row)
    tries, fixed = outcome(rows, name)
    trusted = tries >= LEARN_MIN and fixed / tries >= TRUST_FROM
    demoted = action == "rerun" and tries >= LEARN_MIN and fixed / tries < DEMOTE_BELOW
    prev_fail = next((r for r in reversed(rows) if r["workflow"] == row["workflow"] and failed(r, rows)), None)
    repeat = bool(prev_fail and row["signature"] and prev_fail["signature"] == row["signature"])
    retried = sum(1 for r in same_week if r.get("retried"))
    esc = {"alert": True, "retry": False, "escalate": True, "heal": False}
    if repeat and not (trusted and retried == 0):
        return {**esc, "reason": "same failure as last time"}
    if retried and retried >= max_retries + trusted:
        return {**esc, "reason": "already re-run this week"}
    if row["workflow"] not in RETRYABLE:
        return {**esc, "escalate": False, "reason": "not retryable"}
    if demoted:
        return {**esc, "escalate": False, "reason": f"class {name}: automatic re-run fixed only {fixed}/{tries}, now alert-only"}
    if action != "rerun":
        return {**esc, "escalate": False, "reason": f"class {name}: alert-only"}
    return {"alert": True, "retry": True, "escalate": False, "heal": False, "reason": "new failure: one re-run"}


def retry_outcome(d: dict, row: dict, rc: int) -> dict:
    """Record what the re-run command really did: a refused re-run is not a retry and must reach the owner."""
    row["retried"] = d["retry"] and rc == 0
    if d["retry"] and rc != 0:
        return {**d, "retry": False, "escalate": True, "reason": f"automatic re-run refused (gh exit {rc})"}
    return d


def timeout_risk(rows: list[dict]) -> str | None:
    """Early warning before a job hits its limit: the slowest data job above 63 min in the last 2 runs, or a timeout."""
    data = [r for r in rows if r["workflow"] == "data"]
    if data and data[-1]["conclusion"] in ("cancelled", "timed_out") and data[-1]["duration_min"] >= 85:
        return f"{data[-1]['slowest_job']} stopped at {data[-1]['duration_min']} min (90-min limit)"
    last2 = data[-2:]
    if len(last2) == 2 and all(r["duration_min"] > TIMEOUT_WARN_MIN for r in last2):
        return f"slowest job above {TIMEOUT_WARN_MIN:.0f} min twice: {[r['duration_min'] for r in last2]}"
    return None


def failure_title(row: dict) -> str:
    return f"Weekly {row['workflow']} failed, week {row['week']}"


def failure_body(row: dict, d: dict, new_signature: bool, rows: list[dict] = ()) -> str:  # type: ignore[assignment]
    action = {
        True: "Έγινε μία αυτόματη επανάληψη· αν ξαναποτύχει, το θέμα μένει ανοιχτό.",
        False: "Καμία αυτόματη επανάληψη: " + d["reason"] + ".",
    }[d["retry"]]
    lines = [
        f"**Το εβδομαδιαίο `{row['workflow']}` απέτυχε** (εβδομάδα {row['week']}, run {row['run_id']}, "
        f"προσπάθεια {row['attempt']}).",
        "",
        f"- Υπογραφή: `{row['signature'] or row['conclusion']}`",
        "- Κατηγορία: `{}` (οι αυτόματες επαναλήψεις της διόρθωσαν {} από {})".format(
            classify(row)[0], *reversed(outcome(list(rows), classify(row)[0]))
        ),
        f"- Πιο αργή δουλειά: {row['slowest_job']} {row['duration_min']} λεπτά",
        f"- {action}",
        f"- Run: https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'SpiliosDimakopoulos/fintwin')}"
        f"/actions/runs/{row['run_id']}",
    ]
    if new_signature:
        lines.append(
            "- [ ] Νέα κατηγορία βλάβης: πρόσθεσε ένα contract test γι' αυτήν (όπως tests/test_golden_keys.py)"
            + (" και μία γραμμή στο INCIDENT_CLASSES του watchdog.py." if classify(row)[0] == "unknown" else ".")
        )
    return "\n".join(lines)


def new_signature(rows: list[dict], row: dict) -> bool:
    return bool(row["signature"]) and all(r["signature"] != row["signature"] for r in rows)


def parse_ledger(body: str) -> list[dict]:
    m = re.search(FENCE + r"jsonl\n(.*?)" + FENCE, body or "", re.S)
    return [json.loads(x) for x in m.group(1).splitlines() if x.strip()] if m else []


def render_ledger(rows: list[dict]) -> str:
    rows = rows[-LEDGER_KEEP:]
    head = (
        "Μνήμη του watchdog: μία γραμμή ανά εβδομαδιαίο run (data, predictions-archive). "
        "Τη διαβάζουν το watchdog και το master_report.py."
    )
    return (
        head + "\n\n" + FENCE + "jsonl\n" + "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows) + FENCE + "\n"
    )


def freshness(now: dt.datetime, releases: list[dict], chain_ok: bool, data_runs: list[dict]) -> dict:
    """Cron check. releases: predictions-* [{tagName, publishedAt}]; data_runs: newest first [{conclusion, createdAt}]."""
    pub = sorted((r["publishedAt"] for r in releases if r.get("publishedAt")), reverse=True)
    age_td = (now - dt.datetime.strptime(pub[0], "%Y-%m-%dT%H:%M:%SZ")) if pub else None
    age = age_td.days if age_td is not None else None
    problems = []
    if age_td is None or age_td > dt.timedelta(days=STALE_DAYS):
        problems.append(f"κανένα predictions-* release εδώ και {age if age is not None else '∞'} ημέρες")
    if not chain_ok:
        problems.append("η αλυσίδα hash του αρχείου δεν επαληθεύεται (verify_archive.py)")
    last = data_runs[0] if data_runs else None
    if last is None or last.get("conclusion") != "success":
        problems.append("το τελευταίο data run δεν είναι πράσινο")
    if data_runs and now - dt.datetime.strptime(data_runs[0]["createdAt"], "%Y-%m-%dT%H:%M:%SZ") > dt.timedelta(days=STALE_DAYS):
        problems.append("κανένα data run εδώ και πάνω από 8 ημέρες (μήπως απενεργοποιήθηκε το schedule;)")
    week = iso_week(last["createdAt"]) if last else ""
    tags = {r["tagName"] for r in releases}
    # never catch up onto a chain that does not verify; the dispatch is bound to this exact data run
    catch_up = bool(chain_ok and last and last.get("conclusion") == "success" and f"predictions-{week}" not in tags)
    out = {"problems": problems, "catch_up_week": week if catch_up else None, "age_days": age}
    if catch_up:
        out["catch_up_run_id"] = last.get("databaseId")
    return out


# ---------- thin gh I/O ----------


def gh(*args: str, check: bool = True) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=check).stdout


def gh_rc(*args: str) -> int:
    return subprocess.run(["gh", *args], check=False).returncode


def repo() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "SpiliosDimakopoulos/fintwin")


def ensure_labels() -> None:
    for name, color in (("weekly-failure", "d73a4a"), ("ops-ledger", "c5def5")):
        gh("label", "create", name, "--color", color, "-R", repo(), check=False)


def ledger_issue() -> tuple[str, list[dict]]:
    found = json.loads(gh("issue", "list", "-R", repo(), "-l", "ops-ledger", "-s", "open", "--json", "number,body"))
    if found:
        return str(found[0]["number"]), parse_ledger(found[0]["body"])
    url = gh("issue", "create", "-R", repo(), "-t", LEDGER_TITLE, "-l", "ops-ledger", "-b", render_ledger([])).strip()
    return url.rsplit("/", 1)[-1], []


def open_issue(title: str) -> str | None:
    found = json.loads(
        gh("issue", "list", "-R", repo(), "-l", "weekly-failure", "-s", "open", "-L", "500", "--json", "number,title")
    )
    return next((str(i["number"]) for i in found if i["title"] == title), None)


def alert(title: str, body: str) -> str:
    num = open_issue(title)
    if num:
        gh("issue", "comment", num, "-R", repo(), "-b", body)
        return num
    return (
        gh("issue", "create", "-R", repo(), "-t", title, "-l", "weekly-failure", "-b", body).strip().rsplit("/", 1)[-1]
    )


def heal(workflow: str, week: str, run_id: Any) -> None:
    num = open_issue(f"Weekly {workflow} failed, week {week}")
    if num:
        gh("issue", "close", num, "-R", repo(), "-c", f"Θεραπεύτηκε μόνο του: run {run_id} πράσινο.")


def on_event() -> int:
    run = json.loads(os.environ["WORKFLOW_RUN"])
    workflow = run["name"]
    if run.get("head_branch") not in (None, "main"):  # a branch dry run is not the production pipeline
        print(json.dumps({"ignored": f"run {run['id']} on branch {run.get('head_branch')}"}))
        return 0
    attempt = str(run.get("run_attempt", 1))  # this event's attempt, not a newer one's jobs
    jobs = json.loads(gh("run", "view", str(run["id"]), "--attempt", attempt, "-R", repo(), "--json", "jobs"))["jobs"]
    row = make_row(workflow, run, jobs)
    ensure_labels()
    num, rows = ledger_issue()
    d = decide(rows, row)
    if d["reason"].startswith("duplicate"):
        print(json.dumps({"row": row, "decision": d}))
        return 0
    if row["conclusion"] != "success":
        row["incident"] = classify(row)[0]
    rc = gh_rc("run", "rerun", str(row["run_id"]), "--failed", "-R", repo()) if d["retry"] else 0
    d = retry_outcome(d, row, rc)
    if d["alert"]:
        alert(failure_title(row), failure_body(row, d, new_signature(rows, row), rows))
    if d["heal"]:
        heal(workflow, row["week"], row["run_id"])
    risk = timeout_risk([*rows, row])
    if risk:
        alert(f"Timeout risk in weekly data, week {row['week']}", f"Προειδοποίηση πριν κοπεί μια εβδομάδα: {risk}.")
    gh("issue", "edit", num, "-R", repo(), "-b", render_ledger([*rows, row]))
    print(json.dumps({"row": row, "decision": d, "timeout_risk": risk}))
    return 0


def on_cron() -> int:
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    releases = json.loads(gh("release", "list", "-R", repo(), "-L", "100", "--json", "tagName,publishedAt"))
    releases = [r for r in releases if r["tagName"].startswith("predictions-")]
    runs = json.loads(
        gh("run", "list", "-R", repo(), "-w", "data.yml", "-b", "main", "-L", "5", "--json", "conclusion,createdAt,databaseId")
    )
    chain_ok = subprocess.run([sys.executable, "scripts/verify_archive.py", "--releases"], check=False).returncode == 0
    f = freshness(now, releases, chain_ok, runs)
    ensure_labels()
    if f["catch_up_week"]:
        # self-recovery: the data run is green but this week has no archive (workflow_run chaining missed it)
        rc = gh_rc(
            "workflow", "run", "predictions-archive.yml", "-R", repo(), "-f", f"data_run_id={f['catch_up_run_id']}"
        )  # fmt: skip
        if rc:
            f["problems"].append(f"η αυτόματη ανάκτηση (dispatch του αρχείου) απορρίφθηκε (gh exit {rc})")
    if f["problems"]:
        title = f"Weekly pipeline stale, week {iso_week(now.isoformat())}"
        alert(title, "Ο εβδομαδιαίος έλεγχος βρήκε:\n" + "\n".join(f"- {p}" for p in f["problems"]))
    print(json.dumps(f))
    return 0


def on_fixture() -> int:
    ensure_labels()
    num = gh(
        "issue", "create", "-R", repo(), "-l", "weekly-failure", "-t", "[test] watchdog alert works",
        "-b", "Δοκιμαστική ειδοποίηση του watchdog (fixture, όχι πραγματική βλάβη). Κλείνει μόνη της.",
    ).strip().rsplit("/", 1)[-1]  # fmt: skip
    gh("issue", "close", num, "-R", repo(), "-c", "Η δοκιμή πέτυχε: οι ειδοποιήσεις φτάνουν.")
    print(f"fixture issue {num} opened and closed")
    return 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit({"event": on_event, "cron": on_cron, "fixture": on_fixture}[mode]())
