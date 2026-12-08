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
