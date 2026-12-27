# Indian index test record

**Decision — no deployment.** The strict rule stayed out. A flat account from zero trades is no evidence of skill. The active model traded rarely and did not recover its assumed costs.

## Fixed evaluation interval

1 January 2024 through 31 December 2025, with 494 complete regular sessions per index. Each market was run separately. Models refit on past completed sessions only, including earlier days within the evaluation period. This is a historical walk-forward analysis, not a prospective trial. The gap check was added after inspecting 2022–23 development results and before evaluating 2024–25.

| Simulated method | NIFTY 50 | BANK NIFTY | SENSEX |
|---|---:|---:|---:|
| Opening range | −12.01% | −15.84% | −11.70% |
| Continuation | −8.39% | −12.99% | −6.44% |
| Reversal | −13.09% | −11.34% | −15.44% |
| Gap fade | −3.30% | −2.06% | −2.59% |
| Ridge | −0.45% | −0.94% | −1.49% |
| Guarded | 0 trades | 0 trades | 0 trades |

Returns compound simulated daily net P&L at 3 bp per side and 25 bp planned risk. Idle cash earns zero. This is fractional index exposure capped at 1×, with no lot rounding. The cost assumption is a scenario, not an INDstocks tariff. One bp equals 0.01%.

| Ridge diagnostics | Trades | Wins | Max drawdown | Mean daily return, 95% interval (bp) |
|---|---:|---:|---:|---:|
| NIFTY 50 | 18 | 8 | −0.79% | −0.43 to +0.23 |
| BANK NIFTY | 17 | 6 | −1.35% | −0.57 to +0.17 |
| SENSEX | 32 | 11 | −1.49% | −0.84 to +0.24 |

The intervals use 2,000 draws of contiguous ten-session blocks with replacement and include idle days. They are descriptive and unadjusted for multiple comparisons. Fewer trades reduce total cost exposure, so smaller losses alone do not demonstrate better predictions. Indices overlap heavily.

## Sensitivity

| Assumed cost per side | NIFTY opening range | NIFTY continuation | NIFTY Ridge | Ridge trades |
|---|---:|---:|---:|---:|
| 0 bp | +9.61% | +9.23% | −2.62% | 244 |
| 3 bp | −12.01% | −8.39% | −0.45% | 18 |
| 6 bp | −24.61% | −19.15% | +0.09% | 2 |

Costs change training labels, exposure and which trades qualify. Two trades cannot support a profit claim. Reproduce each scenario with a separate directory, e.g. `python -m algo benchmark --cost 6 --out out/stress`.

## Data provenance

Third-party [NIFTY 50](https://github.com/technovusin/nifty50-historical-data), [BANK NIFTY](https://github.com/technovusin/banknifty-historical-data) and [SENSEX](https://github.com/technovusin/sensex-historical-data) archives by Technovus Solutions. Inputs are one-minute spot prices aggregated into five-minute candles. The local benchmark checks the source Git blob IDs in algo/source.py. Only complete, ordered 375-minute sessions with valid OHLC are retained. Missing dates are not imputed. These are third-party observations without independent exchange reconciliation.

| Series | Input years | Earlier sessions | Evaluation sessions | Available dates excluded |
|---|---|---:|---:|---:|
| NIFTY 50 | 2018–25 | 1,467 | 494 | 18 |
| BANK NIFTY | 2021–25 | 553 | 494 | 44 |
| SENSEX | 2023–25 | 172 | 494 | 78 |

SENSEX has 119 qualifying breaks before evaluation, so the model is still warming up at the start. Missing data may bias results. The benchmark has no traded index volume and uses a time average. The INDstocks client is separate. No broker or private account data contributed to these tables.

## Decisions and fills

- Compare the first five-minute close beyond the first 15 minutes' high or low, 09:45–13:30 IST. For continuation or reversal require a move at least 1.25 times the prior 20 sessions' median absolute move at that time, floored at 5 bp, with the break on the matching side of the session average. Use typical-price VWAP where positive volume exists throughout, otherwise an equal-weight average. Gap fade uses a separate first-15-minute partial retracement after a gap of at least half a typical daily range.
- Use up to 360 prior qualifying observations after 120 examples. Fit a ridge regression with penalty 80 on standardized features clipped at three standard deviations. Inputs cover direction, gap, displacement, opening range, distance from the average, path efficiency, time, prior trend, unusual move, volatility and relative volume. A forecast is the expected after-cost outcome in initial stop distances. Require at least 0.12R. The guarded check also requires at least 40 prior model trades and a mean net return above one standard error over the last 80 or fewer. This is a heuristic, not a significance guarantee.
- Allow a full five-minute bar after the signal before entering at the next open. Use 35% of the typical daily range as the stop, twice that distance as target. Typical range uses the prior 20 sessions' median high-low span divided by open, floored at 0.3%, scaled by today's open. Trail one initial stop distance behind a completed close after a 1R gain. Stop takes priority on ambiguous bars. Gap-through stops fill at the worse open. Close at the 15:15 open at the latest. Risk is an estimate that gaps can exceed.
- The design draws on [opening-range research](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284) and [intraday momentum with dynamic bands](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4824172). Both papers study US markets. The rules here are independent adaptations. Their published returns do not transfer to these tests.
