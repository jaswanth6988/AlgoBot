# Can a second model improve the bot’s decisions?

**The new forecast got six more outcomes right, but trading on its scores lost money.** The order logic remains unchanged. The paper desk now records the two forecasts side by side so future results can be checked without risking money.

Open **Research → Options → Did accuracy improve?** to review the results, change execution assumptions, inspect each of the 90 trades or compare all 96 models on the earlier data.

![Historical accuracy and simulated account comparison](accuracy.png)

## What the percentages measure

The comparison covers the 126 archived Monday and Wednesday sessions from 2 July 2025 to 30 September 2026. The original capped simulation skipped 30 sessions and closed 96 baskets. This study covers the **79 calls and 11 puts**. It omits the six straddles, which explains why the original net below differs from the [full paper strategy](FNO.md).

**Forecast accuracy** counts correct predictions on the same 90 trades. We label a score of at least 50% as a predicted win. The observed outcome is a win only if the trade earns money after costs. The Brier score averages the squared difference between the forecast probability and the actual outcome, coded 1 or 0. Smaller errors are better.

| Forecast | Correct | Accuracy | Winners identified | Brier score |
| --- | ---: | ---: | ---: | ---: |
| Original logistic regression | 44/90 | 48.9% | 12/42 | 0.2494 |
| Fixed gradient boosting | 50/90 | 55.6% | 2/42 | 0.2561 |
| Equal average of all 96 | 48/90 | 53.3% | 1/42 | 0.2523 |
| Quarterly selection and refit | 43/90 | 47.8% | 0/42 | 0.2677 |
| Always predict a loss | 48/90 | 53.3% | 0/42 | — |

The gradient boosting model called a loss 88 times. It beat the simple always-loss guess by two correct outcomes. The estimated change from the original was +6.7 percentage points, with a paired 95% interval of **−4.7 to +17.2 points**. That range includes a deterioration. Probability error increased by 0.0067, with an interval of −0.0087 to +0.0240.

**Trade win rate** counts only trades kept by each filter. The original bot chooses a position using estimated net profit. A filter can skip that choice. A separate selection step set the fixed filter’s minimum score at 40%, which is why it kept 61 trades even though the forecast crossed 50% only twice.

| ₹40,000 simulation | Wins / taken | Win rate | Net after costs | Ending cash | Max drawdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original singles | 42/90 | 46.7% | +₹6,276.83 | ₹46,276.83 | 46.0% |
| Fixed gradient boosting | 28/61 | 45.9% | −₹4,155.89 | ₹35,844.11 | 48.7% |
| Equal average | 38/81 | 46.9% | −₹2,369.02 | ₹37,630.98 | 53.4% |
| Quarterly selection and refit | 22/51 | 43.1% | −₹8,002.07 | ₹31,997.93 | 43.5% |

The fixed filter skipped 14 winners and 15 other trades worth a combined **+₹10,432.72**. The estimated change in net has a paired 95% interval of −₹34,290.44 to +₹10,640.26. The original result is fragile too. Removing its three largest gains leaves a loss of ₹8,794.12. Drawdown measures the largest percentage decline from a previous peak in closing balances and misses losses within a session.

| Execution assumption | Original singles | Fixed filter |
| --- | ---: | ---: |
| Standard | +₹6,276.83 | −₹4,155.89 |
| Double slippage | +₹431.20 | −₹8,117.89 |
| Entry five minutes later | −₹17,838.01 | −₹17,030.25 |
| Both changes | −₹20,206.81 | −₹18,455.15 |

We used a fixed 65 units, a ₹25,000 premium cap and a ₹250 cash reserve. Each replay rechecks cash after each session. The standard entry is 10:10 IST. Five-minute checks can trigger an exit at the next available checkpoint after reaching +₹1,500 or −₹1,250, with a time exit at 15:05. Actual losses can exceed the trigger. Double slippage reprices the same fills from ₹0.50 to ₹1 per unit per fill. Delaying entry keeps the signal and strike fixed and starts exit checks at 10:20. [Data and cost assumptions](FNO.md) include limitations of last traded prices and fixed historical fees.

## How the choices were made

1. We checked 913 dates against the [pinned archive](FNO.md), starting in January 2023. Each of six quarters from January 2024 through June 2025 used earlier observations for training. The original model selected candidates on 144 Monday and Wednesday dates. It closed 70 single-option trades in this selection period.
2. We fitted separate call and put models using earlier closed, premium-capped outcomes for each side. Eight methods used four sets of inputs and three training histories, giving 96 combinations. Methods included two logistic penalties, linear discriminant analysis, Gaussian naive Bayes, nearest neighbours, random forest, extra trees and gradient boosting. The inputs described underlying movement, the option chain, both together or both with interactions. Histories used all available weekdays since January 2023, the previous 240 usable sessions or Mondays and Wednesdays. Training data determined the feature scale. Inputs were clipped at three standard deviations.
3. We ranked probability forecasts by Brier score. Separately we tried six minimum scores from 35% to 60% in five-point steps for each model. Of 576 filters, 282 retained at least 30 trades and at least half the baseline count under each execution assumption. They produced 266 distinct standard trade sequences. We ranked them by the smallest lower bound of the 95% Wilson win-rate intervals across the four scenarios. Ties favoured higher worst-case net, then original grid order.
4. Both selections favoured gradient boosting with eight option-chain and calendar inputs, trained on all available weekdays. Its filter retained 44 earlier trades and earned ₹5,290.50 against an unfiltered loss of ₹13,727.23. We froze the choice and fitted the model through 30 June 2025. We verified each subsequent single-option result against the original journal.
5. We also tried averaging probabilities and repeating selection and training at the start of each of five later quarters. These follow-up checks were exploratory. Quarterly rankings used only earlier forecasts and outcomes. Both kept the original underlying decisions fixed.

The paired intervals use 10,000 circular resamples of blocks of five consecutive decision dates, retaining skipped dates. They resample realised differences with both methods on the same dates. They do not reproduce model selection, simulate new account paths or correct for repeated use of these historical dates in other studies. **No fresh market dates were available to validate the result.** These estimates cannot establish a repeatable profit or a daily income.

## Check new sessions

In the running paper desk, **Journal → Recorded sessions → Forward accuracy check** compares the first 100 eligible closed calls and puts after 30 September 2026 with valid paired forecasts. The paper session records the extra score after the original choice and contracts are fixed and before entry. It never reconstructs forecasts for old trades. The comparison excludes unresolved sessions, multiple legs and unmatched forecasts. It counts missing pairs separately. It reads the saved journal beyond the latest 30 sessions shown on screen.

The local model uses no GPT API, sends no data to ChatGPT and cannot place or change orders. There is no automatic promotion after 100 trades. Data accumulates only when the paper runner or connected paper desk runs. The offline HTML contains historical research only.

## Reproduce

Use Python 3.12 and the research dependencies. Review the upstream archive terms first. The initial download requires network access. Omit `--download` to use the existing cache.

```sh
python -m pip install -r fno/research-requirements.txt
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python -m fno.accuracy --download
```

The command writes `out/fno/accuracy.json` and `out/fno/observer.json`. Compare them with the [checked-in results](../fno/accuracy.json) and [fixed model](../fno/observer.json). The [research code](../fno/accuracy.py) checks date boundaries, affordability and agreement with the historical journal. To compare JavaScript inference with the Python scores on all 90 trades, run the following from the project root with the same cache.

```sh
python -c "import json, pathlib, fno.accuracy as a; p=pathlib.Path('out/fno'); (p/'parity-all.json').write_text(json.dumps(dict(options=a.collect(p/'data'))))"
node paper/parity.mjs out/fno/parity-all.json
```
