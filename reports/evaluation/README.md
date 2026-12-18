# Step 4: model evaluation results

**Status: completed.** Settings and target eligibility were frozen before the final forecasts were scored.
This is a historical educational analysis of payments through development age 10, not a current regulatory reserve valuation.

## Main result

- **Portfolio reporting:** Gradient boosting has the lowest final portfolio error.
- **Insurer-level review:** Chain-Ladder has the lowest final aggregate insurer error.
- **Linear regression is unsuitable in its present form for the multi-year reserve forecast.** It produces a negative total payment prediction.

These are retrospective recommendations under the agreed metrics. Choosing a winner after viewing this holdout does not provide a second, independent test of that chosen winner.

## Final holdout: the results

Valuation: **31 December 1997**. Outcomes: **1998-2006 payments on 1988-1997 accidents, stopping at age 10**.
All models use the same **146 entities and 6,570 eligible target cells**. There are 19,710 scored prediction rows.

| Model | Portfolio error | Signed bias | Aggregate insurer error |
| --- | ---: | ---: | ---: |
| Chain-Ladder | 11.08% | +11.08% | 11.67% |
| Gradient boosting | 8.91% | +8.91% | 13.10% |
| Linear regression | 158.79% | -158.79% | 158.79% |

Actual remaining payments total **15,618,034 source units**, approximately **USD 15.618 billion** under the Schedule P thousands-of-dollars convention.

| Model | Predicted payments (source units) | Signed error (source units) |
| --- | ---: | ---: |
| Chain-Ladder | 17,348,773.60 | +1,730,739.60 |
| Gradient boosting | 17,010,355.46 | +1,392,321.46 |
| Linear regression | -9,181,612.71 | -24,799,646.71 |

Amounts remain in the original source units in all CSV exports. Monetary conversions above use the documented Schedule P convention; the CSV itself has no unit label. Positive bias means overestimation; negative bias means underestimation.

![Final errors and payment totals](final_comparison.png)

## What the two error measures mean

For each insurer, first sum predicted and actual incremental payments across its eligible cells. Its error is predicted minus actual.

- **Portfolio error:** absolute value of the sum of insurer errors, divided by total actual payments, multiplied by 100.
- **Signed bias:** the same portfolio sum without the absolute value. It shows direction.
- **Aggregate insurer error:** sum of the absolute insurer errors, divided by total actual payments, multiplied by 100.

The last metric is not an unweighted average of individual insurer percentage errors, and it is not the sum of absolute cell errors. All models share the same actual-payment denominator. Percentages are unavailable when that denominator is nonpositive.

Errors can cancel between insurers. Gradient boosting has the better net portfolio result, while Chain-Ladder has less total absolute insurer error. That is why the two reporting decisions select different models.

## Validation and parameter selection

The candidate search was defined before scoring. It tested one fixed Chain-Ladder configuration, two linear configurations (with/without intercept), and four gradient-boosting configurations. Features, premium exclusion, signed-payment policy and eligibility remained unchanged.

Settings were selected separately within each model family by the **equal-weight mean aggregate insurer error across the three validation years**. The tie-breaker was mean portfolio error, then predefined candidate order. Fold percentages were averaged; errors were not pooled across years to exploit cancellation.

| Selected model | Mean one-year portfolio error | Mean one-year aggregate insurer error |
| --- | ---: | ---: |
| Chain-Ladder | 14.34% | 15.54% |
| Gradient boosting | 5.64% | 10.84% |
| Linear regression | 5.26% | 6.78% |

**Selected settings:** Chain-Ladder retains the step-2 factor and fallback rules; linear regression retains its intercept and fold-fitted scaler; gradient boosting uses 200 trees, learning rate 0.05, depth 2, minimum leaf size 5 and seed 42.

### Individual one-year folds

| Cutoff → outcome year | Model | Eligible cells | Portfolio error | Signed bias | Aggregate insurer error |
| --- | --- | ---: | ---: | ---: | ---: |
| 1994 → 1995 | Chain-Ladder | 876 | 11.39% | +11.39% | 12.85% |
| 1994 → 1995 | Gradient boosting | 876 | 8.45% | -8.45% | 14.03% |
| 1994 → 1995 | Linear regression | 876 | 2.64% | -2.64% | 4.87% |
| 1995 → 1996 | Chain-Ladder | 1022 | 16.18% | +16.18% | 17.55% |
| 1995 → 1996 | Gradient boosting | 1022 | 8.24% | +8.24% | 11.25% |
| 1995 → 1996 | Linear regression | 1022 | 3.23% | -3.23% | 4.68% |
| 1996 → 1997 | Chain-Ladder | 1168 | 15.45% | +15.45% | 16.23% |
| 1996 → 1997 | Gradient boosting | 1168 | 0.23% | +0.23% | 7.23% |
| 1996 → 1997 | Linear regression | 1168 | 9.93% | -9.93% | 10.80% |

Each earlier fold excludes 146 unsupported oldest-age targets, one per insurer, exactly as documented in step 2. The final holdout has no support exclusions. One-year validation and multi-year final results are different forecast tasks and must not be merged or interpreted as directly equivalent estimates of accuracy.

## Why linear regression failed in the final evaluation

Linear regression looked strongest on the one-year validation measures but failed on the longer recursive forecast. Its unconstrained linear predictions can become negative, and subsequent predictions use those forecast payment levels as inputs. The result here is an implausible negative net payment total for the portfolio.

There are **5,544 negative linear-regression cell predictions out of 6,570**. Negative adjustments are possible in the source, but that does not justify this portfolio result. The fitted linear baseline should not be used for this reserve estimate.

No clipping, exclusions or retuning were introduced after seeing the holdout. The result is retained as evidence that strong short-horizon validation does not guarantee reliable long-horizon recursion. A redesigned model would be a new experiment and could not treat this now-observed holdout as untouched data.

## Comparison with figures in the specification

| Model | Owner-reported portfolio / insurer error | This frozen run |
| --- | --- | --- |
| Chain-Ladder | 3% / 16% | 11.08% / 11.67% |
| Gradient boosting | 4% / 14% | 8.91% / 13.10% |

The owner-reported figures were not reproduced. Their original run manifest, entity selection and model settings were not supplied, so the exact cause of the differences cannot be established. This run includes all 146 structurally accepted entities, uses the logged pooled fallbacks and features, and selects settings using the recorded validation plan. Its logged values take precedence; the specification does not require any particular error percentage.

## Freeze and verification evidence

- Configuration frozen at `2026-12-12T16:46:21.592756+00:00`.
- Frozen configuration SHA-256: `12b371c7aa9a429134e219c16cd73e708dfd97469554bdb60f6cdf365ef3f9bf`.
- The freeze contains the source fingerprint, all settings and rules, software/code versions and the exact final eligibility snapshot.
- The final training data ends at 1997. Predictions are written before the final runner reads numerical 1998-2006 outcomes.
- All actual outstanding amounts reconcile to age-10 cumulative paid minus the cutoff balance, per trajectory.
- All predicted outstanding amounts reconcile to the forecast endpoint minus the cutoff balance.
- Independent DuckDB aggregation from the scored exports reproduces the Python portfolio and insurer error totals for validation and final results.
- Tests cover signed amounts, cancellation, denominator edge cases, common coverage, cutoff leakage, recursion and unrounded ranking.
- **33 tests passed.** The package-reference test emits upstream NumPy deprecation warnings; the pinned numerical comparison still passes.
- Frozen rerun produced identical prediction and scored-export fingerprints: **passed**.

## File guide

| File | What it contains |
| --- | --- |
| `README.md` | This explanation and the displayed results |
| `validation_candidate_metrics.csv` | All 21 candidate/fold results |
| `candidate_ranking.csv` | Seven candidate averages and their selection order |
| `validation_selected_metrics.csv` | Nine selected-model/fold results |
| `selection.json` | Selected settings and pre-holdout validation fingerprints |
| `final_portfolio_metrics.csv` | Three final model results |
| `final_insurer_results.csv` | 438 insurer/model rollups with signed and absolute errors |
| `final_manifest.json` | Frozen-run hashes, coverage, reconciliation and recommendations |
| `final_comparison.png` | Figure above |
| `tests.xml` | Test-suite evidence |

The original evaluation plan is `config/evaluation_plan.json`; the immutable experiment snapshot is `config/frozen_evaluation.json`. Earlier step-2/step-3 files remain historical records; the frozen snapshot is authoritative for this final run.

Detailed cell-level validation and final predictions, actuals and errors are in `data/processed/evaluation/`, along with the final fitted `.joblib` models and Chain-Ladder factors. Database tables are `evaluation_validation_cells`, `evaluation_final_cells`, `evaluation_final_insurers` and `evaluation_final_portfolio`. The detailed validation export contains all candidates, so filter candidate and cutoff before using it.

## Reproduce the frozen result

From the project root in PowerShell, with the source and database present:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.lock.txt
.\.venv\Scripts\python.exe -m pytest -q --junitxml=reports/evaluation/tests.xml
.\.venv\Scripts\python.exe scripts\run_evaluation.py final
.\.venv\Scripts\python.exe scripts\report_evaluation.py
```

The original execution order was `validate`, then `freeze`, then `final`. With a freeze present, retuning and replacement of the freeze are refused. Final reruns require the same code, packages, source, eligibility and predictions; changed experiments need a separate documented evaluation design.

## Limitations and the next step

- Three validation years provide limited evidence, and their horizons are shorter than the final multi-year task.
- The source is a selected historical research sample with reconstructed development histories, not a real-time archive of every earlier valuation or the entire U.S. motor market.
- The premium feature remains excluded. This is a point-forecast comparison without uncertainty intervals or a tail beyond age 10.
- Posted reserves have not been treated as comparable targets; their unit, expense, reinsurance and horizon checks remain for the reporting stage.
- SHAP, detailed insurer interpretation, the posted-reserve comparison and the Power BI dashboard are step 5.

Recommendations describe this frozen historical experiment; they are not a guarantee of performance on a new portfolio.
