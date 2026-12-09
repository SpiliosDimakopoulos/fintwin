"""Daily bridge from the weekly pipeline to the owner's master console (run on the PC by a scheduled task).

uv run python scripts/master_report.py --run C:/Users/USER/claude_shared/idea_runs/20261208-063432-comp-project
uv run python scripts/master_report.py --fixture f.json --no-master      # tests: prints only, no network

Reads the watchdog's ledger issue, open `weekly-failure` issues, predictions-* releases, the hash chain and the active
webhooks; prints one Greek line per week (green / failed / late) and a status line. With master on:
  (1) records the measured values into the idea's outcome proof (idea_outcome.py record <run> A<k> <value>) for
      A1 (last data run), A2 (archive this week), A4 (chain), A5 (active hooks) and A8 (green of the last 8 weeks);
  (2) when a failure was escalated (a repeat the re-run did not cure) or the archive is stale, ONE errand: the owner's
      yes to spend tokens on a repair session (errand.py add --text; same title = the same errand, deduped there).
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

_S = Path(__file__).resolve().parent
MASTER = Path("C:/Users/USER/claude_shared")
REPO = "SpiliosDimakopoulos/fintwin"
PROJECT = "D:/Projects/products/comp_project"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, _S / f"{name}.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


wd = _load("watchdog")


# ---------- pure ----------


def week_status(rows: list[dict]) -> dict[str, str]:
    """Last word per ISO week of the scheduled/dispatched data runs: green or failed."""
    out: dict[str, str] = {}
    for r in rows:
        if r["workflow"] == "data" and r["conclusion"] != "skipped":
            out[r["week"]] = "green" if r["conclusion"] == "success" else "failed"
    return dict(sorted(out.items()))


def incidents(rows: list[dict], today: str, days: int = 90) -> dict[str, dict]:
    """Per watchdog incident class over the last `days`: failures seen and how often its automatic re-run fixed it
    (the same grading the watchdog uses to demote or trust a class)."""
    since = wd.iso_week((dt.date.fromisoformat(today) - dt.timedelta(days=days)).isoformat())
    recent = [r for r in rows if r["week"] >= since]
    out: dict[str, dict] = {}
    for r in recent:
        if r["conclusion"] not in ("success", "skipped") and not wd.upstream_only(r, recent):
            name = r.get("incident") or wd.classify(r)[0]
            out.setdefault(name, {"count": 0})["count"] += 1
    for name, v in out.items():
        v["reruns"], v["fixed"] = wd.outcome(recent, name)
    return dict(sorted(out.items()))


def report(state: dict, today: str) -> dict:
    """state: ledger_rows, open_issues [{title}], releases [{tagName, publishedAt}], chain_ok, chain_line, hooks_active."""
    rows = state.get("ledger_rows", [])
    weeks = week_status(rows)
    archived = {r["tagName"].removeprefix("predictions-") for r in state.get("releases", [])}
    late = set(state.get("late_weeks", []))
    lines = []
    for w, s in weeks.items():
        mark = {"green": "πράσινο", "failed": "απέτυχε"}[s]
        arch = "αρχείο ✓" + (" (αργοπορημένο)" if w in late else "") if w in archived else "χωρίς αρχείο"
        lines.append(f"FinTwin εβδομάδα {w}: data {mark}, {arch}, κόστος 0 €")
    inc = incidents(rows, today)
    if inc or state.get("silence_open"):
        parts = [f"{k} {v['count']} (επανάληψη διόρθωσε {v['fixed']}/{v['reruns']})" for k, v in inc.items()]
        lines.append(
            f"FinTwin βλάβες 90 ημερών: {'; '.join(parts) or 'καμία'}; σιωπή: {state.get('silence_open', 0)} ανοιχτά"
        )
    last8 = list(weeks.values())[-8:]
    green8 = sum(s == "green" for s in last8)
    escalated = [
        i
        for i in state.get("open_issues", [])
        if i["title"].startswith(("Weekly data failed", "Weekly pipeline stale"))
    ]
    this_week = wd.iso_week(today)
    values = {
        "A1": "success" if weeks and list(weeks.values())[-1] == "green" else "failure",
        "A2": "success" if this_week in archived or (weeks and list(weeks)[-1] in archived) else "failure",
        "A4": "0" if state.get("chain_ok") else "1",
        "A5": str(state.get("hooks_active")) if state.get("hooks_active") is not None else None,
        "A8": str(green8),
    }
    status = (
        f"FinTwin: {green8}/8 πράσινες εβδομάδες, {state.get('chain_line', '')}, "
        f"{len(state.get('open_issues', []))} ανοιχτά θέματα βλάβης, Zenodo hooks ενεργά: {values['A5']}"
    )
    return {
        "lines": lines,
        "status": status,
        "values": values,
        "errand": bool(escalated),
        "open": escalated,
        "incidents": inc,
    }


def outcome_commands(run: str, values: dict) -> list[list[str]]:
    return [
        [sys.executable, str(MASTER / "idea_outcome.py"), "record", run, k, v]
        for k, v in values.items()
        if v is not None
    ]


def errand_block(open_issues: list[dict], today: str) -> str:
    titles = "; ".join(i["title"] for i in open_issues)
    prompt = (
        f"FinTwin ({PROJECT}): the weekly pipeline has open watchdog issues ({titles}). Read the issue and the "
        "ops-ledger issue on GitHub, find the root cause, fix it on a branch with a contract test, report."
    )
    due = (dt.date.fromisoformat(today) + dt.timedelta(days=5)).isoformat()
    marker = f"C:/Users/USER/AppData/Local/fintwin-perf/repair_{today}.started"
    return f"""[ΓΙΑ ΣΕΝΑ] Πες ναι σε μια συνεδρία επισκευής του εβδομαδιαίου FinTwin (κοστίζει tokens).
Γιατί: το εβδομαδιαίο build του FinTwin (leaderboard και αρχείο προβλέψεων B4) απέτυχε ξανά με την ίδια βλάβη· η αυτόματη επανάληψη δεν τη θεράπευσε.
Αν δεν γίνει: το leaderboard μένει παγωμένο και κάθε εβδομάδα που περνά μένει για πάντα χωρίς αρχείο.
Μέχρι: {due} 09:00 · Χρόνος: 1 λεπτό · Πού: απόφαση
1. Πάτα το κουμπί: ξεκινά μόνη της μια συνεδρία Claude που διορθώνει τη βλάβη σε κλάδο.
   > python C:/Users/USER/claude_shared/relay.py {PROJECT} "{prompt}" --name fintwin-weekly-repair; New-Item -ItemType File -Force {marker}
   Θα δεις: ένα νέο θέμα στην κονσόλα με την αναφορά της επισκευής.
Έλεγχος: Test-Path {marker}
Κλειδί: fintwin-weekly-repair
[/ΓΙΑ ΣΕΝΑ]
"""


# ---------- I/O ----------


def gh_json(*args: str):
    return json.loads(subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout or "null")


def live_state() -> dict:
    va = _load("verify_archive")
    ledger = gh_json("issue", "list", "-R", REPO, "-l", "ops-ledger", "-s", "open", "--json", "body")
    paths = va.download_manifests(Path(tempfile.mkdtemp(prefix="b4-")), REPO)
    chk = va.check(paths) if paths else {"problems": ["no manifests"], "weeks": [], "gaps": [], "late": []}
    hooks = gh_json("api", f"repos/{REPO}/hooks", "--jq", "[.[]|select(.active)]|length")
    return {
        "ledger_rows": wd.parse_ledger(ledger[0]["body"]) if ledger else [],
        "open_issues": gh_json("issue", "list", "-R", REPO, "-l", "weekly-failure", "-s", "open", "--json", "title"),
        "releases": [
            r
            for r in gh_json("release", "list", "-R", REPO, "-L", "100", "--json", "tagName,publishedAt")
            if r["tagName"].startswith("predictions-")
        ],
        "chain_ok": not chk["problems"],
        "chain_line": va.summary(chk).splitlines()[0],
        "late_weeks": chk["late"],
        "hooks_active": hooks,
        "silence_open": len(gh_json("issue", "list", "-R", REPO, "-l", "silence", "-s", "open", "--json", "number")),
    }


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--run", help="idea run folder whose outcome proof receives the values")
    a.add_argument("--fixture", type=Path, help="state JSON instead of GitHub (tests)")
    a.add_argument("--no-master", action="store_true", help="print only: no outcome records, no errand")
    a.add_argument("--today", default=dt.date.today().isoformat())
    args = a.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Greek lines on a Windows console / scheduled-task log
    state = json.loads(args.fixture.read_text(encoding="utf-8")) if args.fixture else live_state()
    r = report(state, args.today)
    print("\n".join([*r["lines"], r["status"]]))
    cmds = outcome_commands(args.run, r["values"]) if args.run else []
    errand = errand_block(r["open"], args.today) if r["errand"] else ""
    if args.no_master:
        for c in cmds:
            print("would run:", " ".join(c[2:]))
        if errand:
            print("would add errand:\n" + errand)
        return 0
    for c in cmds:
        subprocess.run(c, check=False)
    if errand:
        f = Path(tempfile.mkdtemp()) / "errand.md"
        f.write_text(errand, encoding="utf-8")
        subprocess.run(
            [sys.executable, str(MASTER / "errand.py"), "add", "--text", str(f), "--cwd", PROJECT], check=False
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
