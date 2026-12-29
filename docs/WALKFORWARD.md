# NIFTY options · AI and pattern tests

**Keep the new strategies in research.** Of 28 methods, the V turn had the largest historical net. Shifting the midpoint five minutes changed the sign of its result. No method passed the one-sided 5% test after adjusting for the 28 comparisons. Changing the model or handing a journal to a language model cannot guarantee profitable trades.

Open **Research → Options → AI and pattern tests**. Inspect a strategy to see its full quarterly results. The lower table has independent controls for the strategy group and trading days. [All results in JSON](../fno/walkforward.json) include the cost and entry-delay checks, positive and negative results and the quarter boundaries.

![Quarterly model and pattern comparison with timing sensitivity](ai-pattern-tests.png)

## What changed

The [desk scanner](../paper/patterns.mjs) now recognises 21 named patterns plus a Mixed fallback. The 12 added labels cover double tops and bottoms, pullbacks, breaks after a tight range, late impulses, staircases and opening reversals. Each bullish or bearish rule uses nine NIFTY observations from 09:20 through 10:00 IST. These are mechanical definitions based on sampled prices. They cannot capture everything that happened between observations.

The [study](../fno/walkforward.py) runs ten directional pairs in both the ordinary and reversed direction, for 20 fixed rules. Each pair can choose one call or one put. An absent or conflicting signal skips. The two controls try a call or a put every eligible day. Six other methods evaluate machine learning. They predict the net outcomes of a call and a put at double slippage. The higher positive estimate wins. Ties and two non-positive estimates skip.

- **Ridge · base** uses the existing 14 decision-time features. This is a new two-output fit for the study. The production paper model still ranks six baskets with its original coefficients.
- **Ridge · patterns** adds the eight five-minute changes in basis points, ten directional indicators, range, standard deviation of the changes and signed movement divided by total travel. Both ridge fits use a penalty of 0.2 times the training count with an unpenalized intercept.
- **Nearest 40** averages the outcomes of the closest 40 training mornings in the 35-feature space. The existing desk's separate nearest-20 path display remains descriptive.
- **Random forest** and **Extra trees** each use 128 trees, depth at most five, a minimum of 25 training examples per leaf, 60% feature sampling and seed 237.
- **Four votes** requires at least four of those five models to choose the same side. All five share data and assumptions. Agreement may reflect shared errors.

### Selected results after estimated costs

| Method | Closed | Wins | Net | Double slippage | Five minutes late | Without three best |
|---|---:|---:|---:|---:|---:|---:|
| Ridge · base | 188 | 82 | ₹6,937.73 | −₹5,273.24 | ₹2,038.95 | −₹9,881.39 |
| Ridge · patterns | 255 | 106 | −₹29,987.70 | −₹46,550.43 | −₹37,110.88 | −₹45,028.06 |
| Nearest 40 | 240 | 97 | −₹19,374.78 | −₹34,963.28 | −₹32,644.79 | −₹35,937.74 |
| Random forest | 227 | 97 | −₹16,168.47 | −₹30,912.64 | −₹31,452.82 | −₹32,194.13 |
| Extra trees | 135 | 53 | −₹19,399.64 | −₹28,168.14 | −₹19,298.99 | −₹34,644.37 |
| Four votes | 70 | 27 | −₹18,741.27 | −₹23,287.90 | −₹16,632.60 | −₹30,216.37 |
| V turn | 94 | 45 | ₹29,141.20 | ₹23,035.64 | ₹17,394.17 | ₹13,994.73 |
| Fade · Squeeze break | 30 | 16 | ₹13,932.56 | ₹11,983.99 | ₹14,542.79 | ₹1,330.24 |

### How sensitive was the V turn?

A V recovery requires a fall of at least 10 basis points from 09:20 to 09:40 and a recovery of at least 10 basis points from 09:40 to 10:00. Both changes are measured relative to the 09:20 price. The inverted V reverses both signs. The test buys a call on the recovery or a put on the inverted V. There were 95 signals and 94 closed trades. Eight of eleven quarters were positive. Peak-to-trough drawdown was ₹15,172.59.

The 95% block resampling interval for total net spans −₹11,152.54 to ₹71,805.17, before accounting for selecting a winner. The adjusted p-value was 0.85563. The result could readily reflect chance.

After seeing these results, we checked five thresholds from 6 to 14 basis points and three midpoint times. At the original threshold, a 09:35 midpoint gave −₹11,290.30 and a 09:45 midpoint gave −₹324.04. All three variants still entered at 10:10. This is a different test from keeping the original signal and delaying entry to 10:15. The additional sensitivity checks reuse the same dates. They cannot confirm the original winner.

## Chronology and assumptions

1. Read all 1,407 dates from 1 January 2021 through 30 September 2026 in the [pinned third-party archive](FNO.md). Its 46,113,755 rows include multiple timestamps, strikes and expiries per date. Hashes verify the files against the repository's list. Price accuracy, freshness and actual fillability remain uncertain.
2. Use the 2021–2023 dates as initial history. Standardize from prior observations only and clip standardized inputs to ±3. Refit at each quarter start using all earlier dates with complete features and closed capped outcomes for both sides. The initial fit used 401 pairs, the final fit 993. The 2 May 2023 observations lacked confirmed exits and were excluded from training. An unresolved evaluation outcome would halt this study.
3. Evaluate all 676 dates from January 2024 through September 2026 in 11 non-overlapping quarters. Fifteen dates lacked usable inputs, including five incomplete paths, eight without a qualifying expiry and two inconsistent spot observations. Those dates stay in the timeline as skips. The separate Monday/Wednesday table restricts the evaluation to 270 dates while retaining the same fits. Previous studies used these dates, so this is exploratory evidence.
4. Use the same decision-time strike and nearest eligible weekly expiry across the timing checks. At 10:10 simulate one long 65-unit ATM option with a ₹25,000 cap on premium including entry slippage. Use the [existing costing and exit rules](../fno/paper.py), including brokerage, statutory costs and ₹0.50 adverse slippage per unit per fill. A ₹1,500 gain or ₹1,250 loss at a five-minute checkpoint triggers an exit at the next available checkpoint through 15:05. Larger losses are possible. No entry means no trade.
5. Double slippage reprices the same fills. The separate delayed replay starts at 10:15, rechecks the cap and restarts triggers. The report includes both combined. Historical last prices do not model depth, gaps between checkpoints, order queues or linked order behavior.
6. Resample five-date circular blocks 5,000 times using seed 1871. Include idle dates and use the same resampled dates for all strategies. Report individual percentile intervals. For a one-sided comparison with zero net, center each strategy's resampled totals on the observed total and divide by its bootstrap standard deviation. Compare each observed standardized total to the maximum across all 28 centered scores in each draw. This approximate adjustment covers this comparison only. It cannot remove bias from previous research, new sensitivity checks, nonstationarity or tiny samples.

## Reviewing a paper journal in ChatGPT

![Journal review showing win scores and realized simulated outcomes](review-brief.png)

**Save review** builds a local JSON file in the browser. No OpenAI API key or language model is needed for the bot or the export. The desk has no ChatGPT connection. A chat can review a file you choose to attach. It cannot see new sessions, monitor a local process or place orders through this file.

1. Go to **Journal** and choose **Recorded sessions** to review up to the latest 30 paper dates. The offline copy offers only historical research. Choose **Historical options** to review the complete 126-date simulation. The review ignores table filters so winning and losing trades remain together.
2. Select **Save review**. The file contains dates, allowed strategy names and patterns, sampled morning movements, estimates, costs, simulated results and counts of open or unresolved sessions. Only closed results with a known net enter performance. Old paper sessions can lack the double-slippage check. A null value means unavailable. The Brier score averages the squared difference between win score and observed win indicator. Lower scores are better on identical samples.
3. Inspect the file before attaching it. It excludes credentials, account and contract IDs, raw session logs and the live journal. Keep tokens, databases and raw logs private. A manual upload shares the chosen file with the service you select.
4. Ask for a review of outcomes, uncertainty and a test plan. One useful prompt is below.

> Compare the predicted and simulated returns of the closed trades. Check score calibration, fees, slippage, drawdown and the three largest wins. Identify missing data and overlapping pattern groups. Propose one specific paper experiment and a way to judge it using future dates. Do not submit orders.

In the historical journal, 96 closed trades had an average win score of 47.33% and a win rate of 44.79%. Their estimated net amounts summed to ₹31,200.57. The simulation realized ₹2,460.78 after costs, or −₹4,164.29 with double slippage. Removing the best three trades left −₹12,610.17. This is a separate Monday/Wednesday paper study with a different model and date range. The most useful next check is to freeze the existing rule, collect new simulated decisions before outcomes are known and measure this gap on those future dates.

## Reproduce the study

Use Python 3.12 and Node.js 24. The additional machine learning packages are optional and needed only for recomputing this research. Run in a separate virtual environment from the project root.

```sh
python -m pip install -r fno/research-requirements.txt
python -m fno.walkforward --download
```

Omit `--download` when the verified archive is already in `out/fno/data`. Compare `out/fno/walkforward.json` to [the bundled report](../fno/walkforward.json). The live module never loads these results.
