# Backtest report

For research claims use the [paper](paper/fintwin.pdf), which adds persistence benchmarks and a survivorship-free sample. The backtests here use today's rating-spread table and fixed-cost prior at every past cutoff, so they are partly in-sample.

Twins are calibrated on facts filed before each cutoff. Section 0 uses the weekly build of 22 December 2026 and sections 1–3 the build of 16 October 2026. The [Evidence page](https://spiliosdimakopoulos.github.io/fintwin/#backtest) shows the current figures.

## 0. Large sample

374 non-financial S&P 500 companies at 13 yearly cutoffs (15 Feb 2013–2025), with a 4-quarter horizon and 2,000 paths per forecast: 30,567 forecasts, stored in `web/public/data/calibration.json`. To rebuild them locally, run `engine/scripts/full_pipeline.sh`.

| | Revenue | Cash & ST investments |
|---|---|---|
| CRPS skill vs naive (pooled) | +29% | −20% |
| Forecasts beating naive | 69% | 45% |
| 90% coverage, raw → online conformal | 71% → 91% | 37% → 91% |
| 50% coverage, raw → online conformal | 35% → 50% | 21% → 51% |
| CRPS change from the recession regime | −0.5% | −0.1% |

Revenue forecasts beat the naive benchmark; cash forecasts don't. A random walk is hard to beat for cash 1–4 quarters out, and seasonal working-capital swings (e.g. Walmart's January peak) are only partly modelled. The raw intervals are too narrow. Online conformal rescaling, which for each year uses only earlier years' errors, fixes average coverage. The recession regime hardly matters at a 1-year horizon, because at 4.5% per quarter few forecast windows contain a recession.

For 304 companies frozen on 20 Feb 2020, the stress health score has a Spearman ρ of 0.33 with the worst cumulative free cash flow that followed (bootstrap 95% CI 0.22–0.44). The paper shows that this ranking is mostly persistence. Cash burn worse than 10% of annual revenue hit 28% of the most fragile quintile and 2% of the most robust (by quintile: 28%, 10%, 3%, 5%, 2%). Boeing is the most fragile of the 304, and the three cruise lines are among the 34 most fragile.

The universe is today's S&P 500 (plus a few 2020-relevant former members), so companies that failed before 2026 are absent. This likely flatters the cross-section and has not been corrected for.

## Cutoffs

| Key | Information set | Stress scenario attached |
|---|---|---|
| `pre_covid` | filings by 20 Feb 2020 | Demand freeze (−70% revenue, markets shut 2q) |
| `pre_hikes` | filings by 31 Jan 2022 | Stagflation (rates +300bp, costs +3pp) |

## 1. Cross-section of 30 companies

I calibrated 30 non-financial companies on pre-COVID filings and ran each through the same generic demand-freeze scenario. The realized outcome is each company's worst cumulative free cash flow between Q1 2020 and Q2 2021, as a % of pre-COVID annual revenue.

| Twin metric vs realized | Spearman ρ | p | n |
|---|---|---|---|
| Stress health score vs worst cumulative FCF | 0.56 | 0.001 | 30 |
| Stress P(breach) vs worst cumulative FCF | −0.39 | 0.033 | 30 |
| Stress health score vs debt raised (% revenue) | −0.18 | 0.33 | 30 |

The lowest stress health scores went to Boeing (0), MGM, Macy's, American Airlines, Walmart, Norwegian, Royal Caribbean and Marriott. The cruise lines burned 72% to 83% of a year's revenue, the worst outcomes in the sample. Walmart is the clear false positive: thin margins and high fixed costs make it fragile to a demand collapse, but in 2020 its demand rose. Debt raised correlates only weakly, since many companies borrowed because credit was cheap.

## 2. Forecast scoring (6 showcase companies × 2 cutoffs, 8 quarters each)

The naive baselines are a seasonal random walk for revenue and a random walk for cash and debt, each with a Gaussian spread from historical changes. Skill = 1 − CRPS_twin / CRPS_baseline.

| Variable | 50% band coverage | 90% band coverage | Median CRPS skill | Cases beating baseline |
|---|---|---|---|---|
| Revenue | 16% | 62% | +17% | 67% |
| Cash & ST investments | 16% | 42% | +7% | 50% |
| Total debt | 21% | 46% | −1% | 50% |

Coverage is well below nominal. Both cutoffs sit immediately before regime breaks (a pandemic and the fastest hiking cycle in 40 years), and balance-sheet moves are dominated by discretionary financing decisions.

## 3. Cumulative free cash flow, given the realized revenue

This tests the cost structure, working capital, capex and payouts without asking the model to foresee the shock.

| Case | Twin cum. FCF | Actual | Error | Quarterly corr. |
|---|---|---|---|---|
| AAPL pre-COVID | $179.0B | $182.1B | −2% | 0.97 |
| AAPL pre-hikes | $170.7B | $204.4B | −16% | 0.67 |
| BA pre-COVID | −$8.7B | −$24.1B | 64% | 0.09 |
| BA pre-hikes | −$9.9B | $6.7B | −247% | 0.66 |
| CCL pre-COVID | −$12.8B | −$17.6B | 27% | 0.66 |
| CCL pre-hikes | $30.6B | −$5.6B | 645% | 0.55 |
| INTC pre-COVID | $37.2B | $32.3B | 15% | −0.07 |
| INTC pre-hikes | $20.7B | −$23.7B | 187% | 0.31 |
| NFLX pre-COVID | −$3.7B | $1.8B | −308% | 0.22 |
| NFLX pre-hikes | $2.9B | $8.5B | −66% | 0.69 |
| TSLA pre-COVID | $13.9B | $7.8B | 78% | 0.92 |
| TSLA pre-hikes | $29.8B | $12.6B | 136% | 0.37 |

The error is relative to the size of the actual figure; a positive one means too much cash. Only the two Apple cases and Intel before COVID are within 20%.

* Boeing: the 737 MAX grounding drove inventory build-up and reversed customer advances. These are program-specific working-capital dynamics that the generic DIO and deposit-days ratios can't capture.
* Netflix: production paused in 2020, so content cash spend collapsed. The twin's "unexplained operating cash flow" ratio is calibrated on the pre-pandemic content build-out.
* Carnival: see the [case study](CASE_STUDY_CCL.md).

## Reproduce

```bash
cd engine
bash scripts/resume_build.sh --all  # all companies + goldens + backtests
uv run python scripts/backtest_check.py CCL AAPL   # console summary
```
