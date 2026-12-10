"""Silence check of FinTwin's weekly pipeline, run weekly from the maintainer's PC (scheduled task, 0 EUR).

It sees what the repo-side watchdog cannot see about itself: Actions or a schedule disabled, no data run, no new
archive release, and an archive tip that went backwards or whose manifest hash changed (deleted tail, rewritten
history). The tip check is the same function CI uses: check_tip in engine/scripts/verify_archive.py.

  python tools/silence_check.py               # check, append one row to the PC log, alert / clear the alert
  python tools/silence_check.py --self-test   # fixtures only, no network

State lives on the PC, never in a checkout: %LOCALAPPDATA%/fintwin-perf/silence_log.jsonl, one row per run; it also
holds the trusted checkpoints (newest week, manifest sha256) and the threshold seeded once from run history.
Alert: an open GitHub issue labelled `silence` (closed again when healthy), an errand on the owner's console when
its filter accepts it, and the marker silence_ok.marker that exists only while healthy (the errand's check).
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = "SpiliosDimakopoulos/fintwin"
HOME = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "fintwin-perf"
LOG = HOME / "silence_log.jsonl"
MARKER = HOME / "silence_ok.marker"
ERRAND = Path("C:/Users/USER/claude_shared/errand.py")
ARMED_FROM = "2026-12-15"  # first Tuesday after the W51 archive: the declared W47-W49 gap never fires on day 1
MIN_DAYS, GAP_FACTOR, CAP_DAYS = 8.0, 1.25, 10.0
# What must keep happening. A new thing to watch = one row here + one fixture in self_test().
TARGETS = [
    {"name": "data.yml scheduled run", "kind": "run", "workflow": "data.yml"},
    {"name": "predictions-* release", "kind": "release", "prefix": "predictions-"},
]
MUST_BE_ENABLED = ("data.yml", "predictions-archive.yml", "watchdog.yml")


def _verify_archive():
    here = Path(__file__).resolve().parent
    for p in (here.parent / "engine" / "scripts" / "verify_archive.py", here / "verify_archive.py"):
        if p.exists():
            spec = importlib.util.spec_from_file_location("verify_archive", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m
    raise SystemExit("verify_archive.py not found next to this script or in engine/scripts")


va = _verify_archive()


def _t(s: str) -> dt.datetime:
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


# ---------- pure logic ----------


def seed_threshold(times: list[str]) -> float:
    """Days of silence that count as stale: max(8, 1.25 x longest gap between scheduled runs), capped at 10."""
    ts = sorted(_t(x) for x in times)
    longest = max(((b - a).total_seconds() / 86400 for a, b in zip(ts, ts[1:])), default=0.0)
    return round(min(CAP_DAYS, max(MIN_DAYS, GAP_FACTOR * longest)), 2)


def evaluate(now: dt.datetime, newest: dict, disabled: list[str], threshold: float, armed_from: str,
             tip_problems: list[str]) -> dict:  # fmt: skip
    """newest: target name -> newest ISO time (or None). Tip problems always count; staleness only once armed."""
    ages = {k: (round((now - _t(v)).total_seconds() / 86400, 2) if v else None) for k, v in newest.items()}
    problems = list(tip_problems) + [f"{w} is disabled" for w in disabled]
    armed = now.date().isoformat() >= armed_from
    stale = [f"{k}: nothing for {'ever' if a is None else f'{a} days'} (limit {threshold})"
             for k, a in ages.items() if a is None or a > threshold]  # fmt: skip
    if armed:
        problems += stale
    outcome = "alert" if problems else ("not-armed" if stale else "ok")
    return {"ages_days": ages, "problems": problems, "outcome": outcome}


# ---------- thin I/O ----------


def gh(*args: str) -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True, creationflags=flags).stdout


def read_log() -> list[dict]:
    return [json.loads(x) for x in LOG.read_text(encoding="utf-8").splitlines() if x.strip()] if LOG.exists() else []


def alert(problems: list[str]) -> None:
    title = "Silence: the weekly FinTwin pipeline has gone quiet"
    body = "Ο εβδομαδιαίος έλεγχος σιωπής (PC) βρήκε:\n" + "\n".join(f"- {p}" for p in problems)
    subprocess.run(["gh", "label", "create", "silence", "--color", "B60205", "-R", REPO], capture_output=True)
    open_ = json.loads(gh("issue", "list", "-R", REPO, "-l", "silence", "-s", "open", "--json", "number"))
    if open_:
        gh("issue", "comment", str(open_[0]["number"]), "-R", REPO, "-b", body)
    else:
        gh("issue", "create", "-R", REPO, "-l", "silence", "-t", title, "-b", body)
    if ERRAND.exists():  # exit 2 = the console's filter refused it; the issue stands either way
        text = (
            "[ΓΙΑ ΣΕΝΑ] Το εβδομαδιαίο FinTwin σταμάτησε: δες τι λέει το θέμα silence στο GitHub\n"
            "Γιατί: FinTwin, εβδομαδιαίες προβλέψεις B4: " + "; ".join(problems) + "\n"
            "Αν δεν γίνει: χάνονται εβδομάδες του αρχείου B4 που δεν ξαναγίνονται.\n"
            "Πού: περιηγητής\n1. Άνοιξε https://github.com/" + REPO + "/issues?q=label%3Asilence+is%3Aopen\n"
            f"Έλεγχος: Test-Path {MARKER.as_posix()}\nΚλειδί: fintwin-silence\n[/ΓΙΑ ΣΕΝΑ]"
        )
        subprocess.run([sys.executable, str(ERRAND), "add", "--text", text], capture_output=True)


def clear() -> None:
    for i in json.loads(gh("issue", "list", "-R", REPO, "-l", "silence", "-s", "open", "--json", "number")):
        gh("issue", "close", str(i["number"]), "-R", REPO, "-c", "Ο έλεγχος σιωπής βρίσκει πάλι κίνηση: κλείνει μόνο του.")


def run(armed_from: str) -> int:
    now = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    log = read_log()
    runs = json.loads(gh("run", "list", "-R", REPO, "-w", "data.yml", "-e", "schedule", "-L", "20", "--json", "createdAt"))
    threshold = next((r["threshold_days"] for r in log if r.get("threshold_days")), None) or seed_threshold(
        [r["createdAt"] for r in runs]
    )
    rels = json.loads(gh("release", "list", "-R", REPO, "-L", "100", "--json", "tagName,publishedAt"))
    newest = {
        "data.yml scheduled run": max((r["createdAt"] for r in runs), default=None),
        "predictions-* release": max(
            (r["publishedAt"] for r in rels if r["tagName"].startswith("predictions-") and r.get("publishedAt")),
            default=None,
        ),
    }
    wfs = json.loads(gh("workflow", "list", "-R", REPO, "--all", "--json", "path,state"))
    disabled = [w["path"].rsplit("/", 1)[-1] for w in wfs
                if w["path"].rsplit("/", 1)[-1] in MUST_BE_ENABLED and w["state"] != "active"]  # fmt: skip
    paths = va.download_manifests(Path(tempfile.mkdtemp(prefix="b4-silence-")), REPO)
    last_ck = next((r["tip"] for r in reversed(log) if r.get("tip")), None)
    # the new tip is trusted only if the whole chain verifies and still holds the old checkpoint
    tip_problems = va.check(paths)["problems"] + (va.check_tip(paths, *last_ck) if last_ck else [])
    hashes = {json.loads(p.read_text(encoding="utf-8"))["week"]: va.ap.sha256_file(p) for p in paths}
    tip = [max(hashes), hashes[max(hashes)]] if hashes else None
    r = evaluate(now, newest, disabled, threshold, armed_from, tip_problems)
    row = {"date": now.strftime("%Y-%m-%dT%H:%M:%SZ"), **r, "disabled": disabled, "threshold_days": threshold,
           "tip": tip if not tip_problems else last_ck}  # fmt: skip
    HOME.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    if r["outcome"] == "alert":
        MARKER.unlink(missing_ok=True)
        alert(r["problems"])
    else:
        MARKER.write_text(row["date"] + "\n", encoding="utf-8")
        clear()
    print(json.dumps(row, ensure_ascii=False))
    return 0


def self_test() -> int:
    now = dt.datetime(2026, 12, 22, 9)
    fresh = {"data.yml scheduled run": "2026-12-21T06:05:00Z", "predictions-* release": "2026-12-21T06:50:00Z"}
    old = {"data.yml scheduled run": "2026-12-07T06:05:00Z", "predictions-* release": "2026-12-08T23:10:00Z"}
    assert evaluate(now, fresh, [], 8.75, ARMED_FROM, [])["outcome"] == "ok", "healthy"
    r = evaluate(now, old, [], 8.75, ARMED_FROM, [])
    assert r["outcome"] == "alert" and len(r["problems"]) == 2, "stale"
    assert evaluate(now, {**fresh, "predictions-* release": None}, [], 8.75, ARMED_FROM, [])["outcome"] == "alert"
    assert evaluate(now, fresh, ["data.yml"], 8.75, ARMED_FROM, [])["problems"] == ["data.yml is disabled"], "disabled"
    assert evaluate(now, old, [], 8.75, "2026-12-29", [])["outcome"] == "not-armed", "not-yet-armed"
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        prev = None
        for w in ("2026-46", "2026-50", "2026-51"):
            m = {"week": w, "prev_week": prev and prev[0], "prev_sha256": prev and va.ap.sha256_file(prev[1])}
            p = d / f"manifest_{w}.json"
            p.write_bytes((json.dumps(m, indent=2, sort_keys=True) + "\n").encode())
            prev = (w, p)
        paths = sorted(d.glob("manifest_*.json"))
        h51 = va.ap.sha256_file(paths[-1])
        assert va.check_tip(paths, "2026-51", h51) == [], "tip ok"
        regressed = va.check_tip(paths[:2], "2026-51", h51)
        assert regressed and "regressed" in regressed[0], "tip-regressed"
        changed = va.check_tip(paths, "2026-50", "0" * 64)
        assert changed and "hash changed" in changed[0], "tip-hash-changed"
        assert evaluate(now, fresh, [], 8.75, "2027-01-01", regressed)["outcome"] == "alert", "tip alerts even unarmed"
    weekly = [f"2026-11-{d:02d}T06:05:00Z" for d in (2, 9, 16, 23, 30)]
    assert seed_threshold(weekly) == 8.75, "seeded from a weekly history"
    assert seed_threshold(["2026-11-02T06:00:00Z", "2026-11-09T18:00:00Z"]) == 9.38, "a long healthy gap raises it"
    assert seed_threshold(["2026-11-02T06:00:00Z", "2026-11-14T06:00:00Z"]) == CAP_DAYS, "the cap holds"
    assert seed_threshold([]) == MIN_DAYS, "no history: the floor"
    print("silence_check self-test: 14 checks ok")
    return 0


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--self-test", action="store_true")
    a.add_argument("--armed-from", default=ARMED_FROM)
    args = a.parse_args()
    if args.self_test:
        sys.exit(self_test())
    try:
        sys.exit(run(args.armed_from))
    except Exception as e:  # a failed check is not a healthy week: drop the marker, log it, try the local errand
        MARKER.unlink(missing_ok=True)
        HOME.mkdir(parents=True, exist_ok=True)
        now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"date": now, "outcome": "error", "error": repr(e)[:300]}) + "\n")
        try:
            alert([f"the silence check itself failed: {e!r}"[:200]])
        except Exception:
            pass
        sys.exit(1)
