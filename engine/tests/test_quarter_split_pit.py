"""No look-ahead in the quarter split (C-fin-1): widening QUARTER_DAYS to (75, 126) keeps 16-week quarters; this checks
that the split built at a cut date uses only facts filed on or before it, including the de-cumulated legs."""

import pandas as pd
import pytest

from fintwin.data.facts import QUARTER_DAYS, duration_quarters


def fact(start, end, val, filed, accn, form="10-Q"):
    return {"start": start, "end": end, "val": val, "filed": filed, "accn": accn, "form": form, "fy": 2024, "fp": "Q"}


def gaap(rows):
    return {"X": {"units": {"USD": rows}}}


# Kroger-style year (16-week Q1, then 12-week quarters) and a Costco-style year (16-week Q4 only as FY minus 36-week
# YTD), each with a later restatement of an earlier leg, so the full-history answer differs from the as-of answer.
KR = [
    fact("2024-02-04", "2024-05-25", 160, "2024-06-20", "q1"),
    fact("2024-02-04", "2024-08-17", 280, "2024-09-20", "q2"),
    fact("2024-05-26", "2024-08-17", 120, "2024-09-20", "q2"),
    fact("2024-02-04", "2024-11-09", 400, "2024-12-10", "q3"),
    fact("2024-02-04", "2025-02-01", 520, "2025-04-01", "k24", form="10-K"),
    fact("2024-02-04", "2024-05-25", 150, "2025-06-20", "q1r"),  # Q1 2024 restated a year later
    fact("2024-02-04", "2025-02-01", 500, "2026-04-01", "k25", form="10-K"),  # FY2024 recast in the next 10-K
]
COST = [
    fact("2023-09-04", "2023-11-26", 120, "2023-12-20", "c1"),
    fact("2023-09-04", "2024-02-18", 240, "2024-03-10", "c2"),
    fact("2023-09-04", "2024-05-12", 360, "2024-06-10", "c3"),
    fact("2023-09-04", "2024-09-01", 520, "2024-10-10", "ck", form="10-K"),
    fact("2023-09-04", "2024-09-01", 540, "2025-10-10", "ckr", form="10-K"),  # FY recast: Q4 must not move as of 2024
]
FILED = {r["accn"]: pd.Timestamp(r["filed"]) for r in KR + COST}


def cuts(rows):
    days = sorted({pd.Timestamp(r["filed"]) for r in rows})
    return [d - pd.Timedelta(days=1) for d in days] + days + [days[-1] + pd.Timedelta(days=400)]


@pytest.mark.parametrize("rows", [KR, COST], ids=["16w_first_quarter", "16w_fourth_quarter"])
def test_split_as_of_uses_only_facts_filed_by_then(rows):
    for asof in cuts(rows):
        q = duration_quarters(gaap(rows), "X", asof)
        # every value (direct or de-cumulated) comes from a filing visible at the cut
        assert all(FILED[accn] <= asof for _, accn in q.values()), asof
        # and the split equals the one built from the facts that existed then: nothing later can steer it
        seen = [r for r in rows if pd.Timestamp(r["filed"]) <= asof]
        assert q == duration_quarters(gaap(seen), "X"), asof


def test_long_quarters_appear_only_once_filed():
    assert QUARTER_DAYS == (75, 126)
    kr_q1, cost_q4 = pd.Timestamp("2024-05-25"), pd.Timestamp("2024-09-01")
    assert kr_q1 not in duration_quarters(gaap(KR), "X", pd.Timestamp("2024-06-19"))
    assert duration_quarters(gaap(KR), "X", pd.Timestamp("2024-06-20"))[kr_q1] == (160.0, "q1")
    assert cost_q4 not in duration_quarters(gaap(COST), "X", pd.Timestamp("2024-10-09"))
    # Q4 = FY 520 minus 36-week YTD 360 as first reported; a lone FY recast with no restated YTD is not differenced
    # against the old YTD (one vintage, D6), so Q4 stays 160 even with the full history
    assert duration_quarters(gaap(COST), "X", pd.Timestamp("2025-10-09"))[cost_q4] == (160.0, "ck")
    assert duration_quarters(gaap(COST), "X")[cost_q4] == (160.0, "ck")


def test_restatement_does_not_leak_into_kroger_history():
    before = duration_quarters(gaap(KR), "X", pd.Timestamp("2025-04-01"))
    assert [v[0] for _, v in sorted(before.items())] == [160, 120, 120, 120]
    assert duration_quarters(gaap(KR), "X")[pd.Timestamp("2024-05-25")] == (150.0, "q1r")
