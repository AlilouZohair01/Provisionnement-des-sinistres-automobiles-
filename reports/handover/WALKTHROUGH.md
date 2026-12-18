# Five-minute project walkthrough

Prepare Power BI Desktop with `dashboard/Auto_Claims_Dashboard.pbix` open, clear insurer filters and keep the handover verification file available. Paths below are relative to `reports/` unless stated otherwise.

## 0:00–0:40 — explain the task

“We used the historical CAS/NAIC private passenger auto dataset: 14,600 rows and 146 insurer/group entities. We stand at the end of 1997 and predict payments still to come for accident years 1988–1997 through development age 10. The dashboard is in USD millions.”

Show `intake/profile.json`. Mention that a source fingerprint, duplicate checks and triangle arithmetic checks establish which local dataset was used; they do not audit the original filings.

## 0:40–1:35 — portfolio result

Open the portfolio page with all insurers selected. Show gradient boosting forecast **17,010.36 million**, actual **15,618.03 million**, portfolio error **8.91%**. Point to the model comparison.

“Gradient boosting gives the closest total in this frozen experiment. Individual overestimates and underestimates can cancel, so we also examine insurer errors separately. Chain-Ladder is stronger on that measure.”

## 1:35–2:35 — one insurer case

Open the insurer page, choose **Chain-Ladder**, and select insurer code **10007**, Nevada. Check forecast approximately **4.99 million**, actual **4.81 million**, error **3.69%**.

“Filtering changes the totals to this insurer. We review both the amount and its error, rather than assuming the best portfolio model is best for every insurer.”

Return to all insurers: Chain-Ladder aggregate insurer error should be **11.67%**. This measure sums absolute insurer errors and divides by total actual payments; it is not a mean of insurer percentages.

## 2:35–3:25 — explanations and limits

Open explanations. Show the gradient boosting feature contribution/importance views and one insurer selection. Explain that previous annual payment is the dominant feature in this run. SHAP describes the fitted prediction conditional on the supplied recursive inputs; it does not prove causality or fully propagate uncertainty through the forecast.

State two core limits: “This is a historical sample with no tail beyond age 10 and no uncertainty intervals. The posted reserve field has not passed comparability checks, so we do not conclude reserve adequacy from it.”

## 3:25–4:30 — one reproducible rerun

In a prepared terminal at the project root, show/run:

```powershell
.\.venv\Scripts\python.exe scripts\verify_handover.py
```

Explain that it uses existing dependencies and the reviewed raw CSV offline, runs tests and rebuilds analytical outputs, and requires unchanged frozen forecasts. Show `handover/verification.json` and `tests.xml`. If runtime exceeds the remaining demo time, show the previously completed log and let the live process finish without claiming it has completed. Power BI refresh is a separate action after setting `DataFolder`.

## 4:30–5:00 — recommendation and handover

“Use gradient boosting for the portfolio total and Chain-Ladder to lead insurer-level review for this experiment. Keep linear regression as documented evidence of recursive failure. The analytical deliverables are ready; the acceptance sheet lists pending scale, environment and owner-review checks.”

Show `handover/ACCEPTANCE.md`. Zohair owns the acceptance decision. Restore all insurer filters before closing or saving the demonstration.
