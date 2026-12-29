# AlgoBot · NIFTY F&O paper desk

**v4** adds a private web application, a local Windows runner, trained NIFTY index options and futures models, a paper journal and reproducible historical tests. No real orders can be submitted. [Open the setup, results and data guide](docs/FNO.md).

The capped options test closed 96 paper baskets with 43 wins. Estimated net was ₹2,461, falling to a loss of ₹4,164 with doubled slippage. Worst drawdown was ₹24,424. The futures model lost money. Use this build only to observe execution and measure out-of-sample performance.

**Local paper session on Windows** — [download the full ZIP](https://github.com/jaswanth6988/AlgoBot/archive/refs/heads/main.zip), extract it, install Python 3.11+ and Node.js 24, and run **PaperSession.cmd** on a trading day after 07:00 IST and before 09:15. Use a fresh INDstocks access token only in the masked local prompt. Keep the computer awake. The hosted application is owner-private and its journal is separate.

## Desktop and order-book research · v3

A local, native Python application for researching Indian equity and contract order books, comparing index signals and running a forward paper journal. It never routes broker orders. No GPT API, Docker or web server is required.

![Order book during a generated local feed test](docs/depth.png)

**Order book** opens a native market depth display with automatic paper entries, exits, loss limits and deterministic replay. The screenshot is a local connection test with generated data. The optional C++17 estimator has a built-in Python fallback. [Read the measured results, failure cases and research protocol](docs/ORDERBOOK.md) before interpreting any signal. The tested spread-crossing strategy lost money on every historical sample day.

## Start on Windows

1. Install 64-bit Python 3.11 or 3.12 from [python.org](https://www.python.org/downloads/windows/) with the Python launcher and Tcl/Tk.
2. [Download the ZIP](https://github.com/jaswanth6988/AlgoBot/archive/refs/heads/main.zip) and extract the entire folder.
3. Double-click **OrderBook.cmd** for the order book or **Start.cmd** for index studies. The launcher creates a virtual environment, installs NumPy and websockets and opens the desktop. Internet access is needed for the first installation.
4. Choose **Test feed** for a 30-second generated WebSocket test or **Speed test** for a CPU benchmark. Neither needs a token. **Replay** uses previously captured local depth. **Connect** is for INDstocks market data only. Keep the token on your computer.
5. For index studies, select a market. Click a method in **Performance** to compare its net return or drawdown with **All nights**. Move the pointer over the chart for daily values. Switch between the earlier selection period and the later holdout.

To build a local Windows executable, run **BuildWindows.cmd** after setup. Keep the full dist/AlgoBot folder together. The packaging recipe has not been tested on Windows. No prebuilt executable is distributed.

On Linux or macOS with Tk available, run from the extracted folder:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m desk --depth
```

## Index studies

![AlgoBot desktop running the NIFTY 50 holdout](docs/desktop.png)

- **Performance** starts offline with the bundled research summaries. The price histories come from third-party archives. Signals, costs and returns are simulated. No generated demo prices are used in these summaries.
- **Run a study** downloads the pinned one-minute GitHub archives, verifies their Git blob IDs and rebuilds five-minute candles. Previously checked files are cached locally and verified again. A changed snapshot fails closed. Rebuild to see prices and individual trade records. A new study can take a few minutes.
- **Session journal** shows daily realized returns for bundled summaries. Once a study completes, select a trade to see its times, exposure, rule and price move. The CSV button exports all methods for the current study, regardless of the date filter.
- **Forecast audit** compares the model with a moving majority-class baseline and shows how often predicted probabilities matched outcomes. It scores every eligible overnight forecast. The strategy win rate counts only executed paper signals.
- **Import a CSV** through Run a study. Use the exact header `time,open,high,low,close,volume` and 75 consecutive five-minute bar opens from 09:15 to 15:25 IST. Example timestamp format is `2025-01-02T09:15:00+05:30`. Use 0 if volume is unavailable. Include 20 earlier sessions for sizing and at least 180 for the model. Exclude today and future dates. The date range is inclusive. No interpolation or corporate-action adjustments are performed.
- **Saved runs** reopen by double-clicking. Settings, derived records and input fingerprints live in a local SQLite database in out/desk. The raw archive cache is in out/desk/raw. Nothing is uploaded by the app. Treat local records as private. Keep a backup before changing folders.

## Read-only INDstocks monitoring

Select one index, open **Paper monitor**, then **Connect locally**. Enter a current [INDstocks access token](https://www.indmoney.com/algo-trading) in the masked prompt only. Never post one in chat or add it to Git. It is held in memory and sent only to the broker's approved market-data paths. [Broker documentation](https://api-docs.indstocks.com/faq/) describes daily token expiry at 07:00 IST. Reconnect with a fresh token the next trading morning.

The monitor checks completed candles approximately once a minute while the app is open between 09:20 and 15:35 IST. The overnight strength rule is a forward **experiment**, not a live recommendation. It uses the fixed 3 bp cost and 25 bp sizing budget. Research controls do not change this forward record. Confirm the resolved index against the broker before interpreting anything.

- Connect before 15:05. A qualifying observation from 15:05 until just before 15:10 creates one pending plan. A missed plan stays missed.
- At or after 15:15 the 15:10 simulated entry can be read. The next session's 09:25 exit is recorded once that bar closes at 09:30. These are observed index bar opens, not executions.
- A missing prior confirmation or skipped exit session can leave a record in REVIEW. Acknowledge it to preserve an UNKNOWN return and allow new research. Unknown returns are not wins or zeroes. Stale or broken feeds halt the affected update. A later complete feed can reconstruct a scheduled price for an existing plan.
- Disconnect stops further polling. In-flight requests can finish. Restarting the app requires reconnecting. No background service runs while closed. Monitoring is limited to one index at a time. There is no exchange calendar, push notification service or live loss protection.

## Evidence

The [research notes](docs/RESEARCH.md) cover the experiments, assumptions, results and reasons to keep real money out. The [evaluation protocol](desk/freeze.md) is included. The application was exercised on a Linux test display. Broker calls were tested with fixtures only. There is no news ingestion, live trading or demonstrated net advantage.

```sh
python -m unittest discover -s tests -v
# Include the desktop test on Linux with a display
ALGOBOT_UI_TEST=1 python -m unittest discover -s tests -v
```

For the older CLI, opening-range experiments and option-chain recorder, see [legacy commands](LEGACY.md). Legacy.cmd retains the separate v1 demo. Its generated demo data is unrelated to the desktop research results.
