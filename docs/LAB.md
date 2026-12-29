# Strategy lab · NIFTY options

**No robust profit emerged.** Premium confirmation ranked first during selection, then lost ₹50,557.26 on the next 306 market dates. Reselecting every quarter lost ₹17,519.03. All eight family winners had negative later net after removing their three largest winning trades. The experiments cannot place orders.

![Strategy lab comparing NIFTY signals on later dates](strategy-lab.png)

## What the AI does

The existing desk uses 14 features from index moves, premiums, expiry and the shape of the option chain. For each basket it fits ridge regression to net rupees and regularized logistic regression to the win indicator. It takes the highest positive estimated net, subject to the execution checks. The win score is an estimate, with no profitability guarantee. The [pattern comparison](FNO.md#morning-pattern-review) uses the 20 nearest morning paths in a frozen reference set. It is descriptive. No GPT, cloud inference service or external AI subscription is used.

The lab adds a separate ridge model for the *difference* in simulated call and put returns. It combines the 14 base features with five products of trend, premium, skew and absolute movement. It standardizes/clips using only the 2023 paired sample and penalizes all coefficients except the intercept. The other seven signal families are explicit rules. The lab never replaces the forward model.

## Method

- Source data is the original verified archive of 911 weekdays and 34,948,281 option rows. This search includes all weekdays. It differs from the Monday/Wednesday forward protocol. The older and extended archive rows are not additional tests here.
- Use 238 dates in 2023 to set bands, magnitude thresholds and the ridge model. Of those, 202 days have eligible outcomes for both long options. Calibrate each strength threshold from the absolute value of the signal. Do not refit thresholds using later dates.
- Select configurations on 367 dates from January 2024 through June 2025. Calculate later results on 306 dates from 1 July 2025 through 25 September 2026 only after ranking. Earlier studies examined these dates, so this is exploratory evidence. Selecting a new rule after inspecting these results would reuse the test period.
- Use only data through 10:00 IST. A positive direction buys an ATM call and a negative direction buys an ATM put at 10:10. Fade reverses the direction. Skip zero signals, missing data, invalid expiries, unavailable entries and debits over ₹25,000 including modeled entry slippage. No concurrent baskets.
- Each signal uses both follow and fade orientations and eight magnitude cutoffs from zero through the 70th percentile in ten-point steps. Four independent filters cover days to expiry, straddle premium divided by spot, premium change and absolute morning move. Each filter allows any observation, below median, at or above median, or the inclusive middle half of the calibration distribution.
- Combine four profit triggers (₹750, ₹1,250, ₹1,500, ₹2,250), four loss triggers (₹750, ₹1,000, ₹1,250, ₹1,750) and two time exits (13:30 or 15:05 IST). A trigger takes the next available five-minute checkpoint up to the time exit. A missing final exit is unresolved. It cannot earn a zero return.
- Reuse [the paper cost model](../fno/paper.py) with 65 units, brokerage, tax, statutory charges and ₹0.50 adverse slippage per unit per fill. Reprice the same fills at ₹1.00. Separately delay entry to 10:15, rerun the cap and triggers from the delayed entry, and report both slippage assumptions. The archive contains last prices. It cannot establish actual fills or reproduce live smart-order execution.
- Require at least 60 closed trades and at least ten in each six-month block for both timings, with no unresolved trades. Include idle days as zeros. The ranking score is the worst of the four scenario means per day minus one standard error for each scenario. Keep the highest-scoring setting per family. The quarterly test repeats this ranking on only the previous 18 months and sits out if the best score is non-positive.
- The eight families × two orientations × eight strength choices × four filters with four bands each × 32 exit choices give **1,048,576 parameter configurations**. Before varying exits there were 24,037 distinct call/put/skip sequences on selection dates. Overlap, discrete expiry values and sparse signals make many settings redundant. Of the original configurations, 181,024 met the activity rules and 1,019 scored above zero. Many trials share the same underlying trades.

## Results on later dates

| Signal family | Closed | Wins | Net | Double slippage | 5 minutes late | Without 3 best |
|---|---:|---:|---:|---:|---:|---:|
| Early move | 60 | 18 | ₹4,899.42 | ₹1,002.24 | ₹17,450.14 | −₹6,099.13 |
| Late move | 26 | 14 | ₹7,799.70 | ₹6,110.96 | −₹7,314.52 | −₹1,274.21 |
| Morning move | 68 | 20 | ₹4,713.63 | ₹296.81 | ₹19,884.70 | −₹6,790.34 |
| Acceleration | 39 | 16 | ₹4,361.43 | ₹1,828.32 | −₹937.30 | −₹4,050.89 |
| Wing skew | 110 | 45 | −₹14,951.90 | −₹22,096.56 | −₹25,677.93 | −₹27,295.60 |
| Parity gap | 59 | 16 | −₹14,321.99 | −₹18,154.16 | −₹8,449.73 | −₹26,696.57 |
| Premium confirmation | 129 | 31 | −₹50,557.26 | −₹58,936.08 | −₹46,170.41 | −₹66,065.76 |
| Ridge with interactions | 93 | 24 | −₹19,050.04 | −₹25,090.55 | −₹22,123.02 | −₹32,628.25 |

Early and late move use 09:20–09:40 and 09:40–10:00 spot returns. Morning move uses the full interval. Acceleration takes the second return minus the first. Wing skew compares equidistant out-of-the-money put and call prices, divided by the ATM straddle. Parity gap measures call minus put plus strike minus spot, scaled by spot. Premium confirmation multiplies the direction of the spot move by the signed change in the ATM straddle premium. The regression combines the base features and interactions described above.

Premium confirmation gained ₹67,119.11 during selection. Its later drawdown was ₹55,255.87. Quarterly selection closed 83 trades with 27 wins and lost ₹22,910.05 at double slippage. The quarterly test reuses the same configurations and dates. The 95% intervals in [the full report](../fno/lab.json) use 5,000 circular block resamples of five consecutive dates, including skips. These intervals omit multiple-testing bias, source error and changes in market conditions.

A separate descriptive check of the existing capped options journal through 30 September, retaining only the 90 closed calls and puts, gives ₹6,276.83 net, ₹431.20 with double slippage and ₹23,734.02 drawdown. Those are paper outcomes with checkpoint exits. Live order timing, partial fills, price limits and a user-defined budget can produce very different results.

## Reproduce

From the repository root install the Python requirements and run the following. The first command reads the pinned archives, verifies their digests and produces the report locally. The second uses a previously prepared archive if available. Either method is sufficient.

```sh
python -m fno.lab --download
# Or, after python -m fno.prepare out/fno/data out/fno/prepared.json
python -m fno.lab --prepared out/fno/prepared.json
```

Compare `out/fno/lab.json` with [the bundled report](../fno/lab.json). In **Research → Options → Strategy lab**, select a family to see both windows, settings, costs and sensitivity to timing. Open **Quarterly selection test** to see the date boundary for each choice.
