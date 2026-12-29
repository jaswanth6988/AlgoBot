# AlgoBot · NIFTY F&O paper desk

The **paper desk** shows historical results, the current simulated position and a decision journal. The pattern explorer compares the morning NIFTY path with earlier sessions. The web desk and default terminal mode simulate all trades. [Setup, results and data guide](docs/FNO.md)

![AlgoBot paper desk with historical NIFTY options results](docs/paper-desk.png)

## Start the paper desk

Install [Node.js 24 LTS](https://nodejs.org/) or newer. No broker token is needed to explore the research.

- **Windows** — Extract the repository and double-click **PaperDesk.cmd**. Keep the terminal open.
- **macOS or Linux** — From the repository root run `node paper/local.mjs` and open the printed local address.
- **Offline copy** — Run `node paper/local.mjs --offline` and open `out/AlgoBot.html`. It includes historical research only. There is no feed or personal journal in this file.

On the desk, switch between options and futures, turn on **2× slippage**, or select **Drawdown**. Hover over the chart or use the arrow keys. Select a date in the options journal to compare the model’s six basket estimates with the later simulations. **Patterns** filters by price movement. **Research** compares strategies and lets you change simulated costs.

For forward **options** monitoring, connect on a trading day after 07:00 IST and before 09:15. Use a fresh INDstocks token only in the private connection dialog. Keep the tab visible and the computer awake. The separate terminal launcher **PaperSession.cmd** requires Python 3.11+ and Node.js 24 and shares the local journal. Run only one monitor. A hosted deployment has a separate journal.

## Execution modes

**Paper is the default.** `python paper/run.py` and `python paper/run.py --paper` both simulate orders. **PaperDesk.cmd** and **PaperSession.cmd** always use paper mode. They do not switch to real orders when you fund your account.

A separate supervised terminal command can submit **one real NSE NIFTY long option order** with linked price triggers after a budget check and typed confirmation. It requires a registered static IP and NSE F&O access. It has been tested only with a simulated broker. Cancellation and time exits require you to act in INDmoney. [Read the real-order limits and recovery guide](docs/LIVE.md).

## AI and strategy research

Ridge regression estimates net rupees and logistic regression scores wins. A nearest-neighbour comparison describes similar mornings. All inference is local to the application, with no GPT or external AI service.

**Research → Options → Can chart review reach 80% wins?** Try 112 shuffled charts and compare your choices with a one-time ChatGPT review. Combining three previously profitable methods won 58 of 112 simulated trades. Chart review kept 27 winners in 51 trades and reduced total net by ₹22,726.78. The three methods were chosen with hindsight. [See the selection test, costs and limitations](docs/CHART-CHECK.md).

**Research → Options → Did accuracy improve?** compares 96 probability models and 576 filters. The selected model predicted 50 of 90 historical outcomes correctly but missed 40 of 42 winners. Its filter lost ₹4,155.89. The paper journal now compares forecasts on the first 100 new eligible single-option trades without affecting orders. [See the accuracy study and ₹40,000 replay](docs/ACCURACY.md).

**Research → Options → AI and pattern tests** compares 28 approaches over 11 quarters. V-shaped reversals did best in this simulation. Moving the midpoint five minutes in either direction erased the gain. The added tree models lost money. [Review the assumptions, comparisons and limitations](docs/WALKFORWARD.md).

**Journal → Save review** builds a local JSON file for an optional second opinion in ChatGPT. Choose **Recorded sessions** for up to 30 recent paper sessions, or **Historical options** for all 126 simulation dates. Check the file before attaching it to a chat. Saving it sends nothing. Keep broker tokens, account details and databases private. [See the review format and an example request](docs/WALKFORWARD.md#reviewing-a-paper-journal-in-chatgpt).

**Research → Options → Strategy lab** compares 1,048,576 parameter settings across eight signal families. The selection winner lost ₹50,557.26 on later dates. Quarterly reselection lost ₹17,519.03. All experimental strategies remain separate from the order path. [Read the study and results](docs/LAB.md).

## Read the risk first

The capped options simulation closed 96 baskets with 43 wins. Net was ₹2,460.78 after estimated costs and −₹4,164.29 at double slippage. Maximum drawdown reached ₹24,424.35. The futures model lost money. A new test requiring support from similar mornings lost ₹7,618.02 over 39 closed baskets. Pattern matching is for comparison only. It does not change the forward rule. [Review the experiment](docs/FNO.md#morning-pattern-review) before interpreting a match.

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
