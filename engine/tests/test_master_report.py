"""master_report.py on fixtures (no network, --no-master): Greek week lines, outcome records, one errand only when open."""

import importlib.util
import json
from pathlib import Path

_S = Path(__file__).parents[1] / "scripts"
_spec = importlib.util.spec_from_file_location("master_report", _S / "master_report.py")
mr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mr)

RUN = "C:/Users/USER/claude_shared/idea_runs/20261208-063432-comp-project"


def row(week, conclusion="success", workflow="data"):
    return {"week": week, "workflow": workflow, "conclusion": conclusion, "signature": "", "duration_min": 9.0}


def state(rows, open_issues=(), weeks_archived=(), chain_ok=True, hooks=0):
    return {
        "ledger_rows": rows,
        "open_issues": [{"title": t} for t in open_issues],
        "releases": [{"tagName": f"predictions-{w}", "publishedAt": "2026-12-14T07:00:00Z"} for w in weeks_archived],
        "chain_ok": chain_ok,
        "chain_line": "chain ok 3 weeks; gaps: []; late: []" if chain_ok else "chain BROKEN 3 weeks",
        "late_weeks": [],
        "hooks_active": hooks,
    }


def run_cli(tmp_path, capsys, st, today="2026-12-15"):
    f = tmp_path / "s.json"
    f.write_text(json.dumps(st), encoding="utf-8")
    assert mr.main(["--fixture", str(f), "--no-master", "--run", RUN, "--today", today]) == 0
    return capsys.readouterr().out


def test_open_failure_gives_failed_line_and_one_errand(tmp_path, capsys):
    st = state([row("2026-50", "failure")], open_issues=["Weekly data failed, week 2026-50"])
    out = run_cli(tmp_path, capsys, st)
    assert "FinTwin εβδομάδα 2026-50: data απέτυχε, χωρίς αρχείο, κόστος 0 €" in out
    assert out.count("[ΓΙΑ ΣΕΝΑ]") == 1 and "Έλεγχος: Test-Path C:/Users/USER/AppData/Local/fintwin-perf/" in out
    assert f"would run: record {RUN} A1 failure" in out


def test_clean_state_only_green_line_no_errand(tmp_path, capsys):
    out = run_cli(tmp_path, capsys, state([row("2026-51")], weeks_archived=["2026-51"]))
    assert "FinTwin εβδομάδα 2026-51: data πράσινο, αρχείο ✓, κόστος 0 €" in out
    assert "[ΓΙΑ ΣΕΝΑ]" not in out
    assert f"would run: record {RUN} A2 success" in out and f"would run: record {RUN} A4 0" in out


def test_eight_green_weeks_record_a8_8_and_a5_hooks(tmp_path, capsys):
    weeks = [f"2027-{w:02d}" for w in range(1, 9)]
    out = run_cli(tmp_path, capsys, state([row("2026-50", "failure")] + [row(w) for w in weeks], weeks_archived=weeks))
    assert f"would run: record {RUN} A8 8" in out and f"would run: record {RUN} A5 0" in out
    assert "FinTwin: 8/8 πράσινες εβδομάδες" in out


def test_retried_week_counts_by_its_last_run_and_archive_skips_are_ignored():
    rows = [row("2026-51", "failure"), row("2026-51", "skipped", "predictions-archive"), row("2026-51")]
    assert mr.week_status(rows) == {"2026-51": "green"}
