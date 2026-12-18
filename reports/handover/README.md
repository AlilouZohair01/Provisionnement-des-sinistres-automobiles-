# Step 6 — final handover

Release: **v1.0.0-rc1**, prepared 14 December 2026. This is the final delivery stage of the six-step project. The analytical work and dashboard are delivered; formal acceptance remains pending the items in [acceptance and open items](ACCEPTANCE.md).

## What we have

We estimate payments outstanding at 31 December 1997 for 146 historical insurer/group entities, accident years 1988–1997, through development age 10. This is a historical backtest, not a current reserve estimate. Dashboard amounts are USD millions; source monetary values use the Schedule P convention of USD thousands.

| Purpose | Model | Forecast, USD million | Actual, USD million | Relevant error |
| --- | --- | ---: | ---: | ---: |
| Portfolio total | Gradient boosting | 17,010.36 | 15,618.03 | 8.91% portfolio error |
| Insurer-level review | Chain-Ladder | 17,348.77 | 15,618.03 | 11.67% aggregate insurer error |

Portfolio error is the absolute portfolio signed error divided by total actual payments. Insurer error sums each insurer's absolute error before dividing by the same actual total. It is not the average insurer percentage. Gradient boosting's insurer error is 13.10%; Chain-Ladder's portfolio error is 11.08%. Linear regression remains visible as a failed long-horizon recursive baseline. No model was retuned using the final outcomes.

## Start here

- Open [Auto_Claims_Dashboard.pbix](../reporting/dashboard/Auto_Claims_Dashboard.pbix) in Power BI Desktop for the saved dashboard.
- Use the [five-minute walkthrough](WALKTHROUGH.md) to present it.
- Read the [reporting guide](../reporting/README.md) for dashboard pages, SHAP, insurer review and file descriptions.
- Read [evaluation results](../evaluation/README.md) for model settings, exact metrics and limitations.
- Consult [acceptance and open items](ACCEPTANCE.md) before declaring all specification requirements accepted.

## Setup on Windows

The existing environment uses Python 3.13.1 and Power BI Desktop 2.152.1279.0. Python dependencies are pinned in `requirements-reporting.lock.txt`. A fresh-machine installation is not yet verified.

Extract the release ZIP into a writable folder. Open PowerShell in the extracted project root, then run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-reporting.lock.txt
.\.venv\Scripts\python.exe scripts\intake.py --download
```

Installation and initial download require internet access. The raw CSV is deliberately absent from the release package. Obtain it through the intake command or the [original CAS download](https://www.casact.org/sites/default/files/2021-04/ppauto_pos.csv). Attribution: NAIC Schedule P data compiled by Glenn G. Meyers and Peng Shi, accessed from the Casualty Actuarial Society. Redistribution permission for the raw source has not been established. The package is a local handover, not a public distribution authorization.

The intake command requires SHA-256 `d8d06ffbeaba7e6ce896a70417ef58fbc9840b71caffcbe488fb58fa59536ec9`; a different file is rejected. Do not replace the expected fingerprint to bypass a mismatch. See the [intake guide](../intake/README.md).

## One offline analytical rerun

After setup, with the reviewed raw CSV and dependencies available:

```powershell
.\.venv\Scripts\python.exe scripts\verify_handover.py
```

This runs the full test suite, intake, triangles, the frozen final evaluation, and reporting exports. It saves command logs, test results, elapsed times and integrity checks in this folder. It checks that the frozen configuration, scored predictions, dashboard CSVs and saved PBIX remain byte-identical. It does not repeat model selection or replace the freeze. Packaged validation exports and selection records are required by the frozen final runner and are included.

The command refreshes the DuckDB database and generated analytical reports. Close applications holding `claims.duckdb` before running. The PBIX is a separately saved Power BI artifact; Python regenerates CSVs, not its embedded data model. A changed experiment requires a separate design and evaluation rather than rewriting this frozen experiment.

## Refresh Power BI

1. Open the saved PBIX in Power BI Desktop.
2. In **Transform data → Manage parameters**, set `DataFolder` to the absolute `data\processed\reporting` folder in your extracted project.
3. Apply changes, refresh, and check the portfolio page: gradient boosting forecast **17,010.36**, actual **15,618.03**, portfolio error **8.91%**, insurer error **13.10%**.
4. Check Chain-Ladder on the insurer page: **17,348.77**, **15,618.03**, **11.08%**, **11.67%** with all insurers selected. Save the PBIX.

The PBIP and its Report/SemanticModel folders are editable source files beside the PBIX. `build_powerbi.py` regenerates them and can overwrite layout edits; it is not required for the ordinary rerun. Earlier native refresh/filter checks are recorded in [dashboard verification](../reporting/verification/dashboard_verification.json). Moving to another computer requires updating the parameter; this has not been tested on a second machine.

## Verification files

| File | Purpose |
| --- | --- |
| `verification.json` | Current rerun status, timings, environment and protected artifact hashes |
| `tests.xml` | Machine-readable full test-suite result |
| `tests.log` | Test summary and warnings |
| `intake.log`, `triangles.log`, `final_evaluation.log`, `reporting.log` | Output from each rerun stage |
| `ACCEPTANCE.md` | Requirements evidence, remaining checks and owner sign-off record |
| `WALKTHROUGH.md` | Five-minute demonstration script |

The release ZIP and its SHA-256 sidecar are in `releases/` at the project root. Inside the ZIP, `release_manifest.json` records every packaged file's hash. Generated data, historical evidence and fitted models are supplied for this local handover; only load the project's trusted joblib files. The raw CSV, DuckDB database, virtual environment, temporary files and caches are excluded.

## Troubleshooting

- **Source mismatch:** acquire the reviewed vintage from CAS; inspect the intake report before changing anything.
- **Frozen code/package mismatch:** restore the packaged scripts and install the pinned dependencies in a new virtual environment. Do not edit `frozen_evaluation.json`.
- **Missing validation file:** extract the complete release; the final runner independently reconciles saved validation exports.
- **Database locked:** close another Python process or database viewer using `claims.duckdb`, then rerun.
- **Power BI missing file:** update `DataFolder`, then refresh. Saved data can still be viewed before a refresh.
- **Unexpected metrics:** clear insurer filters, select the stated model and check units before comparing values.

Earlier stage READMEs describe the state at that stage. This handover and the frozen evaluation are the final reference for completion status.
