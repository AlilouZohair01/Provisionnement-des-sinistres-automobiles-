# Data intake review

Reviewed 12 December 2026. Status: **correct source and structural checks passed; modeling decisions pending**.
Computed evidence is in `profile.json`, `entity_profile.csv` and `quality_flags_observed.csv`.
Rerun `scripts/intake.py` to regenerate those files from the unchanged source.

## Why are there two CSV files?

The intake report documents what we received and what we found when checking it. The two CSV files
serve different purposes:

| File | Purpose | One row represents |
| --- | --- | --- |
| `entity_profile.csv` | An inventory of all 146 insurer entities and their data coverage | One insurer entity |
| `quality_flags_observed.csv` | A list of issues requiring review in observations through 1997 | One flagged issue |

### Entity profile

`entity_profile.csv` answers: **Which insurers do we have, and is their history complete?**

It records each insurer's code, name, type, number of source rows, observed cells and future cells.
It also flags entirely zero observed payment histories. Model eligibility is marked as pending;
no insurers have been excluded at intake.

### Quality flags

`quality_flags_observed.csv` answers: **Which specific values need attention?**

It identifies the insurer, accident year and development age associated with:

- Negative annual payment increments.
- Negative cumulative payments.
- Zero or negative net premiums.
- Premium reconciliation differences.

An insurer can appear many times in this file, and one observation can have multiple flags.
A flag means **review this**, not that the value is definitely wrong. Annual premium issues are
recorded once per insurer/accident year, on its development-age-1 row, to avoid repeated warnings.

We keep the files separate because the entity profile provides a complete overview of the dataset,
while the quality flags provide a focused investigation list. Neither file replaces or changes the
original dataset.

## What the file contains

| Property | Verified result |
| --- | --- |
| Rows / columns | 14,600 / 13 |
| Reporting entities | 146: 109 marked single, 37 marked group |
| Accident years | 1988-1997 |
| Development ages | 1-10 |
| Calendar observation years | 1988-2006 |
| Structure per entity | All 100 accident-year/development-age combinations |
| Cells observable at 1997 year-end | 55 per entity; 8,030 total |
| Later cells | 45 per entity; 6,570 total, before model eligibility |

Each row describes one insurer entity, one accident year and one development age. It is not an individual
claim or policy record. There are no driver demographics, vehicle attributes or claim-level event histories.
The cohort is the selected research sample, not a census of the U.S. motor market.

`DevelopmentYear = AccidentYear + DevelopmentLag - 1`.
For example, a 1997 accident-year row at lag 3 describes the position at the end of 1999.
The lag-10 amount is the endpoint of this dataset; it is not proof that nothing is paid after year 10.

## Data dictionary

| Original column | Meaning and treatment |
| --- | --- |
| GRCODE | Entity identifier; stored as text in staging |
| GRNAME | Display name; never used instead of the identifier |
| AccidentYear | Year accidents occurred |
| DevelopmentYear | Calendar year of the observation |
| DevelopmentLag | Development age, 1-10 |
| IncurLoss_B | Incurred loss and allocated expenses reported at that date |
| CumPaidLoss_B | Cumulative paid loss and allocated expenses; main reserving input |
| BulkLoss_B | Bulk and IBNR reserve component |
| EarnedPremDIR_B | Direct and assumed earned premium |
| EarnedPremCeded_B | Earned premium ceded to reinsurers |
| EarnedPremNet_B | Net earned premium; possible feature after availability review |
| Single | Source classification: 1 single entity, 0 group |
| PostedReserve97_B | Year-end 1997 posted reserve; one value per entity repeated 100 times |

Definitions follow [Meyers and Shi, appendix](https://actuaries.org/app/uploads/2025/07/Meyers_Shi_Paper_Madrid2011.pdf)
and the [CAS-hosted data dictionary](https://casact.github.io/raw_package/reference/NAIC.html).
The B suffix identifies private passenger auto liability/medical. Paid triangles are net of reinsurance.

## Units and interpretation

The Schedule P reporting convention is **thousands of U.S. dollars**. A paid-loss entry of 133 is
interpreted as USD 133,000. Evidence: [NAIC instructions, PDF page 86, item 4](https://content.naic.org/sites/default/files/national_meeting/13-minutes-castf.pdf#page=86).
The CSV itself has no unit label, and the current instructions corroborate the reporting convention rather
than independently reconciling this historical extract to the original 1997 filings. Source integers are
preserved without scaling. The separately sourced posted-reserve field needs its own unit and basis
confirmation before reserve comparisons are published.

For entity 43, accident year 1988, cumulative payments at ages 1, 2 and 3 are 133, 333 and 431.
The annual increments are therefore 133, 200 and 98 in source units. Adding the cumulative amounts
would double-count past payments. The pipeline independently reconciles increments back to the latest
observed cumulative amount for every entity/accident year.

## Verification results

- Exact expected header, integer numeric fields, zero missing fields and zero duplicate keys.
- All 146 entities have a complete 10-by-10 grid; no date/lag mismatches.
- Each entity has a consistent name, type and posted-reserve value.
- Each entity/accident year's premiums are unchanged across its ten development rows.
- Every typed value staged in DuckDB equals the downloaded CSV value.
- Python and SQL independently produce identical observed increments.
- No entity has been excluded, and no missing value has been imputed.

This establishes integrity of this local intake and internal consistency, not independent verification of
the insurers' original filings. The checksum is locally calculated, not publisher-certified.

## Modeling flags in information observable by 1997

| Finding | Count | Treatment at intake |
| --- | --- | --- |
| Negative annual paid increments | 171 cells across 73 entities | Preserve; do not automatically clip to zero |
| Negative cumulative paid balances | 6 cells | Investigate before factor eligibility decisions |
| Zero cumulative paid balances | 1,883 cells | Review factor denominators; not missing values |
| Entire observed paid history is zero | 1 entity | Flag for later eligibility review |
| Zero net premiums | 270 entity/accident-year records | Do not divide by premium without an explicit policy |
| Negative net premiums | 7 entity/accident-year records | Preserve and investigate |
| Direct/assumed minus ceded differs from reported net premium | 34 entity/accident-year records | All differences are +/-1 source unit; consistent with rounding, not proven corrections |

The premium discrepancies appear in 340 CSV rows because each annual premium is repeated ten times.
Premium totals must be calculated at entity/accident-year grain. Posted reserves must be counted once per
entity, not summed across the 100 repeated rows. No individual adjustment's cause is established by this file.

## Historical evaluation boundary

Payment diagnostics above use only calendar years through 1997. Structural checks, parsing and staging
equality cover the whole file, but no future payment totals, model scores or model selections were produced.
Final eligibility must be determined from training information and documented before final evaluation.
The 6,570 future cells are source coverage, not a promise that all will pass model eligibility.

For the earlier folds, rebuild training views using each cutoff. This extract reconstructs history from
1997 and later filings; it does not provide separate contemporaneous snapshots for every earlier valuation.
Premium stability across development rows does not establish that the value was known at each cutoff.
These limitations must be documented rather than treated as evidence of real-time availability.

## Open decisions for the next milestone

1. Define fold-specific support and eligibility rules for sparse, zero or negative histories. Retain all
   entities until those rules are reviewed. A pooled fallback cannot solve an age transition absent from
   the entire fold's training data.
2. Establish whether premiums can be treated as available at each historical cutoff before using them as features.
3. Confirm posted-reserve units, expense/reinsurance coverage, accident-year scope and horizon comparability.
   The presence of the field does not establish a like-for-like comparison with payments through age 10.
4. Keep source redistribution permission unresolved until supported by explicit terms or permission.
   The local raw file and database are excluded from version control; acquisition links are provided.

The next milestone is to construct and inspect the development triangles and agree the eligible scoring
sample. This intake has not fitted Chain-Ladder, regression or gradient boosting.
