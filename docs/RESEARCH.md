# What survived the 2026 replay?

**No method cleared the evidence checks.** The primary NIFTY 50 test earned a small simulated gain, but the gain depended on one observation. No live deployment is supported.

## Research design

An exploratory screen examined 15 rules through December 2025. It included early trends, opening gap continuation and retracement, last-hour direction and reversal, all nights, nights after strong or weak sessions, overnight trend and selloff filters, and five-session trend, pullback, rebound, down-day and breakout positions. This was selection work and is vulnerable to overfitting. The desktop retains six concrete comparisons.

The primary test was fixed before scoring January–November 2026. See [the protocol](../desk/freeze.md). The same rules were applied to BANK NIFTY and SENSEX as diagnostics. Their overlap with NIFTY makes them correlated observations. December 2026 was excluded as an incomplete month.

| Strength rule | 2024–25 net | 2026 wins / trades | 2026 net | Twice the costs | Without best trade |
|---|---:|---:|---:|---:|---:|
| NIFTY 50 | +0.98% | 23 / 52 | +0.09% | −0.30% | −0.25% |
| BANK NIFTY | +1.63% | 29 / 66 | −0.42% | −0.86% | −0.74% |
| SENSEX | +1.42% | 20 / 54 | −0.22% | −0.63% | −0.56% |

In NIFTY, the primary rule outperformed buying every night (−1.81%). It used less exposure and paid fewer fees. Its estimated mean daily return had a 95% block interval of −0.49 to +0.59 bp. The paired difference versus all nights was −0.24 to +1.99 bp per session. Both intervals include zero. The worst observed trade lost 33.95 bp, more than the 25 bp sizing budget.

| NIFTY 50, January–November 2026 | Trades | Wins | Net return |
|---|---:|---:|---:|
| Strength | 52 | 23 | +0.09% |
| All nights | 223 | 103 | −1.81% |
| Forecast | 11 | 3 | −1.06% |
| Filtered | 7 | 3 | −0.26% |
| Morning | 83 | 37 | −0.44% |
| Late | 94 | 41 | −0.43% |

## How the tests work

- **Strength** takes the long side only when the completed 15:05 mark is more than 0.40% above the opening price. **All nights** takes every available overnight period. Both use a 15:10 entry and the next retained session's 09:25 exit. The initial and final dates must both fall within the same study.
- **Forecast** requires an estimated positive net gain and estimated win probability of at least 55%. **Filtered** also requires the strength condition. The features include session return, opening gap, opening and late moves, location in range, range width, five- and twenty-session moves, recent volatility and Friday indicator. A regularized logistic regression estimates the chance of clearing costs. A ridge regression estimates net bp with training targets clipped at ±300 bp. Regression outcomes are available only after the following morning. Models use 160 to 500 resolved examples, standardize only on past samples and clip standardized values at three standard deviations. No threshold was adjusted to improve 2026 results.
- **Morning** follows the first 30 minutes when the absolute move from the open exceeds 0.30%, entering at 09:50. **Late** follows the move from the previous 15:05 mark to 09:45 when its magnitude exceeds 0.50%, entering at 14:40. Both exit at 15:10. These are local adaptations of momentum hypotheses.
- Each sleeve starts flat, with one position at most. Exposure is the smaller of 100% and the risk budget divided by twice the prior 20-session median high-low range through 15:05 (floor of 50 bp) plus the two assumed fees. The denominator is in bp. NIFTY Strength used about 12.5% exposure on average when trading. No stop is assumed across a closed market. Drawdown uses realized daily values only. Intratrade losses can be larger.
- Charges are 3 bp of entry and exit price per side by default. The portfolio compounds net returns on exit dates and earns zero on idle cash. The cost stress keeps exposure and signals unchanged. A separate delayed-exit check uses 09:30. These are scenarios, not quotes for taxes, interest, spreads or brokerage. The instrument is a non-executable price index. Margin, dividends, tracking error, borrow, contract rolls, expiry, strikes, lot sizes, financing and slippage can change the result materially.
- The descriptive intervals resample 4,000 sets of ten-session circular blocks. They include idle dates and do not adjust for multiple testing. The primary evidence check requires at least 40 trades, positive double-cost and delayed-exit returns, and positive lower interval bounds for both mean daily return and its paired difference versus all nights. Even a pass would warrant only independent review.

## Was machine learning useful?

The forecast target is a profitable long overnight return after assumed costs. Accuracy uses a 50% classification boundary over all eligible nights. Brier score is mean squared probability error, lower is better. The baseline predicts the prior sample's positive frequency and uses its majority class.

| Index | Predictions | Model accuracy | Baseline accuracy | Model Brier | Baseline Brier |
|---|---:|---:|---:|---:|---:|
| NIFTY 50 | 223 | 53.36% | 53.81% | 0.2544 | 0.2499 |
| BANK NIFTY | 223 | 49.33% | 52.91% | 0.2559 | 0.2505 |
| SENSEX | 223 | 55.16% | 56.05% | 0.2500 | 0.2480 |

None beat the simple reference. Higher win rates are not a substitute for after-cost gains. Preserve this test and collect new observations instead of repeatedly selecting a different winner on this interval.

## Sources and limitations

Third-party one-minute OHLC files from Technovus Solutions for [NIFTY 50](https://github.com/technovusin/nifty50-historical-data), [BANK NIFTY](https://github.com/technovusin/banknifty-historical-data) and [SENSEX](https://github.com/technovusin/sensex-historical-data). The application checks the file IDs in [the yearly manifest](../algo/source.py) and [monthly manifest](../desk/months.json). It aggregates five minutes at a time and discards malformed or incomplete days. It does not independently verify all prices with the exchanges or detect every missing date. Retained series contain 2,185, 1,271 and 890 sessions respectively, including 224 each in 2026. Some late-session bars from August onward have repeated values. The desktop rules use no prices at or beyond 15:15. No index volume is assumed.

Research inputs informed hypotheses, not performance claims.

- [Gao, Han, Li and Zhou, Market intraday momentum](https://doi.org/10.1016/j.jfineco.2018.05.009) studies US ETF intraday timing.
- [Moskowitz, Ooi and Pedersen, Time series momentum](https://doi.org/10.1016/j.jfineco.2011.11.003) studies longer horizons across futures and forward contracts.
- [Indian market overnight anomaly and frictions](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7010198) motivates separate overnight and trading-cost checks.
- [Bailey et al., The probability of backtest overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) explains why choosing winners from many tests is unreliable.
- [INDstocks historical data](https://api-docs.indstocks.com/historicalData/) describes the API used by the optional monitor.
