"""Fit baseline models on 1994-1996 folds only. No final-holdout fitting or scoring."""
import hashlib
import json
import platform
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import duckdb
import joblib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.models import MODEL_NAMES, fit_models, forecast
from scripts.triangles import build_fold, require, write_csv
from scripts.intake import SHA256


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    start_time = time.perf_counter()
    config_path = ROOT/'config/model_settings.json'
    settings = json.loads(config_path.read_text())
    rule_path = ROOT/'config/triangle_rules.json'
    rules = json.loads(rule_path.read_text())
    tri_evidence = json.loads((ROOT/'reports/triangles/verification.json').read_text())
    require(digest(rule_path) == tri_evidence['rules_sha256'], 'Triangle rules changed; rerun triangles first')
    require(digest(ROOT/'scripts/triangles.py') == tri_evidence['script_sha256'], 'Triangle code changed; rerun triangles first')
    require(digest(ROOT/'data/raw/ppauto_pos.csv') == SHA256, 'Source fingerprint changed')
    out = ROOT/'data/processed/models'
    reports = ROOT/'reports/models'
    out.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    predictions, factors, summaries, fit_logs = [], [], [], []
    with duckdb.connect(str(ROOT/'data/processed/claims.duckdb')) as con:
        # This runner never reads post-1996 payment values, including for integrity checks.
        data = con.execute('''SELECT GRCODE, GRNAME, AccidentYear, DevelopmentYear,
            DevelopmentLag, CumPaidLoss_B FROM raw_ppauto WHERE DevelopmentYear <= 1996''')
        columns = [d[0] for d in data.description]
        rows = [dict(zip(columns,r)) for r in data.fetchall()]
        import csv
        with (ROOT/'data/raw/ppauto_pos.csv').open(newline='',encoding='utf-8-sig') as stream:
            checked = [{c: r[c] if c in ('GRCODE','GRNAME') else int(r[c]) for c in columns}
                       for r in csv.DictReader(stream) if int(r['DevelopmentYear']) <= 1996]
        require(Counter(tuple(r[c] for c in columns) for r in checked) ==
                Counter(tuple(r[c] for c in columns) for r in rows), 'Observed staged source mismatch')
        for fold in rules['folds']:
            if fold['split'] == 'final_holdout':
                continue
            require(fold['cutoff'] <= 1996, 'This baseline runner cannot run the final holdout')
            built = build_fold(rows,fold['cutoff'],fold['horizon'],rules['accident_year_start'],
                               rules['accident_year_end'],rules['max_development_lag'])
            trained, metadata = fit_models(built['training'],settings)
            support_sources = {(r['GRCODE'],r['from_age']):r['source'] for r in built['support']}
            require(all(support_sources[(r['GRCODE'],r['from_age'])] == r['source']
                        for r in trained['chain_ladder'].audit), 'Fitted factor sources differ from eligibility rules')
            expected = {(r['GRCODE'],r['AccidentYear'],r['DevelopmentLag'])
                        for r in built['eligibility'] if r['eligible']}
            for name in MODEL_NAMES:
                result = forecast(name,trained[name],built['training'],built['eligibility'],settings)
                require({(r['GRCODE'],r['AccidentYear'],r['DevelopmentLag']) for r in result} == expected,
                        'Model forecast coverage differs from eligible keys')
                require(len(result) == len(expected), 'Duplicate forecasts')
                for r in result:
                    r['split'] = fold['split']
                predictions.extend(result)
                joblib.dump(trained[name],out/f'{name}_{fold["cutoff"]}.joblib')
                summaries.append({'cutoff': fold['cutoff'], 'split': fold['split'], 'model': name,
                    'training_cells': len(built['training']),
                    'regression_training_rows': metadata['regression_training_rows'] if name != 'chain_ladder' else None,
                    'forecast_cells': len(result), 'eligible_cells': len(expected),
                    'coverage_percent': 100.0,
                    'negative_forecasts': sum(r['predicted_incremental_paid'] < 0 for r in result),
                    'pooled_fallback_cells': sum(r['factor_source'] == 'pooled' for r in result)})
            for record in trained['chain_ladder'].audit:
                factors.append({'cutoff':fold['cutoff'], **record})
            fit_logs.append({'cutoff':fold['cutoff'], 'regression_training_rows':metadata['regression_training_rows'],
                'training_keys_sha256':hashlib.sha256(json.dumps(metadata['training_keys']).encode()).hexdigest(),
                'max_training_calendar_year': max(r['DevelopmentYear'] for r in built['training']),
                'scaler_mean':trained['linear_regression'].named_steps['standardscaler'].mean_.tolist()})
        for filename, table, records in [('validation_forecasts.csv','model_validation_forecasts',predictions),
                                         ('chain_ladder_factors.csv','model_chain_ladder_factors',factors)]:
            path = out/filename
            write_csv(path,list(records[0]),records)
            con.read_csv(str(path),header=True, dtype={'GRCODE':'VARCHAR'}).create_view('incoming_model_output')
            con.execute(f'CREATE OR REPLACE TABLE {table} AS SELECT * FROM incoming_model_output')
    write_csv(reports/'coverage.csv',list(summaries[0]),summaries)
    manifest = {'status':'baseline_implementation_validation_forecasts_only',
        'created_at_utc':datetime.now(timezone.utc).isoformat(), 'source_sha256':SHA256,
        'rules_sha256':digest(rule_path), 'settings_sha256':digest(config_path),
        'code_sha256':{name:digest(ROOT/'scripts'/name) for name in ('models.py','run_models.py','triangles.py')},
        'settings':settings, 'versions':{p:version(p) for p in ('numpy','pandas','scikit-learn','chainladder','duckdb','joblib')},
        'python':sys.version,'platform':platform.platform(), 'folds':fit_logs,
        'forecasts_sha256':digest(out/'validation_forecasts.csv'),
        'elapsed_seconds':round(time.perf_counter()-start_time,3),
        'final_holdout_run':False, 'actual_outcomes_scored':False,
        'chainladder_library_role':'Independent reference verification of standard positive triangles; production factor code implements explicit signed-data and pooled fallback rules.'}
    (reports/'run_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'coverage':summaries,'elapsed_seconds':manifest['elapsed_seconds']},indent=2))


if __name__ == '__main__':
    main()
