# Step 5 — reporting, insurer review and explanations

This step turns the frozen step-4 forecasts into reviewable results. It does **not** retrain models,
change settings or use SHAP to select a new model after seeing the holdout.

Open **[Auto_Claims_Dashboard.pbix](dashboard/Auto_Claims_Dashboard.pbix)** in Power BI Desktop for the
ready-to-use dashboard with imported data. The editable project is in `dashboard/`.

Previews: [portfolio](dashboard/previews/dashboard_portfolio_preview.jpg), [insurer review](dashboard/previews/dashboard_insurer_preview.jpg),
and [explanations](dashboard/previews/dashboard_explanations_preview.jpg). Use **View → Page view → Fit to page**
to fit the canvas to your screen; the screenshots include Power BI Desktop's editing controls.

## Folder guide

```text
reporting/
├── README.md                 Results and instructions
├── dashboard/               Final PBIX and editable Power BI project
│   ├── Auto_Claims_Dashboard.pbix
│   ├── Claims.pbip
│   ├── Claims.Report/
│   ├── Claims.SemanticModel/
│   └── previews/            Dashboard screenshots
├── shap/                    Feature importance and worked explanations
├── insurer_review/          Insurer comparisons and error chart
├── posted_reserves/         Posted-reserve review and comparability evidence
└── verification/            Analytical and dashboard check records
```

The dashboard's input CSVs remain in `data/processed/reporting/`, so its data connections
continue to use the same location. The folders above contain presentation and review outputs.

## What are we estimating?

We estimate the future payments outstanding at the **end of 1997**, for accident years 1988–1997,
through development age 10 (calendar years 1998–2006). This is a historical backtest against payments
that subsequently occurred. It is not a current reserve estimate, and it excludes any tail beyond age 10.
The portfolio here means the 146 source entities, including both groups and individual companies;
it is not asserted to be a deduplicated total for the whole US insurance market.

Amounts below are **USD millions**, using the source's Schedule P USD-thousands convention
(divide source payment amounts by 1,000). Posted reserves are kept in their original units separately.

| Model | Predicted outstanding | Actual future payments | Portfolio error | Aggregate insurer error |
|---|---:|---:|---:|---:|
| Gradient boosting | 17,010.36 | 15,618.03 | **8.91%** | 13.10% |
| Chain-Ladder | 17,348.77 | 15,618.03 | 11.08% | **11.67%** |
| Linear regression | -9,181.61 | 15,618.03 | 158.79% | 158.79% |

**Portfolio totals: use gradient boosting as the preferred result in this comparison.** Its forecast
exceeds the actual payments by USD 1,392.32 million. **Insurer review: use Chain-Ladder as the
primary benchmark**, with gradient boosting alongside it. Linear regression's negative portfolio
forecast shows its recursive extrapolation failure; it remains visible for transparency.
These are conclusions from this historical test, not guarantees for a different portfolio or valuation.

Portfolio error is `abs(sum(predicted - actual)) / sum(actual)`. Aggregate insurer error first sums
each insurer's future cells, then takes the absolute error of each insurer, then adds those errors
and divides by total actual payments. Overestimates and underestimates can cancel in the portfolio
metric. For gradient boosting, USD 653.55 million of absolute insurer error cancels when aggregated.
This is why the two uses have different preferred models. Percentages are undefined for a nonpositive
actual denominator; negative forecasts and actual increments are not silently clipped.

## Insurers requiring attention

The following are review priorities, not evidence of improper reserving. Figures are USD millions.

| Insurer | Actual | Chain-Ladder | Gradient boosting | Interpretation |
|---|---:|---:|---:|---|
| State Farm Mut Grp (1767) | 11,561.33 | 12,586.82 | 11,864.08 | Largest CL absolute error and largest difference between models; GB is closer here. |
| FL Farm Bureau Grp (4839) | 294.56 | 296.28 | 873.60 | Largest GB absolute error; CL is much closer. |
| New Jersey Manufacturers Grp (7080) | 481.05 | 494.11 | 209.41 | GB materially underestimates; CL is much closer. |

`insurer_review/insurer_review.csv` contains all 146 insurers, both forecasts, absolute errors and model differences.
The error chart shows large monetary contributors; it does not rank companies by financial strength.

## What SHAP tells us

SHAP splits each saved gradient-boosting prediction into a baseline plus four feature contributions.
A positive contribution raises the predicted payment above the baseline; a negative one lowers it.
It explains **the prediction**, not why the prediction is right or wrong.

All **6,570** future-cell predictions were reconstructed from the saved model and their original lag
inputs. The largest reconstruction difference was about **0.000000002 source units**. The baseline
is 8,608.748 source units per cell. Global importance, measured by mean absolute contribution, ranks:

1. Previous annual paid: 10,090.962 source units per cell.
2. Development age: 850.406.
3. Previous cumulative paid: 482.432.
4. Accident year: 22.890.

The three example panels explain the largest absolute GB forecast cell for each review case above:
accident year 1997, development lag 2. `shap/selected_explanations.csv` gives the baseline, contribution
sum and resulting prediction; `shap_cells.csv` contains all individual feature contributions.

The explainer uses the fitted trees' training-path counts as its background (`tree_path_dependent`).
Later forecast cells use earlier predictions as inputs. Those lag inputs are held fixed during each
SHAP explanation. Summing contributions reconciles the total forecast arithmetically, but does not
measure how changing an original observation would propagate through the entire recursive forecast.
Contributions are not causal effects, uncertainty intervals or independent effects when features correlate.
See the [official TreeExplainer documentation](https://shap.readthedocs.io/en/latest/generated/shap.TreeExplainer.html).

## Why posted reserves are not scored against our forecasts

All **146/146 insurers (100%)** have a matching `PostedReserve97_B` record. This value is repeated
across 100 triangle rows for each insurer; we keep it **once**, rather than summing the repetitions.

However, **0/146 records have a verified comparable basis**. We have not established the historical
1997 field's unit scale, expense coverage and accident-year/development-horizon alignment with our
future-paid target. Matching an insurer code and year does not settle these questions. Therefore we
show the original posted value and mark it noncomparable; we do not calculate a reserve gap,
coverage ratio or an adequacy conclusion.

The [original dictionary](https://casact.github.io/raw_package/reference/NAIC.html) identifies the
1997 field. The [current CAS catalogue](https://www.casact.org/publications-research/research/research-resources/loss-reserving-data-pulled-naic-schedule-p)
describes a newer `PostedReserve2007` field and its loss/expense scope. We do not silently transfer
all of those details to the older release. A future comparison requires documented compatible units,
valuation date, accident-year coverage, expense basis and tail horizon.

## New files and what they do

| File | Purpose |
|---|---|
| `dashboard/Auto_Claims_Dashboard.pbix` | Three-page Power BI dashboard with data loaded, model/insurer filters and refreshable imports. |
| `dashboard/previews/dashboard_*_preview.jpg` | Screenshots of the dashboard pages for a quick preview. |
| `verification/dashboard_verification.json` | Native Power BI refresh, KPI and filter checks, plus final PBIX fingerprint. |
| `insurer_review/insurer_review.csv` | CL/GB comparison for every insurer, with actual payments and errors. |
| `insurer_review/insurer_errors.png` | Largest monetary error contributors for the two recommended models. |
| `shap/shap_summary.csv`, `shap/shap_global.png` | Global feature importance for frozen GB predictions. |
| `shap/selected_explanations.csv`, `shap/shap_cases.png` | Three worked prediction explanations. |
| `posted_reserves/posted_reserve_review.csv` | One posted reserve per insurer, alongside GB forecast and actual; explicitly noncomparable. |
| `posted_reserves/reserve_comparability.json` | Matching coverage, comparability decision and evidence limitations. |
| `verification/verification.json` | Input/output fingerprints, saved-prediction reconciliation and SHAP additivity checks. |
| `dashboard/Claims.pbip` | Editable Power BI project entry point. |
| `dashboard/Claims.Report/` | Three report pages and their visual definitions. |
| `dashboard/Claims.SemanticModel/` | CSV imports, relationships, measures and data-folder parameter. |

The dashboard imports these files from `data/processed/reporting/`:

| Extract | Granularity and use |
|---|---|
| `Results.csv` | 438 insurer/model totals (146 × 3); KPI and comparison source. |
| `Timeline.csv` | Insurer/model/calendar-year payment totals; time chart source. |
| `Insurers.csv` | 146 unique insurer identifiers; shared insurer filter. |
| `Reserves.csv` | 146 unique posted-reserve records and comparability flags. |
| `Shap.csv` | 584 insurer/feature contribution summaries (146 × 4); explanations page. |
| `shap_cells.csv` | 6,570 full cell explanations for audit; not loaded into the dashboard. |

`scripts/build_reporting.py` builds and verifies the analytical outputs from the frozen results.
`scripts/build_powerbi.py` builds the editable report project. `requirements-reporting.lock.txt`
records the reporting environment; the original model lock and frozen evaluation remain unchanged.

## Refresh and use

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-reporting.lock.txt
.\.venv\Scripts\python.exe scripts\build_reporting.py
.\.venv\Scripts\python.exe scripts\build_powerbi.py
```

The second command verifies frozen source fingerprints before exporting. The third regenerates
report definitions and overwrites generated layout changes, so run it only when rebuilding the
supplied design. Open `dashboard/Claims.pbip` in Power BI Desktop and use **Home → Refresh** to load
the CSVs. If the project moves, set **Transform data → Edit parameters → DataFolder** to the new
absolute `data/processed/reporting` directory. Refresh reads local CSVs; it does not retrain models
or download data. Keep all sibling report/model directories together when moving the PBIP project.

The portfolio page defaults to GB and the insurer page to CL when no single model is selected.
Choose one model in the model slicer; the active-model card confirms which model supplies the KPIs.
Choose an insurer to inspect its forecast and annual payment pattern. Clear that filter to return
to the full portfolio. Filters are page-local. The explanations page always describes GB and has
its own insurer filter. A table total is recalculated in its total context; model forecasts are not
added across competing models. Percentages likewise use total monetary errors, not a mean of rows.
The model comparison table's `Error %` column is the aggregate insurer error, while its `Error`
column is the signed portfolio monetary error. The separate portfolio-error card shows net absolute error.

## Verification

The analytical build checks insurer totals against step 4, recomputes each saved GB cell prediction,
and checks that baseline plus SHAP contributions equals the prediction at cell and portfolio levels.
The frozen inputs' fingerprints and the output CSV fingerprints are recorded in `verification/verification.json`.
All **33 automated tests passed** (including four reporting checks). The upstream Chain-Ladder
package emitted 99 existing NumPy deprecation warnings; these did not fail the tests.
The reporting tests additionally verify that model and insurer fields import as text, that all
calendar-year amounts reconcile with insurer totals, and that posted reserves are deduplicated.
Native Power BI refresh and filter checks are recorded in `verification/dashboard_verification.json`.

