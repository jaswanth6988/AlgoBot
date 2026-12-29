# AlgoBot · Indian F&O paper trial

This is an experiment in NIFTY index options. The application can poll a real data feed, choose a position, simulate entry and exit, and save a private journal. The browser, worker and default terminal runner have no broker order route. A separate [supervised terminal command](LIVE.md) can submit a real order. See the [strategy lab](LAB.md) for the additional experiments. The weekly calendar, one planned entry, five-minute trigger checks and internet polling make this a slow intraday strategy. It does not do high-frequency execution.

## Run one session

Use **one** monitor per day. The browser desk on your own computer and the terminal runner share a journal. A hosted session has a separate journal. You do not need an OpenAI account for inference, a local language model, money in the simulated account or an API key for AI.

1. On a trading day after 07:00 IST generate a fresh INDstocks access token from the [INDmoney dashboard](https://www.indmoney.com/algo-trading). Check that market data is enabled. [INDstocks documents the daily expiry](https://api-docs.indstocks.com/faq). Keep the token out of chat, issues, shell arguments, CI and Git. Treat it as sensitive even though this application only reads market data.
2. Connect before 09:15 IST. Start **PaperDesk.cmd** on Windows or run `node paper/local.mjs` with Node.js 24 from the repository root on macOS or Linux. Open the printed address in a browser on the same computer. Alternatively, open an existing owner-private deployment. On **Paper desk**, press **Connect INDstocks**. The local tab sends the token over loopback to the Node process. The hosted tab sends it over HTTPS to the private worker. Both request market data from the broker over HTTPS. The worker uses it only for broker market data. The application does not write it to its journal, logs, URL or browser storage. Keep the tab visible, connected and the computer awake through 15:15. If you reload, enter the token again. **End session** is final for that day. The Journal tab can export the last 30 recorded sessions.
3. For a terminal session instead, install Python 3.11+ and [Node.js 24](https://nodejs.org/) and double-click **PaperSession.cmd** on Windows. On macOS or Linux run `python3 paper/run.py`. This option does not need a browser. A masked prompt pipes the token to Node. This process connects directly to the broker. Keep the terminal and computer awake. Restart the same command in the same folder to resume. Records are in `out/fno/paper/sessions.sqlite` and daily JSON snapshots. Do not run both modes to manage one position. Snapshot files may lag an interruption. Check the SQLite record before drawing conclusions.
4. A pre-open expiry response checks authorization. It cannot guarantee intraday access, a trade or accurate quotes. The market data adapter uses only GET requests for [expiries and instruments](https://api-docs.indstocks.com/contracts/), [option chains](https://api-docs.indstocks.com/utility/) and [completed candles](https://api-docs.indstocks.com/historicalData/). Errors never create a simulated fill. A terminal error, device sleep or invalid token requires attention. A stopped local process does no further work.

The local server listens only on `127.0.0.1` on a randomly assigned port. Use a trusted, single-user computer. Other processes on that computer can access the journal. Never publish, proxy or forward the local port. Stop monitoring before closing the terminal. For an offline copy containing only the bundled research, run `node paper/local.mjs --offline` and open `out/AlgoBot.html`.

The hosted worker requires a private identity provider that sets a trusted `oai-authenticated-user-id` header, a D1 database bound as `DB` and the migration in `paper/schema.sql`. Build it with `python paper/bundle.py out/worker/index.js`. Use an owner-only site. The database has one journal per date and is **not multi-user**. Never put this server behind a public listener that accepts a caller-supplied identity header.

## Reviewing results

Choose **Journal → Recorded sessions → Save review** to create a paper-only summary on this device. Historical options use their entire simulated journal even if a filter is active. No upload happens automatically. See [the review guide](WALKFORWARD.md#reviewing-a-paper-journal-in-chatgpt) for the fields and limits.

## Decision and execution rules

- Monday and Wednesday are eligible. Tuesday, Thursday and Friday observe only. No expiry-day position is allowed in a contract expiring that day. The nearest later expiry must be one to seven calendar days away. Weekends are closed. There is no hard-coded holiday feed. Missing fresh market bars prevent simulated entries on an exchange holiday. Special sessions are outside this protocol.
- Around 10:00 IST, calculate 14 features from the NIFTY path, volatility implied by option premiums, call/put differences, wing prices, expiry and morning acceleration. Compare buying an ATM call, put or straddle, a 100-point wide bull put or bear call spread with its short strike 100 points away, and a condor combining both spreads. The online model uses the 09:19 and 09:39 completed one-minute closes for the 09:20 and 09:40 references and the current 10:00 chain. The archive has labelled five-minute snapshots. Its exact sampling convention could differ.
- Each basket has regularised linear regression for estimated net rupees and logistic regression for a win score. Inputs are standardised on earlier dates and clipped at three standard deviations. Pick the highest positive predicted net. Skip if none qualify. Scores are estimates, not calibrated odds. Profit ranking does not require a minimum win score. A separate 80% threshold produced zero options trades in the original holdout.
- From 10:10 through 10:11 IST check each contract, the 65-unit lot, visible size and a maximum 2.5% entry spread. The original strike is fixed. Buy at the ask, sell at the bid, apply further adverse slippage, and reject the whole basket if any leg fails. Gross bought premiums including the slippage estimate cannot exceed ₹25,000. This cap is neither margin nor maximum loss. Margin and partial fills are not simulated. There is at most one basket per day.
- During market hours the runner requests observations about every 20 seconds. The model scores once. Each five-minute checkpoint can trigger a later simulated exit at a net gain of ₹1,500 or loss of ₹1,250. A trigger takes the next available checkpoint. Otherwise the time exit starts at 15:05. A gap can turn a target into a loss. If no close is available by 15:15 the position is unresolved. A missing exit is never credited. There is no catch-up entry after a missed window.
- The API chain does not provide an exchange timestamp per bid/ask. The runner checks response delay, a recent completed bar and positive contract volume before entry or exit. These are partial safeguards. They cannot guarantee a fresh, executable quote or simultaneous fills. Live broker access still needs validation with the user's own token.

## Historical evidence

The forward rule was selected within the ML family. The overall validation winner was a simple morning reversal, which subsequently lost ₹21,254.87. A simple momentum benchmark gained ₹9,612.46 in the original options test and beat the ML rule. Choosing it after seeing that result would reuse the test data. None of these results establishes a dependable edge.

| Experiment | Closed | Wins | Net after costs | Double slippage | Max drawdown |
|---|---:|---:|---:|---:|---:|
| Original Mon/Wed ML, 2 Jul 2025 – 23 Sep 2026 | 102 | 46 | ₹7,664 | ₹195 | ₹21,829 |
| Same model with the premium cap | 94 | 43 | ₹5,069 | −₹1,361 | ₹24,424 |
| Same capped rule through 30 Sep 2026 | 96 | 43 | ₹2,461 | −₹4,164 | ₹24,424 |
| Entry five minutes late, original dates with cap | 94 | 38 | −₹17,899 | −₹24,329 | ₹30,438 |
| Monthly refit, original dates with cap | 80 | 33 | −₹8,608 | −₹14,063 | ₹17,674 |
| Monthly refit and late entry | 80 | 29 | −₹27,191 | −₹32,647 | ₹33,935 |
| Tue/Thu/Fri, same original uncapped model | 178 | 55 | −₹66,372 | −₹79,168 | ₹66,372 |
| Daily futures ML | 104 | 54 | −₹28,274 | −₹41,791 | ₹1,03,306 |

The premium cap was added after inspecting the original holdout. The timing and retraining checks are exploratory. The two later eligible dates, 28 and 30 September, lost ₹1,428.35 and ₹1,180.05. The capped total is ₹16,032.25 gross less ₹6,941.47 in estimated charges and ₹6,630 in slippage. Of 126 dates, 30 were skipped and 96 closed. The mean was ₹25.63 per closed basket. The worst loss was ₹3,298.12. Removing the three best trades leaves a net **loss of ₹12,610**. The estimated win rate is 44.8% with a 95% Wilson interval of 35.2% to 54.7%. A 5,000-draw circular bootstrap of blocks of five eligible dates, including skips, gives a 95% range of −₹33,103 to +₹38,938 for total net. These intervals do not account for strategy selection, data quality or future regime changes.

### Protocol

Initial training runs through December 2024. Validation covers January to June 2025. Among methods with 20 or more completed validation trades and no unresolved positions, the score is the mean daily net less one standard error, including zero days. Refit on all eligible data before 1 July 2025 and evaluate later dates. The original comparison covers 14 options rules and 11 futures rules including simple directional, mean-reversion, spread, open-interest and ML variants. Separate sensitivity tests vary target and stop levels on other weekdays. None of the three alternative ML profit tests on those weekdays made money. The independent monthly experiment retrains only on data before the first of each test month.

For futures, use 16 features including same-contract returns, range, volume, open interest and calendar spread. Choose the nearest contract unexpired after the preceding close and simulate its next session from open to close. Warmup and missing same-series history remove windows near contract changes. Futures are research only.

Archive fills use last traded prices, which can be stale, plus adverse slippage of ₹0.50 per option unit per fill or one futures point. Double slippage reprices the same fills. It does not rerun triggers. No tick-level history, queue position, executable spread, margin return, daily mark-to-market funding or order rejection is inferred. The forward simulation additionally crosses the displayed spread. A constant 65 units and one present-day cost scenario are applied across dates. Historical contract lots and charges varied. Estimated charges include ₹20 per leg per executed side, exchange and regulator charges, GST, stamp duty and sell-side STT. See [INDmoney's pricing](https://www.indmoney.com/indstocks/pricing) and the exact assumptions in [paper.py](../fno/paper.py). This is deliberately conservative on brokerage and is not a broker bill.

### Data and verification

- [Futures archive](https://github.com/yashrajzzz/nifty50-FnO-eda/tree/df1f5108b03334e54a32a11e5212b9421475b5ee/data/raw) spans 1 Jan 2021 through 25 Sep 2026. Of 4,348 contract rows, 54 duplicates and 32 incomplete rows were removed. The 4,262 retained rows span 1,421 sessions, producing 1,379 eligible futures decisions.
- [Options archive](https://github.com/ArunAed7/nifty-orb-options/tree/4ca4cc3a123049a79dfce34cc0cdeb59b5e2b083/site/options-data) contains strike, expiry, minute, underlying and call/put last prices. One row represents one strike and expiry at a time, not one independent trade. The initial 911-date study has 34,948,281 rows from 2 Jan 2023 through 25 Sep 2026. It covers 365 Monday/Wednesday and 546 other dates. The original primary sample rejected 14 inconsistent spot dates and nine without an eligible expiry. The separate extension preserves the original data split.
- The sources are third-party archives. Pinned digests detect file changes and cannot authenticate the original observations. Five [separately archived bhavcopies](https://github.com/SantoshSrinivas79/NSE-FNO-Data-bank) matched all five selected near-futures OHLC records. All 100 sampled option observations were inside their respective daily ranges. This checks broad consistency only. It does not verify the intraday timestamps or the remaining rows. Review upstream data terms before downloading or redistributing prices.
- [Research on backtest selection bias](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551) motivates keeping failed comparisons visible. [Indian option risk premium research](https://www.sciencedirect.com/science/article/abs/pii/S1059056020301222) motivates testing option pricing and volatility features. Neither paper validates these trading rules.

### Additional data and cost tests

The [archive extension](../fno/extended.json) checked **496 more sessions** with 11,165,474 rows. The combined archive has 46,113,755 rows across 1,407 dates from 1 January 2021 to 30 September 2026. This total includes the two follow-up sessions and the September 29 observation day, counted once. There are no October–December 2026 options observations in this archive.

Of 493 earlier sessions in 2021–22, 197 fell on Monday or Wednesday. Only 95 passed the original feature checks. The other 102 failed due to inconsistent underlying prices or the absence of an eligible near expiry. An exploratory refit including eligible earlier dates had 317 training samples. On the original test dates this model made 90 trades, with 42 wins and ₹11,640.66 net. Doubling slippage gave ₹5,600.17. These dates had already been examined. The primary deployed model stays fixed. Including 28 and 30 September, the longer-history variant recorded 42 wins in 92 trades, ₹9,227.24 net, ₹3,056.85 at double slippage and ₹22,379.29 maximum drawdown. A five-minute entry delay instead produced a ₹15,375.33 loss. Excluding its three best trades leaves a loss of ₹5,843.71. The dashboard records the comparison model’s choice alongside each new signal, without taking a second position.

The [cost test](../fno/friction.json) recomputes all 102 leg round trips from the 96 closed paper baskets, holding the exit times fixed. They include 79 calls, 11 puts and six straddles. The other structures were evaluated but never chosen for a closed basket. Break-even slippage was about ₹0.686 per unit per fill. Increasing the estimate from ₹0.50 to ₹0.70 changed ₹2,460.78 profit into a ₹189.23 loss. The win count stayed at 43. This narrow cost allowance matters for live observations, where the simulated entry and exit must also cross the displayed spread.

## Reproduce the analysis

From the repository root with Python 3.11+, NumPy from requirements.txt and Node.js 24, run the following commands. The first download needs GitHub network access and hundreds of megabytes of free space. The archives are never executed. The full history is read from the local cache on later runs.

```sh
python -m fno --download
python -m fno.audit --download
python -m fno.latest --download
python -m fno.robustness
python -m fno.extend --download
python -m fno.friction
python -m fno.prepare out/fno/data out/fno/prepared.json
node paper/parity.mjs out/fno/prepared.json
python -m unittest discover -s tests -v
python -m fno.patterns
node --test tests/*.test.mjs
node paper/pattern-check.mjs
```

The versioned outputs are [original study](../fno/report.json), [later dates](../fno/latest.json) and [robustness checks](../fno/robustness.json). The checks compare JavaScript with Python decisions and settlement. Broker-shaped fixtures test the software without creating any historical results. A recorded paper session is separate evidence. A profitable day would not justify a switch to real capital.

## Morning pattern review

**The pattern filter lost money in replay and remains disabled for decisions.** The paper engine still selects the highest positive estimated net, checks premiums and liquidity at entry, and can skip the session. It records the pattern alongside the model choice. Futures remain research only.

### How to inspect a decision

Open **Patterns** or choose a date in the historical options journal. The solid line shows NIFTY’s move from 09:20. The dashed line shows the closest earlier morning. One basis point is 0.01%. The table below compares each basket’s estimated net and win score at decision time with a separate simulation of its outcome. The highlighted row is the model candidate. A later cap or liquidity check can prevent entry. The historical alternatives do not represent simultaneous positions.

The scanner checks nine spot samples at five-minute intervals through 10:00 IST. It labels 21 patterns. These include breakouts, failed breaks, V and inverted V moves, efficient trends, tight ranges, double tops and bottoms, pullbacks, breaks from compressed ranges, late impulses, staircases and opening reversals. The [quarterly comparison](WALKFORWARD.md) tests the ten directional pairs in both directions. The labels are descriptive and cannot authorize an order. Several labels can match. **Mixed** means no rule matched a complete path. A missing or conflicting sample prevents a pattern result. The rule thresholds are visible under **How each pattern is defined** in the app and in [patterns.mjs](../paper/patterns.mjs).

The archive uses the median underlying value at each labelled time, subject to the existing one-point consistency check. The forward desk uses exact one-minute closes immediately before each reference time, plus the 10:00 chain spot. If the first check falls in the 10:01 minute, the pattern uses the completed 09:59 close for the final sample. These sources may sample at different instants. Missing optional points disable only the pattern comparison. Missing mandatory model references still prevent scoring.

### Similarity test

[Pattern preparation](../fno/patterns.py) retained 198 complete, model-eligible Monday and Wednesday mornings from January 2023 through June 2025. Each reference contains changes in basis points and the net at double slippage for each closed, capped basket. For a new path, rank earlier mornings by root mean square difference across the eight moves from the 09:20 baseline. Select the closest 20 before inspecting outcomes. Require at least 15 usable outcomes for the candidate basket. Positive mean net at double slippage counts as support. There is no maximum distance cutoff. Even the closest match can be dissimilar.

The exploratory comparison used the same 126 test dates through 30 September 2026. The historical data had already been inspected. The pattern rules and choice of 20 matches need independent forward validation. No selection or tuning on a later period was performed here.

| Paper simulation | Dates passing filter | Closed | Wins | Net | Double slippage | Entry 5 min late |
|---|---:|---:|---:|---:|---:|---:|
| Original capped rule | 126 | 96 | 43 | ₹2,460.78 | −₹4,164.29 | −₹21,092.43 |
| Also require pattern support | 41 | 39 | 17 | −₹7,618.02 | −₹10,281.06 | −₹18,106.40 |

The late scenario reruns the premium cap and triggers starting with the 10:15 entry. The closed and win counts in the table describe normal timing only. Two dates with positive pattern support exceeded the cap at 10:10. Costs, time delays, missing market depth and the small sample remain material risks. Choosing the best-looking pattern after viewing these results would introduce selection bias.

### Verification and limits

The rebuild covered 1,407 archive dates and 46,113,755 option rows, plus 1,421 futures sessions. These rows include many strikes and times for each date. The original comparison contained 14 options and 11 futures rules. The regenerated journals, summaries, timing and friction studies matched the versioned results. Fitted coefficients varied by less than 0.000000000002 on the verification machine. The pattern archive is separate from those frozen files. Rebuild it with `python -m fno.patterns --download` and compare `out/fno/patterns.json` with [the bundled archive](../fno/patterns.json).

The seeded `node paper/pattern-check.mjs` test checks a million synthetic paths for directional symmetry and rejection of missing values. It measures software behavior only. Those paths contribute no training samples or returns. The broker adapter was exercised with fixtures. No live execution or profitability has been demonstrated.
