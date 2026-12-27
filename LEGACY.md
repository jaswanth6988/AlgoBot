# AlgoBot v1 · Legacy intraday tools

A five-minute, paper-only research bot for NIFTY 50, NIFTY BANK and SENSEX. It estimates whether to follow or fade an unusual intraday move, sets the simulated exposure, tracks a stop and a target, and can wait. It never sends an order.

**Current finding — stay in cash.** In the 2024–25 index replay, the learned model lost money on all three indices at the assumed 3 basis points per side. The stricter Guarded rule accepted no trades. No profitable strategy was established. See [the test record](RESULTS.md).

## Run on Windows

Install Python 3.11 or 3.12 with the Windows Python launcher. Download the repo ZIP, extract it and double-click **Legacy.cmd**. The launcher builds a virtual environment and installs NumPy. Pick 1 for a generated-data smoke test, 2 for the public history benchmark, or 3 for INDstocks NIFTY 50 paper monitoring. The first install and the benchmark download require internet access.

Equivalent PowerShell commands from the extracted folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m algo demo --open
.\.venv\Scripts\python -m algo benchmark --open
.\.venv\Scripts\python -m unittest discover -s tests -v
```

On macOS or Linux, use `python3 -m venv .venv` and `.venv/bin/python`. Commands below assume your environment is active. Run each from the repo root.

- **AlgoBot.html** opens offline. Choose an index and method, then filter the decision journal by date or side. Guarded shows skipped sessions too. The initial chart shows Ridge so you can inspect rejected ideas.
- **trades.csv** contains every completed comparison trade. Never add returns across methods or instruments as if they were independent.
- **Review.md** is a small aggregate report and a review prompt you can give to ChatGPT. Review before sharing. Nothing is sent automatically. NumPy fits a two-output ridge regression locally. There is no language model, API key or remote inference in the decision loop.
- Outputs are written under `out/<command>/`. Use a different `--out` per experiment to keep both runs.

## INDmoney data

Obtain a fresh access token from the [INDstocks API dashboard](https://www.indmoney.com/algo-trading). Enter it only in the hidden local terminal prompt. A process-level INDSTOCKS_TOKEN variable also works. Do not put the token in code, command arguments, messages or committed files. [Tokens expire at 07:00 IST the following day](https://api-docs.indstocks.com/faq/). The client allows four market-data GET paths and declines redirects. It never calls an account or trading endpoint.

```console
python -m algo watch NIFTY50
python -m algo watch BANKNIFTY --once
python -m algo watch SENSEX
python -m algo fetch NIFTY50 --start 2023-01-01 --end 2026-01-01
python -m algo fetch NSE_3045 --start 2024-01-01 --end 2026-01-01
```

The watcher resolves the [index master](https://api-docs.indstocks.com/instruments/), requests up to 730 calendar days for training in six-day pages and caches them by instrument and local date. Verify the resolved instrument and sample prices against the broker. A missing code aborts. The current session is rebuilt from closed candles roughly 12 seconds after each five-minute boundary. The program runs until the regular session ends or you press Ctrl+C. Launch it each trading morning. There is no background service, holiday calendar or real-time order protection.

The terminal prints the guarded paper state. Each line of `watch.jsonl` is a snapshot including unguarded comparisons. A restart can reconstruct earlier hypothetical fills. Repeated snapshots are not additional orders. An entry priced from a bar open is reported once that bar closes. Incomplete feeds suspend updates. Watch mode can remain in WAIT for long periods. Initial history retrieval can take minutes. An invalid token, API outage or holiday can interrupt the run.

For custom history use `python -m algo replay path/to/candles.csv --start 2024-01-01 --cost 3 --risk 25 --open`. Dates use IST. The fetch end is exclusive. Replay includes the start date and uses earlier sessions for training. Without a start it scores only after 120 eligible prior signals. Supply several years when possible.

CSV header must be `time,open,high,low,close,volume`. Timestamps are five-minute bar opens, e.g. `2025-01-02T09:15:00+05:30`. Naive timestamps are IST. Supply 75 rows per day in timestamp order from 09:15 through 15:25. Use zero volume for a price-only index. There is no interpolation. The importer rejects invalid or duplicate bars, and fetch reports excluded short sessions. Entirely absent dates cannot be detected without a trading calendar. Consecutive retained dates can span missing sessions.

## Options research

Record an actual expiry for the specified underlying. Replace the placeholders with verified broker values. Use one output folder per run and configuration. Confirm the lot size for that expiry and enter estimated all-in costs in rupees per order.

```console
python -m algo watch NIFTY50 --expiry YYYY-MM-DD --out out/capture
python -m algo options out/capture/CODE-YYYY-MM-DD-chains.jsonl --lot LOT_SIZE --fee RUPEES_PER_ORDER --budget MAX_PREMIUM_PLUS_FEES
python -m algo fetch EXPIRED_TRADING_SYMBOL --expired NFO --start YYYY-MM-DD --end YYYY-MM-DD
```

The [option chain](https://api-docs.indstocks.com/utility/) recorder saves quotes, available Greeks and open interest alongside the contemporaneous decision. The separate replay reads those snapshots. Guarded is the default. Use `--method Ridge` to inspect a hypothetical unguarded path. A long signal selects a call and a short signal a put, one lot only. The nearest eligible strike must be within 1% of spot, with spread at most 1.5% of ask and quoted depth on both sides for one lot. The premium plus two fees must fit the budget. It requires a pending signal seen before entry, then uses the first snapshot at or after the scheduled entry within 90 seconds. It marks the exit at an available bid on the same contract after the index exit is observed. Missing exits stay unresolved. Check every row in options.csv before interpreting results.

These snapshots cannot prove quote freshness, queue priority, market impact, execution or intervening price paths. Five-minute polling can miss a stop by a large amount. Contract OHLCV from the [expired historical endpoint](https://api-docs.indstocks.com/historicalData/) is a separate dataset. It cannot recover historical bid/ask or open interest. Do not treat an index point backtest as options P&L.

## Checks before drawing conclusions

Repeat with higher friction, compare different market regimes, and freeze the next hypothesis before collecting new observations. Use independently verified quotes, realistic charges and exchange lot sizes. No live connector test was performed with broker credentials. The tests use fixtures, generated data and sequential replay. There is no news feed, real-money execution, contract rollover or portfolio-level risk management.
