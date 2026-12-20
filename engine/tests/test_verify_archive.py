"""verify_archive.py: an intact chain exits 0, a tampered one exits 1, a missed week is listed but legal."""

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

_S = Path(__file__).parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, _S / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


va = _load("verify_archive")


def write_chain(out: Path, weeks: list[str], extra: dict | None = None) -> None:
    """Fake manifests linked like archive_predictions writes them (prev_week + SHA256 of the previous file)."""
    out.mkdir(parents=True, exist_ok=True)
    prev = None
    for w in weeks:
        m = {"week": w, "rows": 3, "prev_week": prev and prev[0], "prev_sha256": prev and va.ap.sha256_file(prev[1])}
        m.update((extra or {}).get(w, {}))
        p = out / f"manifest_{w}.json"
        p.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        prev = (w, p)


@pytest.fixture
def chain(tmp_path):
    """Weeks 2026-44, 2026-45 and 2026-49 (46-48 missed; 49 archived late with the derived marker)."""
    out = tmp_path / "out"
    marker = {"gap_weeks": ["2026-46", "2026-47", "2026-48"], "late": True}
    write_chain(out, ["2026-44", "2026-45", "2026-49"], {"2026-49": marker})
    return out


def test_weeks_between_crosses_year():
    assert va.ap.weeks_between("2026-51", "2027-02") == ["2026-52", "2026-53", "2027-01"]
    assert va.ap.weeks_between("2026-44", "2026-45") == []


def test_ok_chain_with_gap_exits_0(chain, capsys):
    assert va.main([str(chain)]) == 0
    line = capsys.readouterr().out.strip()
    assert line == "chain ok 3 weeks; gaps: ['2026-46', '2026-47', '2026-48']; late: ['2026-49']"


def test_tampered_exits_1(chain, capsys):
    m = chain / "manifest_2026-45.json"
    m.write_text(m.read_text().replace('"rows": 3', '"rows": 4'))
    assert va.main([str(chain)]) == 1
    assert "chain BROKEN" in capsys.readouterr().out


def test_deleted_week_exits_1(chain):
    (chain / "manifest_2026-45.json").unlink()
    assert va.main([str(chain)]) == 1


def test_wrong_declared_gap_is_a_problem(chain, tmp_path):
    copy = tmp_path / "copy"
    shutil.copytree(chain, copy)
    m = copy / "manifest_2026-49.json"
    mf = json.loads(m.read_text())
    mf["gap_weeks"] = ["2026-46"]
    m.write_text(json.dumps(mf))
    r = va.check(sorted(copy.glob("manifest_*.json")))
    assert any("declares gap_weeks" in p for p in r["problems"])


def test_no_manifests_exits_1(tmp_path):
    assert va.main([str(tmp_path)]) == 1


S = {"schema_version": "1.2.0"}  # strict rules (manifests written after 2026-12-09)


def _write(p: Path, m: dict) -> Path:
    p.write_bytes((json.dumps(m, indent=2, sort_keys=True) + "\n").encode())
    return p


def _link(prev: Path | None, week: str, **extra) -> dict:
    pw = json.loads(prev.read_text())["week"] if prev else None
    return {"week": week, "prev_week": pw, "prev_sha256": prev and va.ap.sha256_file(prev), **extra}


@pytest.fixture
def w46_w51(tmp_path):
    """The real shape: genesis W44 (1.1.0), W46 (1.1.0), then a strict W51 after the declared gap W47-W50."""
    d = tmp_path / "c"
    d.mkdir()
    m44 = _write(d / "manifest_2026-44.json", _link(None, "2026-44", schema_version="1.1.0"))
    m46 = _write(d / "manifest_2026-46.json", _link(m44, "2026-46", schema_version="1.1.0"))
    gaps = ["2026-47", "2026-48", "2026-49", "2026-50"]
    _write(d / "manifest_2026-51.json", _link(m46, "2026-51", gap_weeks=gaps, **S))
    return d


def test_w46_to_w51_marker_chain_ok(w46_w51):
    r = va.check(sorted(w46_w51.glob("manifest_*.json")))
    assert r["problems"] == [] and r["gaps"] == ["2026-45", "2026-47", "2026-48", "2026-49", "2026-50"]


def test_w48_backfill_refused(w46_w51):
    """A W48 archive built later from the valid W46 link must break the chain: W51 links to W46, not to W48."""
    _write(
        w46_w51 / "manifest_2026-48.json",
        _link(w46_w51 / "manifest_2026-46.json", "2026-48", gap_weeks=["2026-47"], **S),
    )
    probs = va.ap.verify_chain(sorted(w46_w51.glob("manifest_*.json")))
    assert any("not to the preceding archived week 2026-48" in p for p in probs)


def test_duplicate_week_rejected(w46_w51, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    dup = _write(other / "manifest_2026-46.json", _link(None, "2026-46", schema_version="1.1.0"))
    probs = va.ap.verify_chain([*sorted(w46_w51.glob("manifest_*.json")), dup])
    assert any("duplicate week" in p for p in probs)


def test_genesis_needs_both_fields_null(tmp_path):
    g = _write(tmp_path / "manifest_2026-44.json", {"week": "2026-44", "prev_week": "2026-43", "prev_sha256": None})
    assert any("genesis" in p for p in va.ap.verify_chain([g]))


def test_strict_manifest_must_declare_derived_gap(w46_w51):
    m = w46_w51 / "manifest_2026-51.json"
    mf = json.loads(m.read_text())
    del mf["gap_weeks"]  # a strict manifest that omits its missed weeks
    _write(m, mf)
    assert any("not derived" in p for p in va.ap.verify_chain(sorted(w46_w51.glob("manifest_*.json"))))


def test_check_tip(w46_w51):
    paths = sorted(w46_w51.glob("manifest_*.json"))
    h46 = va.ap.sha256_file(w46_w51 / "manifest_2026-46.json")
    assert va.check_tip(paths, "2026-46", h46) == []
    assert "tip regressed" in va.check_tip(paths[:2], "2026-51", "x")[0]  # the W51 tail was deleted
    assert "hash changed" in va.check_tip(paths, "2026-46", "0" * 64)[0]
    assert "missing" in va.check_tip([paths[0], paths[2]], "2026-46", h46)[0]


def test_expect_tip_cli(w46_w51, capsys):
    h = va.ap.sha256_file(w46_w51 / "manifest_2026-51.json")
    assert va.main([str(w46_w51), "--expect-tip", f"2026-51:{h}"]) == 0
    assert va.main([str(w46_w51), "--expect-tip", "2026-52:" + h]) == 1


def test_partial_segment_new_manifest_and_its_predecessor(w46_w51):
    seg = [w46_w51 / "manifest_2026-46.json", w46_w51 / "manifest_2026-51.json"]
    assert va.check(seg)["problems"]  # as a whole chain, W46's link to W44 is missing
    assert va.check(seg, partial=True)["problems"] == []
    m = json.loads(seg[1].read_text())
    m["gap_weeks"] = ["2026-47"]  # a wrong marker is still caught in a segment
    _write(seg[1], m)
    assert va.check(seg, partial=True)["problems"]


def test_release_must_hold_its_own_week(tmp_path):
    d = tmp_path / "predictions-2026-45"
    d.mkdir()
    p = _write(d / "manifest_2026-44.json", _link(None, "2026-44"))
    assert any("another week" in x for x in va.check([p])["problems"])
