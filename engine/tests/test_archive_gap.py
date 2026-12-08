"""Derived gap marker of the B4 archive: missed weeks and late archives are marked on every run, with no flag."""

import importlib.util
import json
from pathlib import Path

import pytest

_S = Path(__file__).parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, _S / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ap = _load("archive_predictions")


def test_on_time_week_has_no_marker():
    assert ap.gap_marker("2026-46", "2026-47", "2026-11-16T07:00:00Z") == {}
    assert ap.gap_marker(None, "2026-44", "2026-10-26T07:00:00Z") == {}  # first week of the chain


def test_missed_weeks_derived_and_late_marked():
    # data green again on Mon 2026-12-14 (W51), archive built the same day: W47-W50 were missed
    m = ap.gap_marker("2026-46", "2026-51", "2026-12-14T07:10:00Z")
    assert m["gap_weeks"] == ["2026-47", "2026-48", "2026-49", "2026-50"]
    assert m["gap_reason"] == ap.GAP_REASON and "look-ahead" in m["gap_note"]
    assert "late" not in m  # built in its own data week
    late = ap.gap_marker("2026-46", "2026-51", "2026-12-22T09:00:00Z")
    assert late["late"] is True and "2026-52" in late["late_note"]


def test_reason_override_and_undated_stamp():
    m = ap.gap_marker("2026-46", "2026-48", "t", reason="runner outage")
    assert m == {"gap_weeks": ["2026-47"], "gap_reason": "runner outage", "gap_note": ap.GAP_NOTE}


def test_manifest_carries_marker_and_chain_verifies(tmp_path):
    pytest.importorskip("pyarrow")
    from test_archive_predictions import _UNIV, KW, _make_data

    va = _load("verify_archive")
    out = tmp_path / "out"
    _, m1 = ap.archive(_make_data(tmp_path / "d1", "2026-11-15"), out, **KW)
    _, m2 = ap.archive(
        _make_data(tmp_path / "d2", "2026-12-14"),
        out,
        built_at="2026-12-15T08:00:00Z",
        git_sha="g",
        engine_version="v",
        prev_manifest=m1,
        universe_csv=_UNIV,
    )
    mf1, mf2 = json.loads(m1.read_text()), json.loads(m2.read_text())
    assert "gap_weeks" not in mf1 and "late" not in mf1  # an old-style manifest: still verifies below
    assert mf2["gap_weeks"] == ["2026-47", "2026-48", "2026-49", "2026-50"] and "late" not in mf2
    r = va.check([m1, m2])
    assert r["problems"] == [] and r["gaps"] == mf2["gap_weeks"]
