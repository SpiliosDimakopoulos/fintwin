"""Watchdog decisions (pure functions, fixtures, no network): alert, one retry, escalation, early warning, freshness."""

import datetime as dt
import importlib.util
from pathlib import Path

_S = Path(__file__).parents[1] / "scripts"
_spec = importlib.util.spec_from_file_location("watchdog", _S / "watchdog.py")
wd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wd)

PARITY_STEP = "Parity check against the fresh goldens"


def run(conclusion="failure", rid=1, attempt=1, created="2026-11-16T14:54:21Z", name="data"):
    return {
        "id": rid,
        "name": name,
        "run_attempt": attempt,
        "event": "schedule",
        "conclusion": conclusion,
        "created_at": created,
    }


def jobs(fail_step=PARITY_STEP, minutes=10, job="aggregate", conclusion="failure"):
    end = (dt.datetime(2026, 11, 16, 15) + dt.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ok = {
        "name": "norms",
        "conclusion": "success",
        "startedAt": "2026-11-16T15:00:00Z",
        "completedAt": "2026-11-16T15:09:00Z",
    }
    bad = {
        "name": job,
        "conclusion": conclusion,
        "startedAt": "2026-11-16T15:00:00Z",
        "completedAt": end,
        "steps": [{"name": "Checkout", "conclusion": "success"}, {"name": fail_step, "conclusion": conclusion}],
    }
    return [ok, bad]


def test_signature_is_stable_across_runs():
    a = wd.make_row("data", run(rid=111), jobs())
    b = wd.make_row("data", run(rid=222, created="2026-11-23T17:28:56Z"), jobs())
    assert a["signature"] == b["signature"] == "data/aggregate/parity check against the fresh goldens/failure"
    assert a["week"] == "2026-47" and b["week"] == "2026-48"


def test_first_failure_alerts_and_retries_once():
    row = wd.make_row("data", run(), jobs())
    d = wd.decide([], row)
    assert d["alert"] and d["retry"] and not d["escalate"]
    assert wd.new_signature([], row)  # the issue carries the "add a contract test" checklist line
    assert "contract test" in wd.failure_body(row, d, True)


def test_second_failure_same_week_no_second_retry():
    first = {**wd.make_row("data", run(), jobs(fail_step="Build shard")), "retried": True}
    again = wd.make_row("data", run(attempt=2), jobs(fail_step="Other step"))
    d = wd.decide([first], again)
    assert d["alert"] and not d["retry"] and d["escalate"]


def test_same_signature_as_previous_failure_escalates_without_retry():
    last_week = wd.make_row("data", run(rid=1), jobs())
    this_week = wd.make_row("data", run(rid=2, created="2026-11-23T17:28:56Z"), jobs())
    d = wd.decide([last_week], this_week)
    assert d == {"alert": True, "retry": False, "escalate": True, "heal": False, "reason": "same failure as last time"}


def test_unseen_signature_retries_and_row_is_appended_to_ledger():
    old = wd.make_row("data", run(rid=1), jobs(fail_step="Build shard"))
    new = wd.make_row("data", run(rid=2, created="2026-11-23T17:28:56Z"), jobs())
    assert wd.decide([old], new)["retry"]
    body = wd.render_ledger([old, new])
    assert wd.parse_ledger(body) == [old, new]
    assert wd.parse_ledger("no ledger here") == []


def test_green_after_failure_heals_and_all_green_is_silent():
    fail = wd.make_row("data", run(), jobs())
    green = wd.make_row("data", run(conclusion="success", attempt=2), jobs(conclusion="success"))
    assert wd.decide([fail], green)["heal"]
    quiet = wd.decide([], green)
    assert not any((quiet["alert"], quiet["retry"], quiet["heal"]))
    assert wd.timeout_risk([green]) is None


def test_skipped_archive_is_not_a_separate_alert_and_archive_is_not_retried():
    skipped = wd.make_row("predictions-archive", run(conclusion="skipped", name="predictions-archive"), [])
    assert not wd.decide([], skipped)["alert"]
    # the archive's gate goes red when the data run's aggregate failed: upstream too, not a 2nd alert or an escalation
    gate = wd.make_row("predictions-archive", run(name="predictions-archive"), jobs(job="gate", fail_step="gate"))
    assert not wd.decide([gate], gate)["alert"] and not wd.failed(gate)
    failed = wd.make_row("predictions-archive", run(name="predictions-archive"), jobs(job="build", fail_step="Archive"))
    d = wd.decide([], failed)
    assert d["alert"] and not d["retry"]


def test_timeout_risk_twice_above_63_and_on_timeout_cancel():
    slow = [
        wd.make_row("data", run(conclusion="success", rid=i), jobs(minutes=65, conclusion="success")) for i in (1, 2)
    ]
    assert "twice" in wd.timeout_risk(slow)
    assert wd.timeout_risk(slow[:1]) is None
    cancel = wd.make_row("data", run(conclusion="cancelled"), jobs(job="norms", minutes=90, conclusion="cancelled"))
    assert "90-min" in wd.timeout_risk([cancel])


def test_freshness_stale_and_catch_up():
    now = dt.datetime(2026, 12, 15, 9)
    rel = [{"tagName": "predictions-2026-46", "publishedAt": "2026-11-15T13:00:00Z"}]
    green = [{"conclusion": "success", "createdAt": "2026-12-14T06:10:00Z"}]
    f = wd.freshness(now, rel, True, green)
    assert f["catch_up_week"] == "2026-51" and any("predictions-*" in p for p in f["problems"])
    fresh = [*rel, {"tagName": "predictions-2026-51", "publishedAt": "2026-12-14T07:00:00Z"}]
    assert wd.freshness(now, fresh, True, green) == {"problems": [], "catch_up_week": None, "age_days": 1}
    red = wd.freshness(now, fresh, False, [{"conclusion": "failure", "createdAt": "2026-12-14T06:10:00Z"}])
    assert len(red["problems"]) == 2 and red["catch_up_week"] is None
