# Do profitable strategies improve with a chart review?

The combined strategy won **58 of 112** trades. A one-time ChatGPT review of the charts kept **27 winners in 51** trades. It reduced the worst decline in closing balances, skipped 31 winners and reduced total simulated net by ₹22,726.78. Neither approach came close to winning 80% of its trades.

The three strategies were chosen after examining these dates. Their historical profits helped determine which strategies to include. **The ₹36,991.11 result is biased by that choice.** It cannot establish future returns. No new dates were available beyond 30 September 2026.

## Try the same charts

Open **Research → Options → Can chart review reach 80% wins?** Each of the 112 charts shows only the morning observations. Choose **Keep** or **Skip** to reveal the date, original simulated outcome and the decision recorded in this study. **Next chart** advances to an unanswered chart. The running total adds the original net for each kept trade. Reloading clears the practice choices. These buttons have no connection to orders.

![Morning chart, decision and account comparison in the paper desk](chart-check.png)

## Where the gains and losses came from

The replay starts each method with ₹40,000 and covers 309 archived weekday sessions from 1 July 2025 to 30 September 2026. A win is a closed trade with positive net after estimated costs. Idle dates contribute zero. Drawdown measures the largest percentage decline from a previous peak in closing balances. Intraday losses can be larger.

| Rule | Wins / closed | Win rate | No trade | Standard net | Max drawdown | Five minutes late with 2× slippage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Three strategies combined | 58/112 | 51.8% | 197 | +₹36,991.11 | 26.6% | +₹10,398.18 |
| Combined with chart review | 27/51 | 52.9% | 258 | +₹14,264.33 | 11.9% | +₹5,490.05 |
| At least two agree | 9/18 | 50.0% | 291 | +₹600.49 | 9.2% | −₹2,025.64 |
| Combined excluding expiry sessions | 50/99 | 50.5% | 210 | +₹28,721.60 | 33.4% | +₹3,466.78 |
| Select by prior profits each quarter | 30/65 | 46.2% | 244 | +₹11,506.90 | 23.9% | −₹898.76 |
| V reversal alone | 19/39 | 48.7% | 270 | +₹10,428.32 | 20.8% | −₹276.41 |
| Reverse squeeze alone | 8/13 | 61.5% | 296 | +₹9,402.31 | 7.2% | +₹10,694.43 |
| Ridge regression alone | 42/86 | 48.8% | 223 | +₹12,176.74 | 21.9% | −₹3,156.29 |

- **Combining the signals.** The three rules produced 116 signal days. We skipped all four conflicts. Agreeing signals opened one simulated position. The average winner was ₹1,902.37 and the average loss was ₹1,358.26. That payoff difference explains how the combined rule made money while losing 54 times. Its first three months all lost money.
- **Chart review.** The review retained 51 trades with an average gain of ₹279.69 per trade, below ₹330.28 before review. The largest loss was ₹2,263.77. Five of 15 months lost money. To win at least 80% over those same 51 trades would require 41 winners. Keeping only trades where the two strategies agreed also failed to achieve that rate.
- **Why a chart can mislead.** The reverse squeeze bets on a reversal after a breakout. Requiring a move in the proposed direction before entry can eliminate precisely those trades. The review rejected all ten unopposed proposals involving that rule. Together they earned a simulated ₹6,173.92. We kept the original review decisions fixed.
- **A more realistic selection check.** Each quarter we ranked the 26 non-control methods in the [earlier study](WALKFORWARD.md) by net at double slippage using only completed prior quarters since January 2024. Each needed 20 earlier trades and positive totals at normal and double slippage. Up to three qualified methods could propose a trade. We used the same conflict veto. Removing the three best trades from this replay left −₹1,804.64. The method still uses previously examined dates.
- **The current bot.** The desk runs on Mondays and Wednesdays. It ranks six baskets by positive estimated profit. Its highest win score for a single call or put with positive estimated profit was 59.47% over 126 scheduled dates. An 80% score threshold would have produced zero such candidates. Restricting the combined experiment to the same weekdays yielded 35 wins in 69 trades, or 16 in 31 after review. These experimental signals do not replace the desk’s model.

## What was hidden

The [study code](../fno/chart_check.py) computes a V reversal, a reverse squeeze and a quarterly ridge signal using the [published definitions and training windows](WALKFORWARD.md). Each chart shows the proposed side, signal sources, days to expiry and nine observations at five-minute intervals from 09:20 through 10:00 IST. We used the same at-the-money strike selected at 10:00 for the full premium series. Each line shows changes relative to 09:20 divided by the starting index level, in basis points. A put reverses the index line. The premium change is doubled for visual comparison. This scaling is unrelated to the slippage test.

For the one-time review, dates and individual outcomes were hidden and the order was shuffled. The reviewer had already seen earlier studies of these dates, including aggregate results. A chart could be kept for sustained momentum, a recovery or a defended retest supported by the premium. Reasons to skip included adverse movement, a fading move, choppy prices, a single spike or missing data. The review could only retain or reject the original side. [All 112 decisions](../fno/chart_votes.json) were saved before the combined replay was scored. A fingerprint binds them to the ordered chart inputs. This reproduces the scoring of that review. A new ChatGPT session may make different subjective choices.

The desk has no GPT API integration. There was no real-time market connection, background agent, broker order or change to the trading rule. The existing [supervised live command](LIVE.md) remains separate.

## Uncertainty and execution

The win-rate difference was +1.16 percentage points. The paired 95% interval was −8.81 to +11.70 percentage points. For the net difference it was −₹53,424.13 to +₹7,530.17. We generated 10,000 paired histories by resampling blocks of five adjacent dates, wrapping at the end of the sample. Each pair used the same dates. These descriptive intervals do not account for picking the three strategies after earlier research.

As a separate check, 10,000 random subsets retained 51 of the 112 trades without replacement, in chronological order. Of these subsets 59.96% earned at least as much as the review, 48.47% won at least as often and 14.89% had a drawdown as small or smaller. This check compares the same realised fills. It does not model new trade paths or establish that the risk reduction will persist.

The [archive and costs](FNO.md) include a fixed 65 units, a ₹25,000 premium cap and ₹250 cash reserve. Each method checks affordability independently at entry. An expiry session is a date where the 10:00 chain lists a contract expiring that day. The selected contract always expires later. Standard entry is 10:10. A ₹1,500 gain or ₹1,250 loss triggers an exit at the next available five-minute checkpoint through 15:05. Gaps can cause larger losses. The delayed case starts at 10:15 with new trigger checks. Double slippage reprices the same fills from ₹0.50 to ₹1 per unit per fill. Historical last prices can be stale and do not establish fillable quotes.

## Reproduce the comparison

Use Python 3.12, Node 24 and the [pinned research dependencies](../fno/research-requirements.txt). Review the data source terms before downloading. Omit `--download` for an existing archive.

```sh
python -m pip install -r fno/research-requirements.txt
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python -m fno.chart_check --download
python -m fno.chart_check --cards --output out/fno/masked-charts.json
```

The first run rebuilds the earlier estimates and scores the recorded review in `out/fno/chart_check.json`. Compare against the [committed report](../fno/chart_check.json). The second command exports the shuffled chart inputs without dates, choices or outcomes.
