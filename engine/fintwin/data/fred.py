"""FRED macro series via the public CSV endpoint (no API key), cached on disk."""

from __future__ import annotations

import io
import math
import time
from functools import lru_cache
from pathlib import Path

import pandas as pd
import requests

from .edgar import FrozenMiss, fetch, fill_only, frozen, write_atomic

VINTAGES = Path(__file__).with_name("gdp_vintages.csv")

CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "fred"
SERIES = {
    "short_rate": "DGS3MO",  # 3-month Treasury, % p.a.
    "long_rate": "DGS10",  # 10-year Treasury, % p.a.
    "credit_spread": "BAA10Y",  # Moody's Baa minus 10y Treasury, % p.a.
}
REGIME_SERIES = ("USREC", "GDP")  # recession_regime
STALE_OK_DAYS = 15  # when FRED refuses, a copy this old is still used (the refresh is weekly), with a warning


def fred_series(series_id: str, max_age_hours: float = 24) -> pd.Series:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{series_id}.csv"
    if frozen() and not path.exists():
        raise FrozenMiss(f"not in the frozen snapshot: {path.name}")
    if not path.exists() or (
        not (frozen() or fill_only()) and time.time() - path.stat().st_mtime > max_age_hours * 3600
    ):
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
        try:
            write_atomic(path, fetch(url, sec=False).text.encode("utf-8"))
        except requests.RequestException as e:  # FRED answers 403 to some GitHub runners for hours
            age = (time.time() - path.stat().st_mtime) / 86400 if path.exists() else math.inf
            if age > STALE_OK_DAYS:
                raise
            print(
                f"WARNING: FRED {series_id} not refreshed ({type(e).__name__}: {e}); using the {age:.1f}-day-old copy"
            )
    df = pd.read_csv(io.StringIO(path.read_text(encoding="utf-8")))
    s = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(df.iloc[:, 0])
    return s.dropna() / 100.0


def warm() -> None:
    """Fetch every series the pipeline reads, so one job can hand the files to all the others."""
    for s in (*SERIES.values(), *REGIME_SERIES):
        print(f"  FRED {s}: {len(fred_series(s))} rows")


def macro_quarterly(asof: str | None = None) -> pd.DataFrame:
    """Quarter-average rates in decimal form, truncated at `asof`."""
    df = pd.DataFrame({k: fred_series(v) for k, v in SERIES.items()})
    if asof:
        df = df[df.index <= pd.Timestamp(asof)]
    return df.resample("QE").mean().dropna()


def gdp_vintage(asof: str) -> pd.Series | None:
    """Nominal GDP as published on `asof` (Philadelphia Fed Real-Time Data Set, vintages from 2010).

    A quarterly vintage is dated about the middle of the quarter's second month; it is used from the 20th.
    """
    v = _vintages()
    if v is None:
        return None
    t = pd.Timestamp(asof)
    dated = {c: pd.Timestamp(int(c[:4]), 3 * int(c[-1]) - 1, 20) for c in v.columns}
    usable = [c for c, d in dated.items() if d <= t]
    if not usable:
        return None
    s = v[max(usable, key=lambda c: dated[c])].dropna()
    s.index = pd.PeriodIndex(s.index.str.replace(":", ""), freq="Q").to_timestamp(how="end").normalize()
    return s.astype(float)


@lru_cache(maxsize=1)
def _vintages() -> pd.DataFrame | None:
    return pd.read_csv(VINTAGES, index_col=0) if VINTAGES.exists() else None


def recession_regime(asof: str | None = None) -> dict:
    """Markov recession regime from NBER-dated US recessions (FRED USREC) and nominal GDP, post-1947.

    Returns quarterly entry hazard, exit probability, the nominal-GDP growth shortfall per recession quarter,
    whether the economy is in recession at `asof`, and quarterly YoY nominal GDP growth for beta estimation.
    """
    rec = (fred_series("USREC") * 100).resample("QE").max()
    gdp = (fred_series("GDP") * 100).resample("QE").last()
    vint = gdp_vintage(asof) if asof else None
    if vint is not None:  # point in time: the GDP history as it was published on the cutoff, not today's revision
        gdp = vint
    if asof:
        rec, gdp = rec[rec.index <= pd.Timestamp(asof)], gdp[gdp.index <= pd.Timestamp(asof)]
    rec = rec[rec.index >= "1947-01-01"]
    starts = int(((rec == 1) & (rec.shift(1) == 0)).sum())
    in_rec = float(rec.sum())
    yoy = gdp.apply(math.log).diff(4).dropna()
    r = rec.reindex(yoy.index, method="nearest")
    shortfall_q = float(yoy[r == 0].mean() - yoy[r == 1].mean()) / 4.0
    return {
        "hazard": starts / max(len(rec) - in_rec, 1.0),
        "exit": starts / max(in_rec, 1.0),
        "gdp_shortfall_q": shortfall_q,
        "in_recession_now": bool(rec.iloc[-1] == 1) if len(rec) else False,
        "gdp_yoy": yoy,
        "n_recessions": starts,
    }
