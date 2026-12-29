# AlgoBot order book

**Decision — keep this in paper research.** The experiment predicted some short-term price changes, but it lost money after paying the bid–ask spread on every sampled day. The desktop also fell behind at sustained load. This release has no broker order interface. No money moves.

## Start here

1. On Windows, extract the [repository ZIP](https://github.com/jaswanth6988/AlgoBot/archive/refs/heads/main.zip) and run **OrderBook.cmd**. Use Python 3.11 or 3.12 with Tk. The first launch installs dependencies. From an existing Python environment, install requirements.txt and run `python -m desk --depth`.
2. Click **Test feed**. A local WebSocket sends 7,500 generated five-level messages over 30 seconds. The app measures lag, records a temporary file and replays it through the Python estimator. Look for **REPLAY MATCHED**. The check includes closed trades, remaining position, P&L, count and classification accuracy. A test can end with open simulated risk. The controls above the book configure Connect only.
3. Use **Speed test** to measure local computation without socket or disk I/O. Both tests use synthetic data. Their prices, scores and fills have no financial meaning.
4. For observed Indian market data, synchronise the computer clock and verify a current equity or contract token with the broker. Open **Connect** between 09:15 and 15:10 IST on a trading weekday. Enter the INDstocks access token only in the local masked prompt. Do not paste a token into chat, source files or a command line. Use an account with the required market-data access. The app has no exchange holiday calendar.
5. **Stop session** flushes the recorder. A capture and a JSON summary go to `out/depth/`. Use **Replay** with the NDJSON file to repeat the decisions with the recorded limits. **Save results** exports a separate JSON summary. Keep these files private. An interrupted recording may only contain a prefix. Check the original summary for halts and unresolved exposure.

The [INDstocks price feed](https://api-docs.indstocks.com/Websockets/) uses a WebSocket handshake with an Authorization header. The app requests five levels for one NSE, BSE, NFO or BFO token. The default NSE:2885 is a protocol example. Confirm instrument identity and, for derivatives, the current expiry and lot size. The app cannot verify a lot multiple. Indices have no depth mode. The time in the depth envelope comes from the broker server. The [NSE full order book](https://www.nseindia.com/market-data/real-time-data-subscription) is a separate tick-by-tick product.

The reader expects the documented JSON depth format. It has been tested on a local socket and fixtures only. A live subscription, entitlements, TLS handshake and actual feed cadence remain unverified. The program runs only while open. It never reconnects silently after a failure. Every new connection starts a new experiment, including fresh limits.

## What the model knows

The model reads the best bid and ask, displayed quantities and up to five price levels per side. It computes a size-weighted midpoint, the imbalance of top quantities, rank-weighted depth imbalance and a smoothed estimate of net changes in displayed supply and demand. The latter is a proxy because a snapshot cannot identify trades, cancellations, lost updates or queue position.

An online logistic model uses the two imbalance features and the supply/demand change. When a midpoint changes, the program scores the immediately preceding forecast before updating weights. Unchanged midpoints do not contribute labels. The baseline predicts the direction that has occurred more often so far, with ties going up. The Brier score is the mean squared probability error. Lower is better. Neither the score nor the displayed up estimate is a probability of trading profit.

The hypotheses draw on [Gould and Bonart on queue imbalance](https://arxiv.org/abs/1512.03492) and [Cont, Kukanov and Stoikov on order flow](https://arxiv.org/abs/1011.6402). The thresholds below are experimental design choices. Those papers do not validate this implementation or its profitability.

## How paper fills work

- The model waits for 200 midpoint changes. A long plan requires an up estimate of at least 68%, positive flow and at least 25% top imbalance toward the bid. A short plan reverses those tests. Both require a spread of at most 4 bp. One basis point is 0.01%.
- The program models one position at a time. Default size is one unit, capped at ₹10,000 entry notional. Entry and exit each wait at least 50 ms for a later snapshot, using both the broker send and local receipt clocks. A buy crosses to the ask. A sale crosses to the bid. Quantity must fit entirely at the best displayed price. A missed entry is cancelled. Insufficient exit size leaves the position open.
- Exit plans follow a signal reversal beyond five percentage points from neutral, an adverse move of at least 10 bp, three seconds in the position, the loss limit or the 15:09 closing window. A one-second cooldown follows an exit. The session locks further entries at 50 closed trades or a ₹100 marked loss. An exit can lose more. These controls are simulated and reset on reconnect.
- An age or clock discrepancy above 50 ms blocks new entries and permits exits. Backwards time, a gap over three seconds, a tick older than 1,500 ms or more than 250 ms in the future, malformed data and recorder failure halt the session. Consecutive same-timestamp duplicate books are ignored. There is no sequence number to prove completeness.
- Each trade reports the signed midpoint move less half the entry and exit spreads and an assumed 3 bp per side. Use the cost setting for scenario analysis. Actual broker charges can differ. Market impact, actual brokerage and taxes, margin, constraints on borrowing or short sales, priority and partial fills are outside the model. End-of-file or disconnection never creates a fictitious exit. Realized P&L excludes any unresolved position.

## Historical check

[Source file](https://github.com/sstoikov/microprice/blob/master/CVX_20110301_20110331.csv) · [Session results](checks/cvx.json)

The public CVX quote file contains 521,261 rows. Its observed sessions run from March 1 to March 30, 2011. The script verifies Git blob `3e26c1c562903c3387456e86c24a86f0b1dce41d` after restoring the original CR line separators. It uses one-second US best quotes from 09:30 up to 16:00, starting at each day's first available row. Each day resets the model and simulates one share per trade. The final ten seconds allow exits only. This sampling makes a 50 ms delay at least one second in practice. There is no measured network delay in this dataset.

| Sample | Quotes | Midpoint changes | Accuracy | Baseline | Trades | After spread | After spread and 3 bp per side |
|---|---:|---:|---:|---:|---:|---:|---:|
| Initial 6 sessions | 140,334 | 48,278 | 60.17% | 50.85% | 300 | −$6.28 | −$24.97 |
| Later 16, unchanged rules | 374,195 | 129,043 | 59.78% | 50.88% | 800 | −$18.43 | −$68.08 |
| All 22 | 514,529 | 177,321 | 59.89% | 50.87% | 1,100 | −$24.71 | −$93.05 |

Total signed midpoint movement earned $3.18 before subtracting $27.89 of spread and $68.34 of assumed fees. Only 71 of 1,100 simulated round trips were profitable with zero fees. One was profitable at 3 bp per side. All 22 days hit the 50-trade limit. Forecasts continued throughout each day. No positions remained unresolved. The later sample is a chronological check on the same US stock and month. It gives no direct evidence for Indian instruments, full depth or achievable fills.

## Latency and reliability

These measurements used a shared Linux x86-64 environment reporting an AMD EPYC 7763, Python 3.12 and websockets 16. Timing varies with system load. The optional C++17 library handles the estimator. The rest of the pipeline includes Python, so the native build can be slower overall.

| 100,000 generated frames per stage | Frames/s | Median µs | p99 µs | Worst ms |
|---|---:|---:|---:|---:|
| [Native estimator](checks/native.json), validated inputs | 21,746 | 8.87 | 830.67 | 176.68 |
| Native estimator, JSON through decision | 12,646 | 20.15 | 1,303.70 | 119.26 |
| [Python](checks/python.json), validated inputs | 65,662 | 6.25 | 114.83 | 63.87 |
| Python, JSON through decision | 18,960 | 21.40 | 789.45 | 40.36 |

These are separate local runs. Input construction, network, broker, disk, GUI and exchange processing are excluded. A median says little about slow bursts. In the following tests, scheduling delay includes the local sender, socket and receiver. Live server age can also reflect clock skew. The app shows the latest 8,192 observations for rolling percentiles.

| Generated localhost traffic | Frames | Scheduled send to receive p99 | Outcome |
|---|---:|---:|---|
| [Initial run](checks/localhost-initial.json), 1,000/s for 120 s | 120,000 | 481.73 ms | Matched replay, motivated the 50 ms guard |
| [Guard enabled](checks/localhost-guarded.json), 1,000/s for 60 s | 60,000 | 1,043.10 ms | Matched replay, 20,567 late |
| Desktop at 1,000/s | Incomplete | — | Halted on stale input |
| [Desktop](checks/desktop.json), 250/s for 30 s | 7,500 | 349.26 ms | Matched replay, 1,380 late, one open position |

**The tested machine did not sustain low-latency HFT.** A replay match checks reproducibility only. A proper evaluation would collect licensed Indian depth over multiple sessions, benchmark under load on the target hardware, and measure broker and venue latency separately. Freeze rules before evaluating fresh days. Assess after-cost P&L, adverse fills, tail delays, missing data and unresolved positions before trusting a strategy.

## Reproduce locally

From the repository folder with dependencies installed, run the commands below. Download the upstream CSV separately for the historical check.

```sh
python -m ticks bench --frames 100000
python -m ticks bench --frames 100000 --python
python -m ticks.soak --seconds 30 --hz 250
python -m ticks.soak --seconds 120 --hz 1000
python -m ticks.sample CVX_20110301_20110331.csv
python -m ticks capture NSE:2885 --units 1 --cost 3 --delay 50
python -m ticks replay out/depth/YOUR_CAPTURE.ndjson
python -m unittest discover -s tests -v
```

Use Ctrl+C to stop a CLI capture. The CLI prompts for a token or reads INDSTOCKS_TOKEN from the process environment. Use the prompt on a shared computer. Never commit capture files or credentials.

The Python estimator works without a compiler. To compare backends, close the app and run **BuildFast.cmd** from an x64 Visual Studio developer prompt on Windows, or build on Linux with the following command. Restart and check the displayed backend. The optional binary is local and is excluded from Git. Windows launchers and packaging have not been exercised on Windows.

```sh
g++ -std=c++17 -O3 -Wall -Wextra -Werror -shared -fPIC ticks/native/book.cpp -o ticks/native/book.so
```
