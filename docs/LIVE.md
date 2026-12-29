# Supervised INDstocks execution

**Paper mode is the default. The separate local live command can spend real money.** This implementation has only been tested with simulated broker responses. No funded account, real fill, Windows installation or broker-side exit was verified. Keep using paper mode. There is no demonstrated profit advantage.

## Modes

Run from the project root with Python 3.11+ and Node.js 24 or later. On Windows use `py -3` in place of `python` if needed. The launcher uses a masked daily-token prompt. Never supply a token in chat, source code, shell arguments or an issue.

| Command | Broker access |
| --- | --- |
| `python paper/run.py` or `python paper/run.py --paper` | Market data only, simulated fills. No account balance required. |
| `python paper/run.py --check` | Reads the profile and option buying power. Cannot verify trading permission or the registered IP. |
| `python paper/run.py --status` | Reconciles today's local live attempt with the broker's order and position books. No order writes. |
| `python paper/run.py --live` | Interactive review of at most one real NSE NIFTY long call or put smart order that day. Requires an explicit premium budget and exact typed confirmation. |

The browser, hosted worker, offline research file, desktop apps and PaperSession.cmd have no path to order submission. The live module is excluded from the browser and worker bundles. No mode is remembered. A future deposit cannot turn a paper session into a real one.

## Before considering real mode

- INDstocks requires an account enabled for NSE F&O, a valid daily token and a [registered static IP for order placement, modification and cancellation](https://api-docs.indstocks.com/Users/#static-ip-settings). Read-only checks can succeed without that IP. Broker and exchange restrictions still apply.
- Independently verify trading permission, session and holiday schedules, instrument, lot size, tick size and charges. The runner uses the local computer's clock in IST and has no exchange holiday feed. The broker can queue an off-hours order. Use a synchronized clock and a single trusted device and project folder. Keep INDmoney open separately.
- This is **supervised execution**. Be present through entry and exit. A pending DAY order may fill after the signal window. A linked stop or target may not activate or fill. Manage cancellations, the time exit, partial fills and unexpected exposure directly in INDmoney. Never place a duplicate sell without checking the position and pending exit orders.
- One bought option lot can lose the entire premium plus fees. Triggers are not loss limits. Do not use borrowed funds. The bot does not move money, request deposits or trade other products or exchanges.

## What the program does

1. During a Monday or Wednesday trial, start between 07:00 and 10:01 IST. The live launcher accepts a whole-rupee premium cap from ₹1 to ₹25,000. An empty budget cancels. The account must have positive verified option buying power. The entry check requires the premium plus a ₹250 cash reserve. This allowance is an estimate, separate from the premium budget. It is not a broker margin calculation.
2. Around 10:00 the original model evaluates six baskets. All-negative estimates, a missing signal window or any multi-leg winner leads to no real order. It never substitutes a runner-up. It can buy a single call or put. It cannot open short options, spreads, straddles, futures or stocks. Research and nearest-neighbour scores do not select real orders.
3. From 10:10 through 10:11 the program checks the contract identity, later weekly expiry, 65-unit lot, recent completed candles with volume, two-sided depth, 2.5% maximum spread, 5-paise price increment, quote bands, funds, existing orders in the contract and open derivative positions. Changed lots or incomplete checks stop entry. It displays the account suffix, contract, premium, quantity, order prices and linked triggers.
4. The exact typed confirmation is valid for 45 seconds within the same entry window. Enter alone declines. Checks run again. A higher ask or a drop greater than 0.25% invalidates the preview. Create an empty file named `out/fno/live/HALT` to block further submissions before dispatch. This file cannot recall a request in flight.
5. Before the only POST, SQLite records the intent in `out/fno/live/live.sqlite` using a unique trading date. The daily tag in the broker order book gives a second check. [Order remarks](https://api-docs.indstocks.com/normal_orders/#order-remarks) do not provide broker-side deduplication. Separate computers cannot share the SQLite lock. There is no automatic retry, even after a timeout, failed acknowledgement or rejection. Keep this private file in place.
6. The [smart order](https://api-docs.indstocks.com/smart_orders/) requests an INTRADAY DAY limit buy with a linked stop and target. The stop distance approximates ₹1,250 gross per lot, rounded down to a tick. Its sell limit is ₹0.50 below the trigger. The target distance approximates ₹1,500 gross per lot, rounded up, with its sell limit one tick (₹0.05) above the trigger. This follows the broker’s written target-limit validation rule. Its example uses a lower price, so confirm this detail with INDstocks before trading. A target can trigger without filling. These are price levels relative to the buy limit. Actual fills, fees and timing differ from the five-minute paper strategy.
7. The program reads the broker's order and position books. Acknowledgement alone never proves a fill. A confirmed open position with matching linked orders is checked every 20 seconds until 15:05 IST. A pending entry is checked for about 20 seconds before requesting manual review. Closing the terminal stops monitoring only. No automatic cancellation, replacement, separate closing sell or 15:05 square-off is sent.

## If something goes wrong

Open the broker's **orders and positions** immediately. Look for the daily tag `AlgoBot-NIFTY-YYYY-MM-DD` and the contract. Check the actual filled units, average price, pending parent and both linked exit prices. A stop activates only after successful parent execution. A gap can leave a triggered limit order unfilled. A parent outside circuit limits can become a GTT order. Cancelling a smart parent can also cancel its linked exit. Resolve any residual exposure with the broker.

Use `--status` on the same day for a read-only cross-check. A missing local record proves nothing about other devices. PENDING, REVIEW and OPEN require broker inspection. A timeout, a partial fill, an unexpected ID, mismatched quantities, a missing linked exit, or a network outage must never prompt a blind retry. The broker is the source of truth. The paper desk and its End session button cannot affect real orders.

## Test without an account

`node --test tests/live.test.mjs` uses an injected fake broker and clock, with no credentials or real trading requests. The suite covers insufficient funds, wrong permissions, missing data, quote changes, stale confirmations, partial fills, simultaneous attempts, restarts, unknown acknowledgements and linked exit reconciliation. These tests cannot verify the broker's production behavior.

References include [account and funds](https://api-docs.indstocks.com/Users/), [positions](https://api-docs.indstocks.com/portfolio_funds/), [orders](https://api-docs.indstocks.com/normal_orders/), [contracts](https://api-docs.indstocks.com/contracts/) and [smart orders](https://api-docs.indstocks.com/smart_orders/).
