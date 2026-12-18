"""Separate validate, freeze and final stages; final outcomes read only after forecasting."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import sys
import time

import duckdb
import joblib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.models import fit_models, forecast, MODEL_NAMES
from scripts.triangles import build_fold, write_csv
from scripts.evaluation import actual_increments, score, aggregate, candidate_ranking, recommendations, require
from scripts.intake import SHA256

REPORT=ROOT/'reports/evaluation'
OUT=ROOT/'data/processed/evaluation'
FREEZE=ROOT/'config/frozen_evaluation.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def save_json(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def save_csv(path,rows):
    require(bool(rows),f'Empty export: {path}')
    write_csv(path,list(rows[0]),rows)


def load_rows(con,cutoff):
    cursor=con.execute('''SELECT GRCODE,GRNAME,AccidentYear,DevelopmentYear,DevelopmentLag,CumPaidLoss_B
        FROM raw_ppauto WHERE DevelopmentYear <= ? ORDER BY GRCODE,AccidentYear,DevelopmentLag''',[cutoff])
    columns=[d[0] for d in cursor.description]
    return [dict(zip(columns,r)) for r in cursor.fetchall()]


def check_source(con):
    require(digest(ROOT/'data/raw/ppauto_pos.csv')==SHA256,'Raw source changed')
    # Validate the observed rows without consuming the final outcomes.
    import csv
    rows=load_rows(con,1997)
    with (ROOT/'data/raw/ppauto_pos.csv').open(newline='',encoding='utf-8-sig') as stream:
        expected=[{c:r[c] if c in ('GRCODE','GRNAME') else int(r[c]) for c in rows[0]}
                  for r in csv.DictReader(stream) if int(r['DevelopmentYear'])<=1997]
    keys=list(rows[0])
    require(Counter(tuple(r[c] for c in keys) for r in rows)==Counter(tuple(r[c] for c in keys) for r in expected),
            'Observed database differs from reviewed CSV')
    return rows


def fold_from(rows,cutoff,horizon,rules):
    return build_fold(rows,cutoff,horizon,rules['accident_year_start'],rules['accident_year_end'],rules['max_development_lag'])


def target_keys(built):
    return {(r['GRCODE'],r['AccidentYear'],r['DevelopmentLag']) for r in built['eligibility'] if r['eligible']}


def code_fingerprints():
    return {n:digest(ROOT/'scripts'/n) for n in ('models.py','triangles.py','evaluation.py','run_evaluation.py')}


def candidates(base,plan):
    result=[('chain_ladder',plan['chain_ladder_candidate'],deepcopy(base))]
    for c in plan['linear_candidates']:
        s=deepcopy(base)
        s['linear_regression']['fit_intercept']=c['fit_intercept']
        result.append(('linear_regression',c['id'],s))
    for c in plan['boosting_candidates']:
        s=deepcopy(base)
        s['gradient_boosting'].update({k:v for k,v in c.items() if k!='id'})
        result.append(('gradient_boosting',c['id'],s))
    return result


def validate(con,rows,rules,base,plan):
    require(not FREEZE.exists(),'Frozen configuration exists; do not retune this final holdout')
    all_scored,all_insurers,all_portfolios=[],[],[]
    choices=candidates(base,plan)
    actuals=actual_increments(rows)  # only payments through 1997
    for fold in rules['folds']:
        if fold['split']=='final_holdout':
            continue
        built=fold_from(rows,fold['cutoff'],fold['horizon'],rules)
        for model,candidate,settings in choices:
            trained,_=fit_models(built['training'],settings)
            predictions=forecast(model,trained[model],built['training'],built['eligibility'],settings)
            for r in predictions:
                r.update(candidate=candidate,split=fold['split'])
            scored=score(predictions,actuals,target_keys(built))
            insurers,portfolios=aggregate(scored)
            all_scored.extend(scored); all_insurers.extend(insurers); all_portfolios.extend(portfolios)
        print(f'Validated cutoff {fold["cutoff"]}',flush=True)
    ranking=candidate_ranking(all_portfolios,{c[1]:i for i,c in enumerate(choices)})
    selected={model:next(r['candidate'] for r in ranking if r['model']==model) for model in MODEL_NAMES}
    selected_settings=deepcopy(base)
    for model,candidate,settings in choices:
        if selected[model]==candidate and model!='chain_ladder':
            selected_settings[model]=settings[model]
    save_csv(REPORT/'validation_candidate_metrics.csv',all_portfolios)
    save_csv(REPORT/'candidate_ranking.csv',ranking)
    save_csv(REPORT/'validation_selected_metrics.csv',[r for r in all_portfolios if selected[r['model']]==r['candidate']])
    save_csv(OUT/'validation_scored_cells.csv',all_scored)
    save_csv(OUT/'validation_insurer_results.csv',all_insurers)
    save_json(REPORT/'selection.json',{'selected_candidates':selected,'selected_settings':selected_settings,
        'plan':plan,'plan_sha256':digest(ROOT/'config/evaluation_plan.json'),
        'rules_sha256':digest(ROOT/'config/triangle_rules.json'),
        'base_settings_sha256':digest(ROOT/'config/model_settings.json'),
        'source_sha256':SHA256,'code_sha256':code_fingerprints(),
        'validation_metrics_sha256':digest(REPORT/'validation_candidate_metrics.csv'),
        'completed_at_utc':datetime.now(timezone.utc).isoformat(),'final_outcomes_read':False})
    print(json.dumps(selected,indent=2))


def freeze(rows,rules):
    require(not FREEZE.exists(),'Freeze already exists; it must not be overwritten')
    selected=json.loads((REPORT/'selection.json').read_text())
    require(selected['code_sha256']==code_fingerprints(),'Code changed since validation')
    for field,file in [('plan_sha256','evaluation_plan.json'),('rules_sha256','triangle_rules.json'),('base_settings_sha256','model_settings.json')]:
        require(selected[field]==digest(ROOT/'config'/file),'Configuration changed since validation')
    require(selected['validation_metrics_sha256']==digest(REPORT/'validation_candidate_metrics.csv'),'Validation evidence changed')
    built=fold_from(rows,1997,'through_age_10',rules)
    frozen={'status':'frozen_before_final_outcome_evaluation','frozen_at_utc':datetime.now(timezone.utc).isoformat(),
        'authorization':'User requested step 4 including evaluation; previously requested progression after step 2.',
        'selected_candidates':selected['selected_candidates'],'settings':selected['selected_settings'],
        'rules':rules,'evaluation_plan':selected['plan'],'source_sha256':SHA256,
        'code_sha256':code_fingerprints(),'selection_sha256':digest(REPORT/'selection.json'),
        'final_eligible_keys_sha256':json_hash(sorted(target_keys(built))),
        'final_eligible_cells':len(target_keys(built)),
        'final_eligible_insurers':len({k[0] for k in target_keys(built)}),
        'eligibility_snapshot':built['eligibility'],
        'versions':{p:version(p) for p in ('numpy','scikit-learn','duckdb','joblib')},
        'model_selection_rule':'As recorded in evaluation_plan; no retuning after final results.'}
    # Exclusive creation ensures an existing freeze cannot be silently replaced.
    with FREEZE.open('x',encoding='utf-8') as stream:
        json.dump(frozen,stream,indent=2,allow_nan=False)
        stream.write('\n')
    print('Frozen settings and final eligible cells before reading 1998-2006 outcomes.')


def independent_sql_check(con,path,portfolios,table):
    con.read_csv(str(path),header=True,dtype={'GRCODE':'VARCHAR'}).create_view('scoring_csv')
    computed=con.execute('''WITH insurer AS (
        SELECT model,candidate,cutoff,split,GRCODE, SUM(actual_incremental_paid) actual,
        SUM(predicted_incremental_paid)-SUM(actual_incremental_paid) error FROM scoring_csv GROUP BY ALL)
        SELECT model,candidate,cutoff,split,SUM(actual),SUM(error),SUM(ABS(error)) FROM insurer GROUP BY ALL''').fetchall()
    lookup={(r['model'],r['candidate'],r['cutoff'],r['split']):r for r in portfolios}
    require(len(computed)==len(lookup),'SQL metric group mismatch')
    for model,candidate,cutoff,split,actual,error,absolute in computed:
        r=lookup[(model,candidate,cutoff,split)]
        for got,expected in [(actual,r['actual_payments']),(error,r['signed_error']),(absolute,r['sum_absolute_insurer_errors'])]:
            require(math.isclose(got,expected,rel_tol=1e-11,abs_tol=1e-6),'Independent metric reconciliation failed')
    con.execute(f'CREATE OR REPLACE TABLE {table} AS SELECT * FROM scoring_csv')


def final(con,rows):
    require(FREEZE.exists(),'Run validation and freeze before final evaluation')
    frozen=json.loads(FREEZE.read_text())
    require(frozen['code_sha256']==code_fingerprints(),'Code changed since freeze; cannot rerun as the same experiment')
    require(frozen['versions']=={p:version(p) for p in frozen['versions']},'Package versions changed since freeze')
    require(frozen['source_sha256']==SHA256,'Source differs from freeze')
    require(frozen['selection_sha256']==digest(REPORT/'selection.json'),'Selection evidence changed since freeze')
    previous=json.loads((REPORT/'final_manifest.json').read_text()) if (REPORT/'final_manifest.json').exists() else None
    if previous:
        require(previous['freeze_sha256']==digest(FREEZE),'Frozen experiment changed after final evaluation')
    built=fold_from(rows,1997,'through_age_10',frozen['rules'])
    expected=target_keys(built)
    require(json_hash(sorted(expected))==frozen['final_eligible_keys_sha256'],'Final eligible keys changed')
    models,_=fit_models(built['training'],frozen['settings'])
    predictions=[]
    for name in MODEL_NAMES:
        result=forecast(name,models[name],built['training'],built['eligibility'],frozen['settings'])
        for r in result:
            r.update(candidate=frozen['selected_candidates'][name],split='final_holdout')
        predictions.extend(result)
        joblib.dump(models[name],OUT/f'{name}_1997.joblib')
    save_csv(OUT/'final_predictions_before_scoring.csv',predictions)
    prediction_hash=digest(OUT/'final_predictions_before_scoring.csv')
    if previous:
        require(prediction_hash==previous['prediction_sha256'],'Frozen rerun predictions changed')
    forecast_saved_at=datetime.now(timezone.utc).isoformat()
    # FIRST numerical access to post-1997 outcomes in this evaluation workflow.
    outcome_rows=load_rows(con,2006)
    # Verify the full staging copy now, after the freeze and predictions have been persisted.
    import csv
    with (ROOT/'data/raw/ppauto_pos.csv').open(newline='',encoding='utf-8-sig') as stream:
        source=[{c:r[c] if c in ('GRCODE','GRNAME') else int(r[c]) for c in outcome_rows[0]} for r in csv.DictReader(stream)]
    columns=list(outcome_rows[0])
    require(Counter(tuple(r[c] for c in columns) for r in source)==Counter(tuple(r[c] for c in columns) for r in outcome_rows),
            'Full outcome staging copy differs from source')
    actuals=actual_increments(outcome_rows)
    scored=[]
    for name in MODEL_NAMES:
        scored.extend(score([r for r in predictions if r['model']==name],actuals,expected))
    insurers,portfolios=aggregate(scored)
    # Reconcile every actual and predicted outstanding trajectory independently.
    endpoint={(r['GRCODE'],r['AccidentYear']):r['CumPaidLoss_B'] for r in outcome_rows if r['DevelopmentLag']==10}
    latest={(r['GRCODE'],r['AccidentYear']):r['cumulative_paid'] for r in built['training']}
    from collections import defaultdict
    trajectories=defaultdict(list)
    for r in scored:
        trajectories[(r['model'],r['GRCODE'],r['AccidentYear'])].append(r)
    for (_,code,ay),records in trajectories.items():
        require(math.fsum(r['actual_incremental_paid'] for r in records)==endpoint[(code,ay)]-latest[(code,ay)],
                'Actual outstanding arithmetic mismatch')
        last=max(records,key=lambda r:r['DevelopmentLag'])
        require(math.isclose(math.fsum(r['predicted_incremental_paid'] for r in records),
                            last['predicted_cumulative_paid']-latest[(code,ay)],rel_tol=1e-10,abs_tol=1e-6),
                'Predicted outstanding arithmetic mismatch')
    save_csv(OUT/'final_scored_cells.csv',scored)
    save_csv(REPORT/'final_insurer_results.csv',insurers)
    save_csv(REPORT/'final_portfolio_metrics.csv',portfolios)
    save_csv(OUT/'final_chain_ladder_factors.csv',models['chain_ladder'].audit)
    independent_sql_check(con,OUT/'final_scored_cells.csv',portfolios,'evaluation_final_cells')
    import csv
    with (REPORT/'validation_candidate_metrics.csv').open(newline='') as stream:
        validation=[]
        for r in csv.DictReader(stream):
            for c in ('cutoff',): r[c]=int(r[c])
            for c in ('actual_payments','signed_error','sum_absolute_insurer_errors'): r[c]=float(r[c])
            validation.append(r)
    independent_sql_check(con,OUT/'validation_scored_cells.csv',validation,'evaluation_validation_cells')
    for path,table in [(REPORT/'final_insurer_results.csv','evaluation_final_insurers'),
                       (REPORT/'final_portfolio_metrics.csv','evaluation_final_portfolio')]:
        con.read_csv(str(path),header=True).create_view('aggregate_csv')
        con.execute(f'CREATE OR REPLACE TABLE {table} AS SELECT * FROM aggregate_csv')
    result={'status':'completed_frozen_final_evaluation','completed_at_utc':datetime.now(timezone.utc).isoformat(),
        'freeze_sha256':digest(FREEZE),'frozen_at_utc':frozen['frozen_at_utc'],
        'forecasts_persisted_before_outcomes_at_utc':forecast_saved_at,
        'prediction_sha256':prediction_hash,'scored_cells_sha256':digest(OUT/'final_scored_cells.csv'),
        'actual_outstanding_reconciliation':'pass','predicted_outstanding_reconciliation':'pass',
        'independent_sql_metrics':'pass','eligible_cells_per_model':len(expected),'scored_rows':len(scored),
        'reconciled_model_trajectories':len(trajectories),'recommendations':recommendations(portfolios),
        'frozen_rerun_predictions_identical': True if previous else None,
        'negative_final_predictions':{n:sum(r['predicted_incremental_paid']<0 for r in scored if r['model']==n) for n in MODEL_NAMES},
        'final_metrics':portfolios}
    if previous:
        require(result['scored_cells_sha256']==previous['scored_cells_sha256'],'Frozen rerun scores changed')
    save_json(REPORT/'final_manifest.json',result)
    print(json.dumps({'metrics':portfolios,'recommendations':result['recommendations']},indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['validate','freeze','final'])
    args=parser.parse_args()
    REPORT.mkdir(parents=True,exist_ok=True); OUT.mkdir(parents=True,exist_ok=True)
    rules=json.loads((ROOT/'config/triangle_rules.json').read_text())
    base=json.loads((ROOT/'config/model_settings.json').read_text())
    plan=json.loads((ROOT/'config/evaluation_plan.json').read_text())
    with duckdb.connect(str(ROOT/'data/processed/claims.duckdb')) as con:
        rows=check_source(con)
        if args.stage=='validate': validate(con,rows,rules,base,plan)
        elif args.stage=='freeze': freeze(rows,rules)
        else: final(con,rows)


if __name__=='__main__':
    main()
