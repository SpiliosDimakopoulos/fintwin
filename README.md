# FinTwin: a financial-health digital twin for public companies

[![ci](https://github.com/SpiliosDimakopoulos/fintwin/actions/workflows/ci.yml/badge.svg)](https://github.com/SpiliosDimakopoulos/fintwin/actions/workflows/ci.yml)
[![data](https://github.com/SpiliosDimakopoulos/fintwin/actions/workflows/data.yml/badge.svg)](https://github.com/SpiliosDimakopoulos/fintwin/actions/workflows/data.yml)
![ruff](https://img.shields.io/badge/lint-ruff-261230)
![mypy](https://img.shields.io/badge/types-mypy-2a6db2)
![lighthouse](https://img.shields.io/badge/lighthouse-94%20%C2%B7%20100%20%C2%B7%20100%20%C2%B7%20100-brightgreen)
![licence](https://img.shields.io/badge/licence-MIT-lightgrey)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23434606.svg)](https://doi.org/10.5281/zenodo.23434606)
[![good first issues](https://img.shields.io/github/issues/SpiliosDimakopoulos/fintwin/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/SpiliosDimakopoulos/fintwin/labels/good%20first%20issue)
[![discussions](https://img.shields.io/github/discussions/SpiliosDimakopoulos/fintwin)](https://github.com/SpiliosDimakopoulos/fintwin/discussions)

**[Live dashboard](https://spiliosdimakopoulos.github.io/fintwin/)** · **[Paper (PDF)](docs/paper/fintwin.pdf)** · [Methodology](docs/METHODOLOGY.md) · [Backtest report](docs/BACKTEST.md) · [Carnival case study](docs/CASE_STUDY_CCL.md)

FinTwin builds a quarterly cash-and-debt model of each of 390+ US public companies from its SEC filings and runs Monte Carlo stress tests on it, in your browser. It doesn't predict a stock price. It simulates how cash, debt, margins and credit quality respond to a pandemic, a rate shock or a closed bond market, and it reports a distribution of outcomes.

![Stress lab demo](docs/demo.gif)

Try it: [Carnival under a pandemic](https://spiliosdimakopoulos.github.io/fintwin/#stress/CCL/pandemic) · [Carnival vs Royal Caribbean](https://spiliosdimakopoulos.github.io/fintwin/#versus/CCL/RCL) · [rewind Carnival to past years](https://spiliosdimakopoulos.github.io/fintwin/#time/CCL) · [all 390+ companies](https://spiliosdimakopoulos.github.io/fintwin/c/)

It is useful for seeing how a company's cash and debt react to a shock. Researchers get a point-in-time, survivorship-free SEC panel with a backtest harness that cannot look ahead, and every number on the site is also plain JSON.

Use it as a scenario calculator around a persistence forecast. Its probabilities are not calibrated, and a simple 16-quarter cash-flow margin predicts cash better than the model does (see Results).

## Results

![The paper in one picture: given realized revenue, the twin alone is less accurate than a 16-quarter margin but improves it slightly when combined; in ranking bankruptcies it equals its own formula without simulation](docs/findings.png)

The model was tested out of sample on 5,309 US non-financial filers with at least $50M of revenue in some year between 2012 and 2024, including those later acquired, delisted or bankrupt. Each forecast uses only the filings available on its date, and the decision rules were committed before the runs ([plan 3](docs/REVISION_PLAN_3.md)).

These results describe the corrected research model (v3). The live site runs an earlier specification, `v2-rev` (`DEFAULT_SPEC` in [`spec.py`](engine/fintwin/stochastic/spec.py)).

| Test | Result |
|---|---|
| Two-year operating cash flow, given the revenue that actually came in | Median error of 8.1 points of revenue. It was 11.1 before the corrections, and the 16-quarter margin gets 6.7. |
| Response of cash flow to revenue | 0.67 of the real one, outside the 0.8-1.25 range set in advance |
| Blending about 20% of the model into the margin | 3.3% lower winsorized mean error, but worse on raw errors |
| Simulated 90% interval | Covers 30% of outcomes |
| Probability of running short of cash | Worse than a logit on three opening ratios (Brier skill −0.20) |
| Ranking bankruptcies within two years (420 firm-years) | AUC 0.87, the same as its own scoring formula without any simulation. Ohlson's score gets 0.86, Altman's Z″ 0.82. |

A few firm-years go badly wrong: 47 have errors above 1,000 points of revenue, mostly companies such as biotechs and cruise lines whose revenue jumped from almost nothing. Two of the four feedback loops have no measurable effect. The cash-flow tests need eight reported quarters after the forecast date, which only 15% of the firm-years followed by a bankruptcy have. The [paper](docs/paper/fintwin.pdf) has the full set of tests.

## What it does

The data come from XBRL `companyfacts`, kept with their filing dates, so any company can be rebuilt as it looked on a past day. Every number links to its source filing. The model has nine balance-sheet stocks and four feedback loops, and each company's parameters are estimated from its own history. [METHODOLOGY.md](docs/METHODOLOGY.md) has the equations and estimators.

On the dashboard you can:

- run one of the crisis presets or set your own shock with sliders, then share it as a link
- pull management levers such as cutting payouts or raising equity
- ask how big a shock breaks the company, and which assumptions matter most (tornado charts and Sobol indices)
- describe a crisis in plain English ("another 2008 for Carnival"); rules, or an optional language model running in your browser, turn it into a scenario, and the numbers still come from the simulation
- rewind a company to any February since 2013 and compare the forecast with what happened
- compare two companies, or scan all of them across the presets by sector
- read a rule-based credit note on each company

Every Monday a GitHub Actions workflow pulls new SEC and FRED data, rebuilds all companies and lists whose health score moved by 5 points or more, also as an RSS feed.

| | |
|---|---|
| ![Overview](docs/screenshots/overview-light-1400.png) | ![Company twin](docs/screenshots/twin-light-1400.png) |
| ![Stress matrix, dark theme](docs/screenshots/compare-dark-1400.png) | ![Evidence](docs/screenshots/backtest-light-1400.png) |

## Use the data

Every number on the site is a static JSON file, free to fetch with no key and refreshed every Monday:

| URL | Content |
|---|---|
| [`data/index.json`](https://spiliosdimakopoulos.github.io/fintwin/data/index.json) | every company: name, sector, latest quarter, health and breach probability under each scenario, plus the model's scenario and rating tables |
| `data/companies/<TICKER>.json`, e.g. [`CCL.json`](https://spiliosdimakopoulos.github.io/fintwin/data/companies/CCL.json) | quarterly history from the filings, calibrated parameters, scenario bands, reverse stress, tornado and Sobol results, data-quality report |
| [`data/changes.json`](https://spiliosdimakopoulos.github.io/fintwin/data/changes.json), [`feed.xml`](https://spiliosdimakopoulos.github.io/fintwin/data/feed.xml) | what moved this week, as JSON and RSS |

```python
import json, urllib.request
base = "https://spiliosdimakopoulos.github.io/fintwin/data/"
idx = json.load(urllib.request.urlopen(base + "index.json"))["companies"]
worst = sorted(idx.items(), key=lambda kv: kv[1]["matrix"]["base"]["health"])[:5]
print([(t, round(c["matrix"]["base"]["health"])) for t, c in worst])
```

The engine also installs straight from git: `pip install "git+https://github.com/SpiliosDimakopoulos/fintwin#subdirectory=engine"`.

These files hold the latest figures. For a company as it looked on a past date, use the engine. It keeps only what had been filed by then:

```python
import os
os.environ["SEC_USER_AGENT"] = "Your Name you@example.com"  # the SEC asks for a contact
from fintwin.data.facts import load_company

load_company("GE").quarters.loc["2019-06-30", "revenue"]                     # 23.4bn, restated since
load_company("GE", asof="2020-03-01").quarters.loc["2019-06-30", "revenue"]  # 28.8bn
```

## Run it

```bash
cp .env.example .env                       # SEC_USER_AGENT (required by SEC)
cd engine && uv sync --locked && uv run pytest -q
bash scripts/full_pipeline.sh              # validation (~30k forecasts) + all snapshots + backtests (hours; CI shards it)
cd ../web && npm ci && npm test && npm run dev    # includes Python <-> TypeScript parity
```

Optional extras:
- `uv run python -m fintwin.notes` regenerates the analyst notes. The optional LLM memos need your own API key: `uv run --extra ai python -m fintwin.memo CCL`.
- `uv run --extra api python -m fintwin.api` lets you twin any ticker live.
- `uv run python scripts/paper_assets.py` regenerates the paper's figures and numbers.
- `uv run python scripts/research_assets.py` regenerates the evaluation tables, figures and number macros from `docs/paper/research.json`; `uv run python -m fintwin.research shard <i> <n>` and `... stats` produce that file.
- Reproducing the paper from a `paper-*` tag: see [REPRODUCE.md](REPRODUCE.md). Data sources and their terms: [LICENSE-DATA](LICENSE-DATA).

## Repository map

```
engine/fintwin/   data/ (EDGAR, facts, FRED) · model/ (stock-and-flow core, ratings) · stochastic/ (calibrate, shocks, MC)
                  scenarios/ (presets, reverse stress) · sensitivity/ (tornado, Sobol) · backtest/ (walk-forward, batch, scoring)
                  universe.py (S&P 500, sector norms) · pipeline.py (sharded weekly build) · export.py · notes.py · memo.py · api.py
web/src/          engine/ (TS port + parity tests) · views/ · charts/
docs/             paper/ (LaTeX + figures, numbers generated from data) · METHODOLOGY · BACKTEST · CASE_STUDY_CCL
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and [ROADMAP.md](ROADMAP.md) for the open research questions. Questions and ideas go to [Discussions](https://github.com/SpiliosDimakopoulos/fintwin/discussions).

To cite FinTwin, use [CITATION.cff](CITATION.cff) or the [Zenodo DOI](https://doi.org/10.5281/zenodo.23434606).

*Data: SEC EDGAR XBRL, FRED. Rating table: A. Damodaran (Jan 2026). MIT licence. Not investment advice.*
