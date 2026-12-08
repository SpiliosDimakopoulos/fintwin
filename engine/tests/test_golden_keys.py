"""Contract: the goldens the weekly build writes carry every key the web parity test demands.

The weekly data build failed from 2026-11-16 to 2026-12-07 because export.golden_cases wrote 12 of the 29 keys
that web/src/engine/model.test.ts requires. This test reads OUTPUT_KEYS from types.ts, so it grows with the engine.
Synthetic company (no network, no processed data): load_company and calibrate are monkeypatched.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import make_params

from fintwin import export
from fintwin.stochastic import spec

TYPES = Path(__file__).resolve().parents[2] / "web" / "src" / "engine" / "types.ts"


def ts_keys(name: str) -> set[str]:
    m = re.search(rf"export const {name} = \[(.*?)\] as const", TYPES.read_text(encoding="utf-8"), re.S)
    assert m, f"{name} not found in {TYPES}"
    return set(re.findall(r'"(\w+)"', m.group(1)))


@pytest.fixture
def goldens(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "GOLDEN", tmp_path)
    monkeypatch.setattr(export, "load_company", lambda t: t)
    monkeypatch.setattr(export, "calibrate", lambda c, macro, h: make_params(ticker=c, horizon=h))

    def run(fixes: str) -> list[dict]:
        with spec.using("v2-rev", fixes):
            export.golden_cases(None)
        return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(tmp_path.glob("*.json"))]

    return run


def test_output_keys_parsed():
    assert len(ts_keys("OUTPUT_KEYS")) >= 29
    assert ts_keys("M1_OUTPUT_KEYS") == {"cov_breach", "revolver_avail"}


def test_goldens_carry_every_web_output_key(goldens):
    gs = goldens("none")
    assert len(gs) == 6
    for g in gs:
        missing = ts_keys("OUTPUT_KEYS") - set(g["expected"])
        assert not missing, f"{g['params']['ticker']} golden lacks {sorted(missing)}"
        assert "identity_gap" not in g["expected"]
        assert g["levers"]["M1"] is False


def test_m1_goldens_carry_covenant_keys(goldens):
    for g in goldens("M1"):
        assert g["levers"]["M1"] is True  # the TypeScript engine reads the switch from the levers only
        assert ts_keys("OUTPUT_KEYS") | ts_keys("M1_OUTPUT_KEYS") <= set(g["expected"])
