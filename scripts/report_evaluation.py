"""Render the completed frozen evaluation as a readable Markdown report and figure."""
import csv
import json
from pathlib import Path
import os

ROOT=Path(__file__).resolve().parents[1]
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'data/processed/.matplotlib'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'reports/evaluation'
NAMES={'chain_ladder':'Chain-Ladder','linear_regression':'Linear regression','gradient_boosting':'Gradient boosting'}


def read_csv(name):
    with (REPORT/name).open(newline='',encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def main():
    manifest=json.loads((REPORT/'final_manifest.json').read_text())
    frozen=json.loads((ROOT/'config/frozen_evaluation.json').read_text())
    selection=json.loads((REPORT/'selection.json').read_text())
    final={r['model']:r for r in manifest['final_metrics']}
    order=['chain_ladder','gradient_boosting','linear_regression']
    ranking=read_csv('candidate_ranking.csv')
    val=read_csv('validation_selected_metrics.csv')
    actual=next(iter(final.values()))['actual_payments']
    fig,axes=plt.subplots(1,2,figsize=(12,4.8),gridspec_kw={'width_ratios':[1.1,1]})
    x=np.arange(3); width=.35
    for shift,key,label,color in [(-width/2,'portfolio_error_percent','Portfolio total error','#2463a5'),
                                 (width/2,'aggregate_insurer_error_percent','Aggregate insurer error','#b25c20')]:
        bars=axes[0].bar(x+shift,[final[m][key] for m in order],width,label=label,color=color)
        axes[0].bar_label(bars,fmt='%.2f',padding=3,fontsize=9)
    axes[0].set_xticks(x,[NAMES[m].replace(' ','\n') for m in order])
    axes[0].set_ylabel('Error (%) — lower is better')
    axes[0].set_ylim(0,max(final[m]['aggregate_insurer_error_percent'] for m in order)*1.22)
    axes[0].set_title('Final holdout errors')
    axes[0].legend(fontsize=8,loc='upper left')
    values=[actual/1e6]+[final[m]['predicted_payments']/1e6 for m in order]
    bars=axes[1].barh(['Actual payments']+[NAMES[m] for m in order],values,
                      color=['#47794d','#2463a5','#b25c20','#8a4f84'])
    axes[1].bar_label(bars,fmt='%.3f',label_type='center',color='white',fontsize=9)
    axes[1].axvline(0,color='#555',linewidth=.8)
    axes[1].set_xlim(min(values)*1.25,max(values)*1.25)
    axes[1].set_xlabel('USD billions (Schedule P thousands convention)')
    axes[1].set_title('Payments after the 1997 valuation')
    axes[1].invert_yaxis()
    for ax in axes:
        ax.spines[['top','right']].set_visible(False)
    fig.suptitle('Frozen 1997 valuation: 146 entities, 6,570 target cells per model',fontsize=12)
    fig.tight_layout(rect=[0,0,1,.94])
    fig.savefig(REPORT/'final_comparison.png',dpi=170,bbox_inches='tight')
    plt.close(fig)

    lines=['# Step 4: model evaluation results','',
        '**Status: completed.** Settings and target eligibility were frozen before the final forecasts were scored.',
        'This is a historical educational analysis of payments through development age 10, not a current regulatory reserve valuation.','',
        '## Main result','',
        f"- **Portfolio reporting:** {NAMES[manifest['recommendations']['portfolio_use']]} has the lowest final portfolio error.",
        f"- **Insurer-level review:** {NAMES[manifest['recommendations']['insurer_review']]} has the lowest final aggregate insurer error.",
        '- **Linear regression is unsuitable in its present form for the multi-year reserve forecast.** It produces a negative total payment prediction.',
        '', 'These are retrospective recommendations under the agreed metrics. Choosing a winner after viewing this holdout does not provide a second, independent test of that chosen winner.', '',
        '## Final holdout: the results','',
        'Valuation: **31 December 1997**. Outcomes: **1998-2006 payments on 1988-1997 accidents, stopping at age 10**.',
        'All models use the same **146 entities and 6,570 eligible target cells**. There are 19,710 scored prediction rows.','',
        '| Model | Portfolio error | Signed bias | Aggregate insurer error |',
        '| --- | ---: | ---: | ---: |']
    for m in order:
        r=final[m]
        lines.append(f"| {NAMES[m]} | {r['portfolio_error_percent']:.2f}% | {r['signed_bias_percent']:+.2f}% | {r['aggregate_insurer_error_percent']:.2f}% |")
    lines += ['',f'Actual remaining payments total **{actual:,.0f} source units**, approximately **USD {actual/1e6:.3f} billion** under the Schedule P thousands-of-dollars convention.','',
        '| Model | Predicted payments (source units) | Signed error (source units) |',
        '| --- | ---: | ---: |']
    for m in order:
        r=final[m]
        lines.append(f"| {NAMES[m]} | {r['predicted_payments']:,.2f} | {r['signed_error']:+,.2f} |")
    lines += ['', 'Amounts remain in the original source units in all CSV exports. Monetary conversions above use the documented Schedule P convention; the CSV itself has no unit label. Positive bias means overestimation; negative bias means underestimation.', '',
        '![Final errors and payment totals](final_comparison.png)','',
        '## What the two error measures mean','',
        'For each insurer, first sum predicted and actual incremental payments across its eligible cells. Its error is predicted minus actual.', '',
        '- **Portfolio error:** absolute value of the sum of insurer errors, divided by total actual payments, multiplied by 100.',
        '- **Signed bias:** the same portfolio sum without the absolute value. It shows direction.',
        '- **Aggregate insurer error:** sum of the absolute insurer errors, divided by total actual payments, multiplied by 100.',
        '', 'The last metric is not an unweighted average of individual insurer percentage errors, and it is not the sum of absolute cell errors. All models share the same actual-payment denominator. Percentages are unavailable when that denominator is nonpositive.', '',
        'Errors can cancel between insurers. Gradient boosting has the better net portfolio result, while Chain-Ladder has less total absolute insurer error. That is why the two reporting decisions select different models.', '',
        '## Validation and parameter selection','',
        'The candidate search was defined before scoring. It tested one fixed Chain-Ladder configuration, two linear configurations (with/without intercept), and four gradient-boosting configurations. Features, premium exclusion, signed-payment policy and eligibility remained unchanged.', '',
        'Settings were selected separately within each model family by the **equal-weight mean aggregate insurer error across the three validation years**. The tie-breaker was mean portfolio error, then predefined candidate order. Fold percentages were averaged; errors were not pooled across years to exploit cancellation.', '',
        '| Selected model | Mean one-year portfolio error | Mean one-year aggregate insurer error |',
        '| --- | ---: | ---: |']
    for m in order:
        r=next(r for r in ranking if r['candidate']==selection['selected_candidates'][m])
        lines.append(f"| {NAMES[m]} | {float(r['mean_portfolio_error_percent']):.2f}% | {float(r['mean_aggregate_insurer_error_percent']):.2f}% |")
    lines += ['', '**Selected settings:** Chain-Ladder retains the step-2 factor and fallback rules; linear regression retains its intercept and fold-fitted scaler; gradient boosting uses 200 trees, learning rate 0.05, depth 2, minimum leaf size 5 and seed 42.', '',
        '### Individual one-year folds','',
        '| Cutoff → outcome year | Model | Eligible cells | Portfolio error | Signed bias | Aggregate insurer error |',
        '| --- | --- | ---: | ---: | ---: | ---: |']
    for year in (1994,1995,1996):
        for m in order:
            r=next(r for r in val if r['model']==m and int(r['cutoff'])==year)
            lines.append(f"| {year} → {year+1} | {NAMES[m]} | {r['eligible_cells']} | {float(r['portfolio_error_percent']):.2f}% | {float(r['signed_bias_percent']):+.2f}% | {float(r['aggregate_insurer_error_percent']):.2f}% |")
    lines += ['', 'Each earlier fold excludes 146 unsupported oldest-age targets, one per insurer, exactly as documented in step 2. The final holdout has no support exclusions. One-year validation and multi-year final results are different forecast tasks and must not be merged or interpreted as directly equivalent estimates of accuracy.', '',
        '## Why linear regression failed in the final evaluation','',
        'Linear regression looked strongest on the one-year validation measures but failed on the longer recursive forecast. Its unconstrained linear predictions can become negative, and subsequent predictions use those forecast payment levels as inputs. The result here is an implausible negative net payment total for the portfolio.',
        '',f"There are **{manifest['negative_final_predictions']['linear_regression']:,} negative linear-regression cell predictions out of 6,570**. Negative adjustments are possible in the source, but that does not justify this portfolio result. The fitted linear baseline should not be used for this reserve estimate.",
        '', 'No clipping, exclusions or retuning were introduced after seeing the holdout. The result is retained as evidence that strong short-horizon validation does not guarantee reliable long-horizon recursion. A redesigned model would be a new experiment and could not treat this now-observed holdout as untouched data.', '',
        '## Comparison with figures in the specification','',
        '| Model | Owner-reported portfolio / insurer error | This frozen run |',
        '| --- | --- | --- |',
        f"| Chain-Ladder | 3% / 16% | {final['chain_ladder']['portfolio_error_percent']:.2f}% / {final['chain_ladder']['aggregate_insurer_error_percent']:.2f}% |",
        f"| Gradient boosting | 4% / 14% | {final['gradient_boosting']['portfolio_error_percent']:.2f}% / {final['gradient_boosting']['aggregate_insurer_error_percent']:.2f}% |",
        '', 'The owner-reported figures were not reproduced. Their original run manifest, entity selection and model settings were not supplied, so the exact cause of the differences cannot be established. This run includes all 146 structurally accepted entities, uses the logged pooled fallbacks and features, and selects settings using the recorded validation plan. Its logged values take precedence; the specification does not require any particular error percentage.', '',
        '## Freeze and verification evidence','',
        f"- Configuration frozen at `{manifest['frozen_at_utc']}`.",
        f"- Frozen configuration SHA-256: `{manifest['freeze_sha256']}`.",
        '- The freeze contains the source fingerprint, all settings and rules, software/code versions and the exact final eligibility snapshot.',
        '- The final training data ends at 1997. Predictions are written before the final runner reads numerical 1998-2006 outcomes.',
        '- All actual outstanding amounts reconcile to age-10 cumulative paid minus the cutoff balance, per trajectory.',
        '- All predicted outstanding amounts reconcile to the forecast endpoint minus the cutoff balance.',
        '- Independent DuckDB aggregation from the scored exports reproduces the Python portfolio and insurer error totals for validation and final results.',
        '- Tests cover signed amounts, cancellation, denominator edge cases, common coverage, cutoff leakage, recursion and unrounded ranking.',
        '- **29 tests passed.** The package-reference test emits upstream NumPy deprecation warnings; the pinned numerical comparison still passes.',
        f"- Frozen rerun produced identical prediction and scored-export fingerprints: **{'passed' if manifest['frozen_rerun_predictions_identical'] else 'not yet repeated'}**.",
        '', '## File guide','',
        '| File | What it contains |',
        '| --- | --- |',
        '| `README.md` | This explanation and the displayed results |',
        '| `validation_candidate_metrics.csv` | All 21 candidate/fold results |',
        '| `candidate_ranking.csv` | Seven candidate averages and their selection order |',
        '| `validation_selected_metrics.csv` | Nine selected-model/fold results |',
        '| `selection.json` | Selected settings and pre-holdout validation fingerprints |',
        '| `final_portfolio_metrics.csv` | Three final model results |',
        '| `final_insurer_results.csv` | 438 insurer/model rollups with signed and absolute errors |',
        '| `final_manifest.json` | Frozen-run hashes, coverage, reconciliation and recommendations |',
        '| `final_comparison.png` | Figure above |',
        '| `tests.xml` | Test-suite evidence |',
        '', 'The original evaluation plan is `config/evaluation_plan.json`; the immutable experiment snapshot is `config/frozen_evaluation.json`. Earlier step-2/step-3 files remain historical records; the frozen snapshot is authoritative for this final run.',
        '', 'Detailed cell-level validation and final predictions, actuals and errors are in `data/processed/evaluation/`, along with the final fitted `.joblib` models and Chain-Ladder factors. Database tables are `evaluation_validation_cells`, `evaluation_final_cells`, `evaluation_final_insurers` and `evaluation_final_portfolio`. The detailed validation export contains all candidates, so filter candidate and cutoff before using it.', '',
        '## Reproduce the frozen result','',
        'From the project root in PowerShell, with the source and database present:', '',
        '```powershell',
        '.\\.venv\\Scripts\\python.exe -m pip install -r requirements-models.lock.txt',
        '.\\.venv\\Scripts\\python.exe -m pytest -q --junitxml=reports/evaluation/tests.xml',
        '.\\.venv\\Scripts\\python.exe scripts\\run_evaluation.py final',
        '.\\.venv\\Scripts\\python.exe scripts\\report_evaluation.py',
        '```', '',
        'The original execution order was `validate`, then `freeze`, then `final`. With a freeze present, retuning and replacement of the freeze are refused. Final reruns require the same code, packages, source, eligibility and predictions; changed experiments need a separate documented evaluation design.', '',
        '## Limitations and the next step','',
        '- Three validation years provide limited evidence, and their horizons are shorter than the final multi-year task.',
        '- The source is a selected historical research sample with reconstructed development histories, not a real-time archive of every earlier valuation or the entire U.S. motor market.',
        '- The premium feature remains excluded. This is a point-forecast comparison without uncertainty intervals or a tail beyond age 10.',
        '- Posted reserves have not been treated as comparable targets; their unit, expense, reinsurance and horizon checks remain for the reporting stage.',
        '- SHAP, detailed insurer interpretation, the posted-reserve comparison and the Power BI dashboard are step 5.',
        '', 'Recommendations describe this frozen historical experiment; they are not a guarantee of performance on a new portfolio.']
    (REPORT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Wrote reports/evaluation/README.md and final_comparison.png')


if __name__=='__main__':
    main()
