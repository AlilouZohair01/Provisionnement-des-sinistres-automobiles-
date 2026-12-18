# Auto insurance claims reserving

Historical, educational analysis of U.S. private passenger auto liability/medical losses.
Valuation: 31 December 1997. Accident years: 1988-1997. Horizon: development year 10.

## Current milestone

Step 6 handover is delivered as **v1.0.0-rc1**. Start with the
[handover guide](reports/handover/README.md) for setup, an offline rerun, the five-minute walkthrough
and the acceptance checklist. All 33 tests passed and the frozen analytical rerun took about 25 seconds
on the current computer. Remaining specification checks are recorded explicitly; owner acceptance is pending.

Steps 1-4 cover verified intake, development triangles, model implementation, validation-based
settings selection and the frozen final evaluation. Step 5 adds insurer review, SHAP explanations,
posted-reserve comparability checks and Power BI reporting. The [reporting README](reports/reporting/README.md)
explains the results, new files, dashboard and refresh instructions. Earlier reports document the
[intake](reports/intake/README.md), [triangles](reports/triangles/README.md) and
[baseline models](reports/models/README.md).

## Step 4: evaluation results

The final 1997 evaluation uses 146 insurers and 6,570 future payment cells per model. Gradient boosting
has the lowest portfolio error (8.91%); Chain-Ladder has the lowest aggregate insurer error (11.67%).
The linear baseline fails over the multi-year horizon, with a negative total forecast and 158.79% error.
The [results README](reports/evaluation/README.md) explains the difference between these measures,
the validation folds, parameter selection and the failure of the linear forecast.

Settings and eligibility were frozen before final outcomes were read. The original stages were
`validate`, `freeze`, then `final`; the existing freeze prevents retuning this same experiment.
To reproduce the frozen results and regenerate the report:

```powershell
.\.venv\Scripts\python.exe scripts\run_evaluation.py final
.\.venv\Scripts\python.exe scripts\report_evaluation.py
```

## Step 5: portfolio and insurer reporting

The [reporting README](reports/reporting/README.md) explains the two uses: gradient boosting for
portfolio totals and Chain-Ladder as the insurer-review benchmark. SHAP explains all 6,570 saved
gradient-boosting forecast cells. Posted reserves match all 146 entities but have no verified
comparable basis; no reserve-adequacy conclusion is drawn from that field.

Open the ready-to-use [Power BI dashboard](reports/reporting/dashboard/Auto_Claims_Dashboard.pbix).
The editable dashboard project is [Claims.pbip](reports/reporting/dashboard/Claims.pbip).
It contains portfolio, insurer and explanation pages with local CSV imports.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-reporting.lock.txt
.\.venv\Scripts\python.exe scripts\build_reporting.py
.\.venv\Scripts\python.exe scripts\build_powerbi.py
```

The first build regenerates analytical outputs. The second regenerates the Power BI project layout.
Open the project in Power BI Desktop and refresh to load the CSVs. See the reporting README before
moving the project or replacing manual layout edits.

## Step 3: baseline models

The model code implements Chain-Ladder with pooled fallback, linear regression and gradient boosting.
Regression forecasts advance one year at a time, feeding predictions into subsequent lagged inputs.
All three methods forecast the same eligible cells. The
[step-3 README](reports/models/README.md) explains the methods, features and every new file.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.lock.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_models.py
```

## Step 2: build development triangles

The [triangle script](scripts/triangles.py) arranges each insurer's payments by accident year and
development age for the 1994, 1995, 1996 and 1997 cutoffs. It calculates annual payments, keeps future
amounts out of training exports, checks the arithmetic and records which target cells have the required
development support. It preserves valid signed adjustments and produces proposed eligibility decisions.

```powershell
.\.venv\Scripts\python.exe scripts\triangles.py
```

For a concrete example, open the [1997 triangle for entity 43](reports/triangles/example_triangle.md).
Blank future entries are unknown at the cutoff, not zero payments. The
[step-2 README](reports/triangles/README.md) explains every new table and file, support limits and metrics.

To install the pinned test dependencies and run the checks:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

## What is the intake script for?

The [intake script](scripts/intake.py) is the project's data reception and verification step.
It makes sure we start with the correct dataset and prepares a traceable local copy for analysis.

It performs five tasks:

1. **Checks the source file.** It calculates a SHA-256 fingerprint and compares it with the version
   we reviewed. If the file has changed, it stops. With `--download`, it can also download the
   original CSV if it is missing.
2. **Validates the structure.** It checks column names, missing values, numeric fields, duplicate
   records, dates, and whether every insurer has the expected 10-by-10 development history.
3. **Identifies data issues.** It records negative payments, nonpositive premiums and premium
   reconciliation differences. It preserves the original values rather than automatically
   correcting or deleting them.
4. **Loads the data into DuckDB.** This creates our local analytical database. It also prepares a
   view of observations through 1997, calculates annual payments from cumulative payments, and
   provides posted reserves once per insurer.
5. **Saves verification evidence.** It generates the data profile, warning list and run information.
   The files produced are explained in the Local outputs section below.

For example, if cumulative payments increase from **133 to 333**, the script calculates an annual
payment of **200**, then independently checks that Python and SQL produce the same result.

The script does not train models, predict reserves or decide which insurers to exclude. Those steps
come later. We can rerun it whenever we need to rebuild and verify the starting data, while keeping
the original CSV unchanged.

## Reproduce intake (PowerShell)

Tested with Python 3.13 on Windows and DuckDB 2.0.1.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-intake.txt
.\.venv\Scripts\python.exe scripts\intake.py --download
```

Once the CSV and dependency are present, intake runs offline:

```powershell
.\.venv\Scripts\python.exe scripts\intake.py
```

Use `--input C:\path\to\ppauto_pos.csv` for another local location. The script verifies the reviewed
SHA-256 before writing derived outputs. A different vintage or modified file is rejected.
Generated reports and the local staging database are refreshed on each successful run.

## Data provenance

- [CAS catalogue](https://www.casact.org/publications-research/research/research-resources/loss-reserving-data-pulled-naic-schedule-p): select **Earlier data sets**, PP Auto, updated September 1, 2011.
- [Original CSV](https://www.casact.org/sites/default/files/2021-04/ppauto_pos.csv).
- Attribution: NAIC Schedule P data compiled by Glenn G. Meyers and Peng Shi, accessed from the Casualty Actuarial Society.
- [Original research documentation](https://actuaries.org/app/uploads/2025/07/Meyers_Shi_Paper_Madrid2011.pdf), section 2 and appendix.

The current catalogue also describes a newer 1998-2007 accident-year release. It is not the input for this project.
The `2021-04` URL directory is not the accident-year range or the catalogue's release date.

The original file remains unchanged in `data/raw/ppauto_pos.csv`. Its locally calculated SHA-256 is
`d8d06ffbeaba7e6ce896a70417ef58fbc9840b71caffcbe488fb58fa59536ec9`.
No independently published checksum was located; this fingerprint identifies our downloaded version,
not an independent audit of the underlying NAIC filings.

Raw data and the staged database are ignored by Git. Redistribution permission has not been established;
public releases should link to the CAS download. See [CAS terms](https://www.casact.org/terms-use).

## Local outputs

- `data/metadata/source_manifest.json`: source, schema, units evidence, checksum and attribution.
- `data/processed/claims.duckdb`: `raw_ppauto`, `observed_1997`, `posted_reserves_1997`.
- `reports/intake/profile.json`: reproducible counts and verification results.
- `reports/intake/entity_profile.csv`: source coverage and pending eligibility for every entity.
- `reports/intake/quality_flags_observed.csv`: warnings based on observations through 1997.
- `reports/intake/run_manifest.json`: environment, source and script fingerprints, elapsed time.
- `config/triangle_rules.json`: proposed cutoff, support, eligibility and metric rules.
- `data/processed/triangles/`: cutoff-specific triangle, support, eligibility and reconciliation extracts.
- `reports/triangles/`: explanation, worked triangle, fold summary, exclusions and verification evidence.
- `config/model_settings.json`: baseline features, seed and regression settings.
- `data/processed/models/`: validation forecasts, Chain-Ladder factors and saved fitted models.
- `reports/models/`: model explanation, coverage diagnostics and run manifest.
- `config/evaluation_plan.json`: predeclared candidate settings and validation selection rule.
- `config/frozen_evaluation.json`: final experiment snapshot, persisted before holdout scoring.
- `data/processed/evaluation/`: detailed scored cells, final forecasts and final fitted models.
- `reports/evaluation/`: validation and final results, insurer rollups, chart, README and verification evidence.
- `data/processed/reporting/`: reconciled dashboard CSVs and individual SHAP explanations.
- `reports/reporting/`: insurer review, explanation charts, comparability evidence, README and Power BI project.

The raw table contains future outcomes. Later model code must restrict data to each training cutoff;
the 1997 view is not a safe training source for the 1994-1996 validation folds without additional filtering.

