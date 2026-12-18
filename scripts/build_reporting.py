"""Explain frozen results and prepare reconciled, portable Power BI extracts."""
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'data/processed/.matplotlib'))
import duckdb
import joblib
import numpy as np
import pandas as pd
import shap
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scripts.models import FEATURES

REPORT=ROOT/'reports/reporting'
EXPORT=ROOT/'data/processed/reporting'
LABELS={'chain_ladder':'Chain-Ladder','gradient_boosting':'Gradient boosting','linear_regression':'Linear regression'}
FEATURE_LABELS=['Development age','Accident year','Previous cumulative paid','Previous annual paid']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    for folder in ['shap', 'insurer_review', 'posted_reserves', 'verification']:
        (REPORT/folder).mkdir(parents=True,exist_ok=True)
    EXPORT.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((ROOT/'reports/evaluation/final_manifest.json').read_text())
    frozen=json.loads((ROOT/'config/frozen_evaluation.json').read_text())
    source=ROOT/'data/processed/evaluation/final_scored_cells.csv'
    if sha(source)!=manifest['scored_cells_sha256'] or sha(ROOT/'config/frozen_evaluation.json')!=manifest['freeze_sha256']:
        raise ValueError('Frozen input fingerprint changed')
    cells=pd.read_csv(source,dtype={'GRCODE':str})
    insurers=pd.read_csv(ROOT/'reports/evaluation/final_insurer_results.csv',dtype={'GRCODE':str})
    for model in LABELS:
        scored=cells[cells.model==model]
        agg=scored.groupby('GRCODE').agg(actual=('actual_incremental_paid','sum'),predicted=('predicted_incremental_paid','sum'))
        expected=insurers[insurers.model==model].set_index('GRCODE').loc[agg.index]
        np.testing.assert_allclose(agg.actual,expected.actual_payments,atol=1e-7)
        np.testing.assert_allclose(agg.predicted,expected.predicted_payments,rtol=1e-12,atol=1e-7)

    results=insurers[['GRCODE','GRNAME','model','actual_payments','predicted_payments','signed_error','absolute_insurer_error','eligible_cells']].copy()
    results.columns=['GRCODE','Insurer','Model','Actual','Predicted','SignedError','AbsoluteError','Cells']
    results['Model']=results.Model.map(LABELS)
    results['Valuation']='1997-12-31'
    results.to_csv(EXPORT/'Results.csv',index=False)
    timeline=cells.groupby(['GRCODE','GRNAME','model','DevelopmentYear'],as_index=False).agg(
        Actual=('actual_incremental_paid','sum'),Predicted=('predicted_incremental_paid','sum'))
    timeline=timeline.rename(columns={'GRNAME':'Insurer','model':'Model','DevelopmentYear':'Year'})
    timeline['Model']=timeline.Model.map(LABELS)
    timeline.to_csv(EXPORT/'Timeline.csv',index=False)
    with duckdb.connect(str(ROOT/'data/processed/claims.duckdb'),read_only=True) as con:
        reserve=con.execute('SELECT DISTINCT GRCODE,GRNAME,PostedReserve97_B FROM raw_ppauto ORDER BY GRCODE').df()
    if len(reserve)!=146 or reserve.GRCODE.duplicated().any():
        raise ValueError('Posted reserve is not unique per entity')
    reserves=reserve.rename(columns={'GRNAME':'Insurer','PostedReserve97_B':'PostedReserveSourceUnits'})
    reserves['MatchStatus']='Entity and 1997 label matched'
    reserves['Comparable']=False
    reserves['Reason']='Unverified posted-reserve unit scale, expense coverage and accident-year/horizon alignment'
    reserves['Valuation']='1997-12-31'
    reserves.to_csv(EXPORT/'Reserves.csv',index=False)
    # No differences/ratios to booked reserves are calculated without compatible bases.
    reserves.merge(results[results.Model=='Gradient boosting'][['GRCODE','Actual','Predicted']],on='GRCODE').to_csv(
        REPORT/'posted_reserves/posted_reserve_review.csv',index=False)
    dimension=results[['GRCODE','Insurer']].drop_duplicates().sort_values('GRCODE')
    dimension['InsurerLabel']=dimension.GRCODE+' | '+dimension.Insurer
    dimension.to_csv(EXPORT/'Insurers.csv',index=False)

    gb=cells[cells.model=='gradient_boosting'].copy().reset_index(drop=True)
    x=np.column_stack([gb.DevelopmentLag,gb.AccidentYear-frozen['settings']['year_origin'],
                       gb.previous_cumulative_input,gb.previous_incremental_input])
    model=joblib.load(ROOT/'data/processed/evaluation/gradient_boosting_1997.joblib')
    prediction=model.predict(x)
    np.testing.assert_allclose(prediction,gb.predicted_incremental_paid,rtol=1e-12,atol=1e-7)
    explainer=shap.TreeExplainer(model,feature_perturbation='tree_path_dependent',model_output='raw',feature_names=FEATURES)
    values=explainer.shap_values(x,check_additivity=True)
    baseline=float(np.asarray(explainer.expected_value).reshape(-1)[0])
    reconstructed=baseline+values.sum(axis=1)
    residual=float(np.max(np.abs(reconstructed-prediction)))
    np.testing.assert_allclose(reconstructed,prediction,rtol=1e-9,atol=1e-5)
    explanation=gb[['GRCODE','GRNAME','AccidentYear','DevelopmentYear','DevelopmentLag','lag_input_origin','predicted_incremental_paid']].copy()
    explanation['expected_value']=baseline
    for i,feature in enumerate(FEATURES):
        explanation[feature]=x[:,i]
        explanation['shap_'+feature]=values[:,i]
    explanation.to_csv(EXPORT/'shap_cells.csv',index=False)
    shap_records=[]
    for code,group in gb.groupby('GRCODE'):
        index=group.index.to_numpy()
        for j,feature in enumerate(FEATURES):
            shap_records.append({'GRCODE':code,'Feature':FEATURE_LABELS[j],
                'Contribution':float(values[index,j].sum()),'MeanAbsoluteContribution':float(np.abs(values[index,j]).mean()),
                'ExpectedTotal':baseline*len(index),'Cells':len(index)})
    pd.DataFrame(shap_records).to_csv(EXPORT/'Shap.csv',index=False)
    global_shap=pd.DataFrame({'Feature':FEATURE_LABELS,'MeanAbsoluteContribution':np.abs(values).mean(axis=0),
                              'SignedTotalContribution':values.sum(axis=0)}).sort_values('MeanAbsoluteContribution',ascending=False)
    global_shap.to_csv(REPORT/'shap/shap_summary.csv',index=False)
    plt.figure(figsize=(8,4.5))
    plt.barh(global_shap.Feature.iloc[::-1],global_shap.MeanAbsoluteContribution.iloc[::-1]/1000,color='#287a87')
    plt.xlabel('Mean absolute SHAP contribution per forecast (USD million)')
    plt.title('Gradient boosting: what drives the fitted predictions?')
    plt.tight_layout(); plt.savefig(REPORT/'shap/shap_global.png',dpi=160); plt.close()

    pivot=insurers.pivot(index=['GRCODE','GRNAME'],columns='model',values=['predicted_payments','absolute_insurer_error','signed_error'])
    review=pd.DataFrame(index=pivot.index)
    review['CL_Predicted']=pivot['predicted_payments']['chain_ladder']
    review['GB_Predicted']=pivot['predicted_payments']['gradient_boosting']
    review['CL_AbsoluteError']=pivot['absolute_insurer_error']['chain_ladder']
    review['GB_AbsoluteError']=pivot['absolute_insurer_error']['gradient_boosting']
    review['GB_minus_CL']=review.GB_Predicted-review.CL_Predicted
    review['AbsoluteModelDifference']=review.GB_minus_CL.abs()
    review=review.reset_index().merge(insurers[insurers.model=='chain_ladder'][['GRCODE','actual_payments']],on='GRCODE')
    review.sort_values('CL_AbsoluteError',ascending=False).to_csv(REPORT/'insurer_review/insurer_review.csv',index=False)
    chosen=[]
    for field in ['CL_AbsoluteError','GB_AbsoluteError','AbsoluteModelDifference']:
        for code in review.sort_values(field,ascending=False).GRCODE:
            if code not in chosen:
                chosen.append(code); break
    cases=[]
    fig,axes=plt.subplots(3,1,figsize=(10,11))
    for ax,code in zip(axes,chosen):
        row_index=gb[gb.GRCODE==code].predicted_incremental_paid.abs().idxmax()
        r=gb.loc[row_index]
        contributions=values[row_index]
        bars=ax.barh(FEATURE_LABELS,contributions/1000,color=['#2463a5' if v>=0 else '#b25c20' for v in contributions])
        ax.axvline(0,color='#777',lw=.8)
        ax.set_title(f"{r.GRNAME} ({code}) | AY {r.AccidentYear}, age {r.DevelopmentLag}\n"
                     f"Baseline {baseline/1000:.3f} + contributions = forecast {prediction[row_index]/1000:.3f} USD million",fontsize=10)
        ax.set_xlabel('Conditional SHAP contribution (USD million)')
        cases.append({'GRCODE':code,'Insurer':r.GRNAME,'AccidentYear':int(r.AccidentYear),'DevelopmentLag':int(r.DevelopmentLag),
                      'InputOrigin':r.lag_input_origin,'Baseline':baseline,'Prediction':float(prediction[row_index]),
                      'SHAPSum':float(contributions.sum())})
    fig.tight_layout(); fig.savefig(REPORT/'shap/shap_cases.png',dpi=160); plt.close(fig)
    pd.DataFrame(cases).to_csv(REPORT/'shap/selected_explanations.csv',index=False)
    biggest=review.nlargest(8,'CL_AbsoluteError').iloc[::-1]
    fig,ax=plt.subplots(figsize=(10,5))
    ypos=np.arange(len(biggest)); width=.35
    ax.barh(ypos-width/2,biggest.CL_AbsoluteError/1000,width,label='Chain-Ladder',color='#2463a5')
    ax.barh(ypos+width/2,biggest.GB_AbsoluteError/1000,width,label='Gradient boosting',color='#b25c20')
    ax.set_yticks(ypos,biggest.GRNAME); ax.set_xlabel('Absolute insurer error (USD million)')
    ax.set_title('Largest insurer errors under the review model'); ax.legend()
    fig.tight_layout();fig.savefig(REPORT/'insurer_review/insurer_errors.png',dpi=160);plt.close(fig)
    coverage={'entities':146,'matched_reserve_records':len(reserves),'match_percent':100,
        'verified_comparable_records':0,'verified_comparable_percent':0,
        'reasons':'Unit scale, expense coverage and accident-year/horizon alignment not verified for original PostedReserve97_B.',
        'catalogue':'https://www.casact.org/publications-research/research/research-resources/loss-reserving-data-pulled-naic-schedule-p',
        'original_dictionary':'https://casact.github.io/raw_package/reference/NAIC.html',
        'qualification':'Current catalogue describes PostedReserve2007; do not silently apply all details to the historical 1997 field.'}
    (REPORT/'posted_reserves/reserve_comparability.json').write_text(json.dumps(coverage,indent=2)+'\n')
    evidence={'frozen_results_unchanged':sha(source)==manifest['scored_cells_sha256'],
        'freeze_sha256':sha(ROOT/'config/frozen_evaluation.json'),'source_scored_sha256':sha(source),
        'shap_version':shap.__version__,'explainer':'TreeExplainer, tree_path_dependent, raw model output',
        'shap_cells':len(gb),'expected_value_per_cell':baseline,'max_additivity_residual_source_units':residual,
        'portfolio_additivity_residual':float(abs(len(gb)*baseline+values.sum()-prediction.sum())),
        'all_cell_predictions_match_saved_model':True,'insurer_extract_reconciliation':'pass',
        'reserve_coverage':coverage,'selected_cases':cases,
        'exports':{p.name:sha(p) for p in EXPORT.glob('*.csv')}}
    (REPORT/'verification/verification.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps({'reserve_coverage':coverage,'shap_summary':global_shap.to_dict('records'),
                      'largest_insurer_errors':review.nlargest(5,'CL_AbsoluteError').to_dict('records'),
                      'shap_max_residual':residual},indent=2))


if __name__=='__main__':main()
