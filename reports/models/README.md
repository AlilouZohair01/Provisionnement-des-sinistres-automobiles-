# Step 3: three baseline reserving models

This stage implements Chain-Ladder, linear regression and gradient boosting. Each model produces
annual payment forecasts for the same eligible targets in the 1994, 1995 and 1996 validation folds.
The runner does not fit the final 1997 model, read post-1996 payment values from the database, or
score forecasts against actual outcomes. Evaluation, tuning and the final freeze belong to step 4.

## What each model does

| Model | How it produces a forecast |
| --- | --- |
| Chain-Ladder | Estimates development factors from observed cumulative payments, then develops the latest cumulative balance forward |
| Linear regression | Learns a linear relationship between past-payment features and the next annual payment |
| Gradient boosting | Combines a sequence of small regression trees to learn nonlinear payment patterns |

Chain-Ladder's age-to-age factor is the sum of ending cumulative payments divided by the sum of
starting cumulative payments, using consecutive pairs observable at the cutoff. It uses the individual
insurer's factor when supported and otherwise the pooled factor from the same fold, under the step-2
rules. Every factor, pair count, numerator, denominator and fallback source is exported for review.
Unsupported transitions raise an error instead of silently using future data or a factor of one.

The production Chain-Ladder implementation is explicit Python so it preserves the project's signed-data
and pooled-fallback rules. A hand-worked positive triangle is independently checked against the installed
`chainladder` package's volume-weighted Development and Chainladder estimators.

## Regression training and features

Both regression models are pooled across insurers and use exactly the same observed training rows and
four features:

1. Target development age.
2. Accident year minus 1988.
3. Cumulative paid at the previous age.
4. Incremental paid at the previous age.

The response is the current age's annual payment increment. Training starts at age 2, because every
forecast concerns an existing accident year with at least age 1 already observed. Age-1 observations
supply lagged inputs; they are not regression response rows. This avoids introducing a separate
first-year payment prediction task that is outside the project scope.

Insurer identifiers, posted reserves, current incurred estimates and future payments are not predictors.
Premiums remain excluded pending evidence of availability at each historical cutoff. Both models
preserve signed responses and predictions. No logarithms, zero clipping or premium-based divisions
are applied. There is no insurer-level weighting or separate model for each insurer in this baseline.

Linear regression uses ordinary least squares with an intercept and a StandardScaler fitted only on
that fold's training features. Gradient boosting uses squared-error loss, 100 trees, learning rate 0.05,
depth 2, at least 10 samples per leaf, full-sample fitting and seed 42. These are initial settings,
not tuned or final choices. See [the settings file](../../config/model_settings.json).

API references: [LinearRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LinearRegression.html)
and [GradientBoostingRegressor](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.GradientBoostingRegressor.html).

## How recursive prediction works

Suppose the latest cumulative paid amount is 100 and the latest annual payment is 20. If the model
predicts the next annual payment as 15, the next step receives cumulative paid of 115 and prior annual
paid of 15. It does not receive the actual future payment, even if that value exists in the source.

Chain-Ladder similarly updates cumulative paid using each age factor; the difference between successive
cumulative forecasts is the annual forecast. Through age 10, these increments sum to the age-10 forecast
minus the latest observed cumulative amount. Multi-step behavior is tested on a small synthetic example;
the production baseline run only generates the one-year walk-forward forecasts.

## What the files mean

| File | Purpose |
| --- | --- |
| `scripts/models.py` | Model fitting, feature construction and recursive prediction |
| `scripts/run_models.py` | Verified baseline run across the three earlier cutoffs |
| `config/model_settings.json` | Explicit features, seed and initial model settings |
| `requirements-models.lock.txt` | Exact installed versions needed to reproduce this environment |
| `data/processed/models/validation_forecasts.csv` | One row per eligible insurer/accident-year/development-year/model/cutoff; includes lag inputs and their origin |
| `data/processed/models/chain_ladder_factors.csv` | Individual or pooled factor evidence, including unsupported transitions |
| `data/processed/models/*.joblib` | Nine saved fitted models: three methods at three cutoffs |
| `reports/models/coverage.csv` | Forecast coverage and negative-prediction/fallback counts by model and fold |
| `reports/models/run_manifest.json` | Settings, fingerprints, versions, training boundaries and run duration |
| `reports/models/tests.xml` | Machine-readable pytest results for the full test suite |
| `reports/models/reproducibility.json` | Evidence that a repeated production run produced identical forecasts and factors |
| `tests/test_models.py` | Arithmetic, package-reference, recursion, leakage and repeatability checks |

The database gains `model_validation_forecasts` and `model_chain_ladder_factors` tables.
These outputs contain predictions, not observed evaluation outcomes or model rankings. A negative
forecast is recorded and left visible for the later model review, rather than automatically clipped.
Saved models and detailed extracts stay under the ignored processed-data directory.

## Reproduce

From the project root, after intake and triangle construction:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.lock.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_models.py
```

The runner verifies the source fingerprint, matches the staged observed rows to the CSV and checks the
triangle-code/rules fingerprints against step-2 evidence. If triangle code or rules changed, rerun
`scripts/triangles.py` first. Results are regenerated on rerun; the original CSV is never modified.

## Interpretation and next step

These are reproducible baseline implementations, not evidence that one model is best. Sparse individual
factors can be unstable, zero cumulative balances remain zero under multiplicative Chain-Ladder, and
pooled regression can underfit small insurers or extrapolate poorly over a long horizon.

Step 4 will score the one-year validation forecasts, review and select settings on those folds, freeze
the shared scoring rules and configuration, and only then run the final multi-year holdout. SHAP and
the business recommendations follow the selected gradient-boosting model and evaluated results.

## Baseline run results

All three models cover the same 876, 1,022 and 1,168 eligible targets in the respective validation folds:
3,066 forecasts per model, or 9,198 prediction rows overall. No actual-payment errors or rankings have
been calculated in this stage. These counts confirm coverage, not accuracy.

| Cutoff | Negative Chain-Ladder forecasts | Negative linear forecasts | Negative boosting forecasts |
| --- | ---: | ---: | ---: |
| 1994 | 15 | 221 | 1 |
| 1995 | 22 | 403 | 1 |
| 1996 | 34 | 587 | 0 |

The frequency of negative linear forecasts is a material baseline limitation to investigate during
walk-forward evaluation. A negative increment can represent a signed adjustment, but its presence is
not automatically evidence of a realistic prediction. No clipping policy has been selected from these
diagnostics. Chain-Ladder uses pooled factors for 189, 204 and 215 target cells respectively.

The package-reference test may emit upstream NumPy deprecation warnings from `chainladder`; these do
not invalidate the numerical comparison with the pinned versions, but dependency upgrades must rerun it.

Verification: 20 tests passed, including saved-model reloads. A repeated production run produced identical
forecast and factor CSV fingerprints. The installed dependencies passed `pip check`.
