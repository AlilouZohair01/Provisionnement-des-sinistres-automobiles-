# Acceptance evidence and remaining work

Release candidate **v1.0.0-rc1**, prepared 14 December 2026. Owner: **Zohair**. Automated checks and assistant review are not independent actuarial review. No independent reviewer has signed off. Owner decision: **pending**; acceptance date: **not recorded**. Do not interpret delivery of this package as acceptance of every specification requirement.

## Deliverables

| Deliverable | Location | Delivery status |
| --- | --- | --- |
| D1 verified source/profile | `reports/intake/`, `data/metadata/` | Delivered |
| D2 Python/SQL, dependencies, synthetic examples | `scripts/`, `tests/`, root requirements files | Delivered; synthetic arithmetic fixtures are embedded in tests |
| D3 checks, logs and fingerprints | stage verification files and `reports/handover/` | Delivered; latest run status is in `verification.json` |
| D4 model comparison | `reports/evaluation/README.md` and CSV/chart exports | Delivered |
| D5 Power BI, extracts, previews | `reports/reporting/dashboard/`, `data/processed/reporting/` | Delivered; native UI evidence retained |
| D6 setup, walkthrough, ownership | `reports/handover/` | Delivered |

## Acceptance criteria evidence

| Criterion | Evidence and qualification |
| --- | --- |
| AC01 source integrity, keys and dates | Intake profile, source manifest, source hash and Python/SQL checks |
| AC02 triangle arithmetic | Triangle verification and small hand-worked tests, including signed increments and unknown cells |
| AC03 leakage controls | Future-value perturbation tests, cutoff-based fitting, frozen settings and forecasts |
| AC04 common coverage and freeze | 6,570 eligible cells per model, all 146 entities; frozen configuration and final manifest |
| AC05 independently recomputed metrics | DuckDB/Python reconciliation and independent test arithmetic; owner-reported figures differ and are explicitly explained in evaluation README |
| AC06 posted reserve coverage and basis | 146 matches, zero confirmed-comparable entities; unsupported adequacy ratios withheld and reasons documented |
| AC07 dashboard and reproducibility | Previous native refresh/filter evidence, current offline rerun logs; fresh-machine setup/refresh remains unverified |

## Nonfunctional requirements and open items

| Item | Current status | Next action / owner |
| --- | --- | --- |
| NFR01 runtime on reference 4-core/8-GB computer | Current-machine stage timings recorded; not a reference-machine benchmark and no full fresh selection-cycle timing | Zohair or nominated reviewer: benchmark the defined full workflow on the specified hardware |
| NFR02 100,000-row workload and peak memory | Real 14,600-row source supported; 100,000-row scale test and peak-memory evidence absent. Intake deliberately rejects a modified source hash | Implementation owner nominated by Zohair: add an isolated schema-compatible scale benchmark without changing the frozen research result |
| NFR03 public data and raw preservation | Raw fingerprint unchanged; no raw source or database in release ZIP | Preserve source attribution and download-only approach |
| NFR04 dashboard context and accessibility | Scope, units, model/insurer selection and textual metrics supplied; native visual checks recorded | Zohair: usability acceptance, including keyboard/accessibility review if required |
| NFR05 dependency/environment portability | Locked packages, Python/Power BI versions and CSVs supplied; fresh installation untested | Zohair or nominated reviewer: install on a clean Windows environment and confirm refresh |
| NFR06 offline operation | Existing-environment offline analytical rerun and saved PBIX available | Retest on the clean environment after obtaining dependencies/input |
| NFR07 attribution/redistribution | CAS/Meyers/Shi attribution retained; raw redistribution permission unverified | Zohair: resolve licensing before any public distribution, including review of derived artifacts |
| Version control | Versioned ZIP with per-file SHA-256 manifest; no Git repository/commit/tag exists at handover | Zohair: adopt Git and record a release commit/tag if full specification conformance is required |
| Posted-reserve comparability | Historical field's scale, expense basis and horizon remain unverified | Zohair or actuarial reviewer: obtain supporting historical documentation before using adequacy comparisons |
| Independent review and acceptance | No independent review or owner sign-off recorded | Zohair: record decision, reviewer, date and explicitly accepted open items |

The source is a selected historical research sample, premiums are excluded because cutoff availability was not established, signed payments are retained, and there are no prediction intervals or development beyond age 10. The final holdout has now been observed; future model redesign needs a new evaluation design.

## Owner decision record

- Release reviewed: v1.0.0-rc1
- Reviewer / owner: pending
- Decision: pending
- Decision date: pending
- Accepted open items: pending
- Follow-up owner and due dates: pending

The current status is **delivered for review**, not unconditional specification acceptance.
