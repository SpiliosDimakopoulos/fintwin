# Case study: Carnival, February 2020

## The information set

The twin was calibrated with `asof="2020-02-20"`. Its last visible quarter was fiscal Q4 2019 (ending 30 Nov 2019). At that point Carnival was a healthy, investment-grade operator:

* revenue of about $20.8B a year with stable seasonality
* about $9.7B of total debt and a thin cash buffer of about $0.5B
* about $4.7B of customer deposits, which is cash collected ahead of sailings

## What the twin said

| Scenario (Feb 2020 view) | Health score | P(liquidity breach, 2y) | P(sub-investment grade) |
|---|---|---|---|
| Baseline | 70 | 0% | 0% |
| Demand freeze (−70% revenue, markets shut 2 quarters) | 12 | 100% | ~100% |

Nothing in the filings predicted a pandemic, so the baseline was benign. Under the demand freeze Carnival's score was the tenth lowest of the 30 companies in this sample. Most ship-operating costs are fixed, so EBITDA turns deeply negative when revenue stops. Customers also reclaim their deposits on advance bookings, and the collapse in interest coverage takes the synthetic rating to CCC, which limits new borrowing to 30% of needs at punitive spreads.

## What actually happened

| | Q4 2019 (last seen) | Peak 2020–21 |
|---|---|---|
| Quarterly revenue | $4.8B | under $0.1B for four straight quarters |
| Total debt | $9.7B | $28.5B (Nov 2021) |
| Cash & ST investments | $0.5B | $11.5B (hoarded from emergency raises) |

Carnival survived by raising roughly $19B of net new debt, much of it secured at double-digit coupons, plus equity. The twin does not reach this path, because its base settings don't allow emergency equity and only partial market access below 0.8× coverage. Switching on *Emergency equity raise* in the Stress Lab and running *Demand freeze* comes closer to what Carnival did.

## Structural test

When the twin is fed the revenue Carnival actually reported, its cumulative free cash flow over Q1 2020–Q4 2021 is −$12.8B, against an actual −$17.6B: 27% too little burn, with a quarterly correlation of 0.66. Fixed ship costs and deposit refunds ran above the calibrated cost structure. An industry-specific lay-up cost would be the next thing to add.
