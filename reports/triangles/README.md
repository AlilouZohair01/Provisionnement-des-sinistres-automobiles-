# Step 2: development triangles and proposed eligibility

The cumulative and annual paid-loss triangles are built for all 146 insurer entities at each historical
cutoff. Signed adjustments are retained. All observed trajectories reconcile exactly, and independent
SQL calculations match the Python results. No models or final holdout scores have been calculated.

## What is a development triangle?

A triangle places accident years in rows and development ages in columns. Each entry describes payments
for that accident year at that age. Older accident years have more observed development than newer ones.

At 31 December 1997, the 1988 accident year has ten observed ages, while 1997 has only age 1. The unobserved
part must be forecast. **Blank means unknown at that date; zero means an observed payment amount of zero.**
Future cells are stored as nulls in the wide triangle, never zero-filled.

See the [worked triangle for entity 43](example_triangle.md). Every number there was observable by the
1997 cutoff. The corresponding future outcomes remain outside the training exports.

Two forms of the same history are useful:

- **Cumulative paid:** total paid so far; used by Chain-Ladder.
- **Incremental paid:** paid during that development year; used by regression and gradient boosting.

For a cumulative history of 100, 150, 140, the annual increments are 100, 50, -10.
They sum to 140. The negative adjustment is preserved, not replaced with zero.

## Proposed evaluation coverage

These counts result from the rules below. Eligibility is proposed for review, not a frozen final scoring
configuration. Final settings will be frozen before final evaluation in step 4.

| Cutoff | Evaluation horizon | Observed cells | Candidate target cells | Eligible targets | Excluded targets |
| --- | --- | ---: | ---: | ---: | ---: |
| 1994 | Calendar year 1995 | 4,088 | 1,022 | 876 | 146 |
| 1995 | Calendar year 1996 | 5,256 | 1,168 | 1,022 | 146 |
| 1996 | Calendar year 1997 | 6,570 | 1,314 | 1,168 | 146 |
| 1997 | 1998-2006 through age 10 | 8,030 | 6,570 | 6,570 | 0 |

Each fold retains all 146 entities. Counts overlap across folds and must not be added as unique source rows.
New accident years after each cutoff are outside that fold's forecast scope.

## Why are some earlier targets excluded?

At the end of 1994, the oldest accident year (1988) has reached only age 7. Predicting its 1995 payment
requires a 7-to-8 factor, but nobody in the training data has an observed 7-to-8 pair. Pooling insurers
cannot create that missing age history. The same issue affects age 8-to-9 at the 1995 cutoff and age
9-to-10 at the 1996 cutoff.

We therefore propose excluding the 1988 accident-year target for each of the 146 insurers in each earlier
fold, from **all three models' comparison**. No later outcomes were used to make that decision.
At the 1997 cutoff, the 1988 history provides observed age-9-to-10 pairs, so pooled support is available
for the final horizon. It is already fully observed and has no final-holdout target of its own.

## Proposed eligibility and support rules

The machine-readable record is [config/triangle_rules.json](../../config/triangle_rules.json).

1. Start from the complete, verified source and construct each training triangle using only observations
   with calendar year at or before that fold's cutoff.
2. Preserve all signed payments. Retain zero histories and do not exclude insurers merely for having
   zero or negative premiums. Premiums are absent from the initial feature plan pending availability review.
3. Assess each consecutive age transition using every observed pair for that insurer. Require at least
   one pair, a positive sum of starting cumulative amounts and a nonnegative sum of ending amounts.
   These conditions permit a finite, nonnegative volume-weighted factor; they do not establish stability.
4. If an insurer lacks valid support, use the same support check on pooled observed pairs across all
   structurally accepted insurers in the same fold. Include signed amounts without clipping or silently
   dropping pairs. The support tables record both sums and pair counts; no factors are fitted in this step.
5. A target is eligible only when every transition from its latest observed age to its target age has
   individual or pooled support. Apply the exact same target set to all three models.

For the final horizon, 1,355 of the 6,570 eligible cells require at least one pooled transition under these
rules. Eligibility does not guarantee accurate forecasts. In particular, multiplying a zero cumulative
balance by factors still gives zero; retaining these cases makes that limitation visible in later scoring.
Review stability and model behavior during walk-forward validation, not by looking at final outcomes.

## Metrics to use later

For each insurer, sum predictions and actual **incremental payments over eligible target cells**. Its
signed error is predicted minus actual. A positive error means overestimation.

- Portfolio error: 100 times the absolute sum of signed insurer errors, divided by total eligible actual payments.
- Signed portfolio bias: the same calculation without the absolute value.
- Aggregate insurer error: 100 times the sum of absolute insurer errors, divided by total eligible actual payments.
- If total actual payments are nonpositive, percentage measures are unavailable; currency errors remain reportable.

For the final holdout, actual outstanding payments must also reconcile to age-10 cumulative paid minus
the latest cumulative paid at the cutoff, for each covered trajectory. This scoring check belongs to the
later evaluation stage; no actual final-holdout amounts were summarized here.

Use unrounded portfolio error for portfolio selection and aggregate insurer error for insurer-level
selection. Break ties with the other metric, then simplicity. Keep one-year validation scores separate
from multi-year final-holdout scores. No target performance numbers are imposed.

## Where the results are stored

The same local database, `data/processed/claims.duckdb`, now includes the following tables. Matching CSV
extracts are in `data/processed/triangles/` for inspection and future portable reporting.

| Table / CSV basename | Purpose | One row represents |
| --- | --- | --- |
| `triangle_observed` | Training amounts: cumulative and incremental, with no future paid values | One observed cell at one cutoff |
| `triangle_cumulative_wide` | Familiar triangle layout with columns age_1 to age_10 | One insurer/accident year at one cutoff |
| `triangle_support` | Evidence for individual support, pooled fallback or unsupported transitions | One insurer/age transition at one cutoff |
| `triangle_eligibility` | Candidate target keys, inclusion decision and reason; no actual future amounts | One candidate target cell at one cutoff |
| `triangle_reconciliation` | Verification that observed annual payments sum to the latest cumulative balance | One insurer/accident year at one cutoff |

The `scoring_actuals_restricted` view calculates actual increments from the full source for later scoring.
Its name marks its intended use; it is **not a database permission barrier**. Model code must never use
its future amounts as features or training labels. No holdout actuals CSV was exported in this step.

This report folder contains:

- `README.md`: this explanation.
- `example_triangle.md`: an observed triangle to read alongside the explanation.
- `fold_summary.csv`: four rows summarizing the four cutoffs.
- `exclusions.csv`: 438 excluded candidate cells, each with its reason.
- `verification.json`: fingerprints, run details, reconciliation status and coverage.

The earlier intake reports are historical records of step 1. Their pending-eligibility labels remain
unchanged; the proposed decisions now live in the step-2 eligibility table.

## Rerun and check

From the project root in PowerShell, after intake:

```powershell
.\.venv\Scripts\python.exe scripts\triangles.py
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use small hand-worked triangles to check signed arithmetic, zeros versus unknown cells, pooled
support, unsupported ages, new-accident-year exclusion and invalid inputs. For several cutoffs, changing
or removing future-payment rows must leave training and eligibility outputs identical.

The production run additionally compares every observed cumulative/incremental pair with an independent
SQL calculation and checks that the staged source still matches the fingerprinted CSV.

## Remaining boundaries

The source reconstructs historical development from filings; it is not a set of independently archived
point-in-time snapshots for all earlier cutoffs. Premium availability and posted-reserve basis remain open.
No models, model settings or reserve comparisons have been finalized. Owner review of these proposed
rules is still needed before the final scoring configuration is frozen.
