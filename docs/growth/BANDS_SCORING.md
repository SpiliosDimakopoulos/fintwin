# Scoring rule for the revenue and cash bands of week 2026-53

The release `predictions-2026-53` holds, for 391 companies, the 5/25/50/75/95 percentiles of quarterly revenue and cash for the 12 fiscal quarters after each company's last reported quarter. This page says how they will be scored. It was written on 31 December 2026, three days after the release, when the forecasts were already fixed. On that day none of the 391 companies had filed or announced, on SEC EDGAR, a forecast quarter other than the ones left out below.

## What is scored

The `base` preset in `inputs_2026-53.zip` (SHA-256 `74623357986701725090877455cdd554fdb30a7da71adc88040ac2967978a346`): `presets.base.bands.revenue` and `presets.base.bands.cash`. No other preset and no later release replaces them.

## Left out

On SEC EDGAR, seven companies had already announced the results of their first forecast quarter when the release was published (28 December 2026, 16:05 UTC): ADBE, CCL, CTAS, DRI, JBL, LEN, NKE. That quarter is left out for them, for revenue and for cash. Their later quarters stay. The check covered every 10-Q, 10-K and earnings 8-K (item 2.02) of all 391 companies on SEC EDGAR. It does not cover guidance or partial figures given elsewhere.

## Actual values

Revenue and cash as first filed in the 10-Q or 10-K, read with the same definitions as the engine at the commit named in the manifest. Fourth-quarter revenue is the fiscal year minus its first three quarters as first filed. Later restatements are ignored. Horizon h is the h-th fiscal quarter after `last_quarter`.

## Missing values

A company that is acquired, deregisters, or changes its fiscal year is left out from that quarter on. A quarter not yet filed on a scoring day is left out of that scoring and enters the next one. All are listed with the reason. Nothing is filled in. If only one of the two values is reported, that one is scored.

## Measures

For revenue and cash separately and for each horizon:
- share of actual values inside the 5-95 band (nominal 90%) and inside the 25-75 band (nominal 50%);
- mean pinball loss over the five percentiles, divided by the company's revenue in `last_quarter`, then averaged over companies, with the median shown beside it;
- median over companies of the absolute error of the 50th percentile, divided by the same revenue.

## Baselines

The last reported quarter at every horizon, and for revenue also the same fiscal quarter among the last four reported ones, repeated for later years. Both come from the history in the same zip. They are compared with the 50th percentile on the median absolute error, for the same companies and quarters. A company whose revenue in `last_quarter` is zero, negative or missing is left out of the measures that divide by it.

## Dates

First scoring 30 April 2027, then every 30 April, the last one on 30 April 2030. Each scoring uses the filings accepted by SEC up to that day. Every result is published, good or bad, with the number of companies and the list of those left out. Companies move together within a quarter, and shocks last more than one quarter, so a single quarter says little about calibration.
