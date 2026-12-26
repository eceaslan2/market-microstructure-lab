# Market Microstructure Lab

**Development recorded since:** 26 December 2026 · **Public repository created:** 26 December 2026 · **Status:** Research prototype

**Research prototype · Python · Synthetic market simulation**

**Question:** Can inventory-skewed quotes reduce the inventory exposure of a market maker, and does that translate into better P&L once fees and adverse selection increase?

This project implements a price-time-priority matching engine and uses it to compare two market-making policies on the same simulated external order flow. It is an experiment in execution mechanics, not a live trading strategy.

## Run locally

Python 3.10+; core model and tests use the standard library only. No account, API key or external data needed.

```bash
python -m unittest -v
python simulation.py
python simulation.py --fee 0.4 --prefix high_fee
python simulation.py --impact 0.9 --prefix high_impact
python simulation.py --fee 0.4 --impact 0.9 --prefix stress
```

All CSV outputs and the plot included in this repository were generated from the experiment. To regenerate the figure (optional): `python -m pip install matplotlib` then `python plot_results.py`. The figure subtitle describes the default 100 × 1,000-event experiment.

## Research design

| Component | Specification |
|---|---|
| Matching | Integer price ticks and lot quantities; best price first, FIFO within price, maker-price fills |
| Baseline | Symmetric limit quotes around the observed external reference mid |
| Comparison | Identical parameters with inventory-based reservation-price shift: long inventory shifts quotes down; short shifts up |
| Risk cap | Both policies use a hard 15-lot inventory limit and at most 3 lots per quote |
| Queue | External liquidity is present first at baseline quotes; same-side orders must consume it before reaching orders at the same price |
| Fees | Per-filled-lot fees, plus final liquidation at the external half-spread with fees |
| Validation | 100 paired independent random seeds; 1,000 events per seed; identical exogenous events for both policies |

At each event, external quotes are installed first. The policy observes the current mid and existing inventory, posts limit orders, and only then encounters the aggressor order. The next reference-price move occurs after matching. No policy receives the aggressor or next price before posting. Each event rebuilds the book, so this is not a continuous exchange replay.

Mark-to-mid equity is cash + inventory × mid. Final P&L includes the cost of closing residual inventory. RMS inventory measures exposure after each event; max drawdown is peak-to-trough marked equity in tick-lots, including final liquidation. Fill rate is maker lots filled divided by maker lots quoted (not trade probability). Mean markout is the signed next-reference-mid less fill price, weighted by lots, before fees.

## Results

![Paired comparison of P&L and RMS inventory](paired_comparison.png)

| Scenario | Mean P&L: symmetric | Mean P&L: skewed | Paired delta (approx. 95% CI) |
|---|---:|---:|---:|
| Base (fee 0.1; flow alignment 0.65) | 2,096.8 | 2,336.5 | +239.7 [+161.8, +317.7] |
| Higher fee (0.4) | 1,680.2 | 1,793.6 | +113.3 [+36.2, +190.4] |
| Higher flow alignment (0.9) | 1,222.7 | 1,206.4 | -16.4 [-87.2, +54.5] |
| Both stresses | 806.2 | 663.4 | -142.8 [-212.4, -73.2] |

P&L is measured in **tick-lots**, not currency or percentage returns. The paired intervals use a normal approximation across independent simulation seeds and describe simulation uncertainty under the chosen model, not uncertainty about real-market performance.

In the base scenario, skew reduces RMS inventory from 9.26 to 5.57 lots (approximately 40%) and drawdown from 289.50 to 143.45 tick-lots. Yet skew makes more trades and receives worse mean per-lot markout (1.42 versus 1.61 ticks, before fees). Under combined stronger adverse selection and higher fees, the skewed policy has lower mean P&L than the symmetric baseline. Lower inventory risk is not necessarily a higher expected profit.

The flow alignment parameter controls the probability that a nonzero next reference move follows the aggressive order direction; higher alignment stresses adverse selection. The risk cap and max quote shift are identical across experiments except the explicitly varied fee/alignment.

## What this does not establish

- Synthetic reference price and flow are assumptions, not estimated from market data.
- All resting quotes are refreshed each event. No latency, persistent queue evolution, order cancellations by outside participants, market impact or competition response.
- The full residual position is assumed to liquidate at a fixed half-spread regardless of available size; real liquidation could be worse.
- Fixed skew and simulation parameters are exploratory, not independently calibrated. Repeated seeds are independent under this generator only.
- The book is a clear reference implementation, not a performance-optimized matching engine. Self-crossing requests are conservatively rejected whenever the executable price range includes the owner's own resting quote.

## Repository map

- `orderbook.py` — discrete price-time priority reference book, market/limit orders, partial fills and cancellations
- `simulation.py` — deterministic paired experiment, mark-to-market, inventory and execution metrics
- `test_lab.py` — 12 regression tests including FIFO symmetry, quote direction, partial fills, market remainder, self-cross, reproducibility, cap, ledger reconciliation and queue priority
- `*_runs.csv` — per-seed result data
- `*_summary.csv` — paired averages and approximate confidence intervals
- `plot_results.py` / `paired_comparison.png` — reproducible visualization of the default comparisons

## Next research steps

1. Replay timestamped order book data with persistent queue and cancellation events.
2. Fit arrival and price-move models using a training period; freeze before testing later periods.
3. Add a latency and inventory-liquidation stress grid.
4. Implement a C++ matching engine and benchmark against the Python reference with identical order streams.

Research and engineering demonstration only. No real orders or investment recommendations.
