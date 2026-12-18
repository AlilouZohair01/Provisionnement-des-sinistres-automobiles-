from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_csv(path, fields, records):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def build_fold(rows, cutoff, horizon, start=1988, end=1997, max_age=10):
    """Only observed payment values enter this function's decisions and outputs.

    Future rows are ignored even when their values are invalid or changed. Target keys
    are generated from the declared horizon, not discovered from future outcomes.
    """
    require(horizon in ('next_calendar_year', 'through_age_10'), 'Unknown horizon')
    observed = [dict(r) for r in rows if r['DevelopmentYear'] <= cutoff]
    require(bool(observed), 'No observed records')
    lookup = {}
    names = {}
    for r in observed:
        key = (r['GRCODE'], r['AccidentYear'], r['DevelopmentLag'])
        require(key not in lookup, 'Duplicate observed key')
        require(start <= key[1] <= min(end, cutoff), 'Accident year outside fold scope')
        require(1 <= key[2] <= max_age, 'Invalid development lag')
        require(r['DevelopmentYear'] == key[1] + key[2] - 1, 'Calendar/lag mismatch')
        require(isinstance(r['CumPaidLoss_B'], int), 'Paid amount must be an integer')
        require(r['GRCODE'] not in names or names[r['GRCODE']] == r['GRNAME'], 'Inconsistent entity name')
        lookup[key] = r
        names[r['GRCODE']] = r['GRNAME']
    codes = sorted(names, key=int)
    training, wide, reconciliation = [], [], []
    local = defaultdict(lambda: [0, 0, 0])
    pooled = defaultdict(lambda: [0, 0, 0])
    for code in codes:
        for ay in range(start, min(end, cutoff) + 1):
            latest = min(max_age, cutoff - ay + 1)
            previous, increments = 0, []
            triangle = {'cutoff': cutoff, 'GRCODE': code, 'GRNAME': names[code], 'AccidentYear': ay}
            triangle.update({f'age_{age}': None for age in range(1, max_age + 1)})
            for age in range(1, latest + 1):
                require((code, ay, age) in lookup, 'Missing observed triangle cell')
                r = lookup[(code, ay, age)]
                paid = r['CumPaidLoss_B']
                increment = paid - previous
                training.append({'cutoff': cutoff, 'GRCODE': code, 'GRNAME': names[code],
                    'AccidentYear': ay, 'DevelopmentYear': r['DevelopmentYear'], 'DevelopmentLag': age,
                    'cumulative_paid': paid, 'incremental_paid': increment, 'status': 'observed'})
                triangle[f'age_{age}'] = paid
                increments.append(increment)
                if age > 1:
                    for group in (local[(code, age-1)], pooled[age-1]):
                        group[0] += 1
                        group[1] += previous
                        group[2] += paid
                previous = paid
            require(sum(increments) == previous, 'Cumulative/incremental reconciliation failed')
            wide.append(triangle)
            reconciliation.append({'cutoff': cutoff, 'GRCODE': code, 'AccidentYear': ay,
                                   'latest_age': latest, 'difference': sum(increments)-previous})

    def supported(stats):
        n, denominator, numerator = stats
        return n > 0 and denominator > 0 and numerator >= 0

    support, source_by_age = [], {}
    for code in codes:
        for age in range(1, max_age):
            own, pool = local[(code, age)], pooled[age]
            source = 'individual' if supported(own) else ('pooled' if supported(pool) else 'unsupported')
            source_by_age[(code, age)] = source
            support.append({'cutoff': cutoff, 'GRCODE': code, 'from_age': age, 'to_age': age+1,
                            'individual_pair_count': own[0], 'individual_denominator': own[1],
                            'individual_numerator': own[2], 'pooled_pair_count': pool[0],
                            'pooled_denominator': pool[1], 'pooled_numerator': pool[2], 'source': source})
    eligibility = []
    for code in codes:
        for ay in range(start, min(end, cutoff) + 1):
            latest = min(max_age, cutoff-ay+1)
            last = min(max_age, latest+1) if horizon == 'next_calendar_year' else max_age
            for age in range(latest+1, last+1):
                transitions = range(latest, age)
                unsupported = [str(a) for a in transitions if source_by_age[(code, a)] == 'unsupported']
                fallback = any(source_by_age[(code, a)] == 'pooled' for a in transitions)
                eligibility.append({'cutoff': cutoff, 'GRCODE': code, 'AccidentYear': ay,
                    'DevelopmentYear': ay+age-1, 'DevelopmentLag': age, 'status': 'holdout_candidate',
                    'eligible': not unsupported, 'requires_pooled_fallback': fallback,
                    'reason': 'supported' if not unsupported else 'no_training_support_from_age_'+'_'.join(unsupported)})
    return {'training': training, 'wide': wide, 'support': support,
            'eligibility': eligibility, 'reconciliation': reconciliation}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=ROOT/'data/processed/claims.duckdb')
    args = parser.parse_args()
    require(args.database.exists(), 'Run scripts/intake.py first')
    rule_path = ROOT/'config/triangle_rules.json'
    config = json.loads(rule_path.read_text(encoding='utf-8'))
    manifest = json.loads((ROOT/'data/metadata/source_manifest.json').read_text(encoding='utf-8'))
    source_path = ROOT/'data/raw/ppauto_pos.csv'
    require(hashlib.sha256(source_path.read_bytes()).hexdigest() == manifest['sha256'], 'Raw source changed')
    with duckdb.connect(str(args.database)) as con:
        cursor = con.execute('SELECT * FROM raw_ppauto')
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        # Validate that the staged database still contains exactly the verified source.
        with source_path.open(encoding='utf-8-sig', newline='') as stream:
            source_rows = [{c: r[c] if c in ('GRCODE', 'GRNAME') else int(r[c]) for c in columns}
                           for r in csv.DictReader(stream)]
        require(Counter(tuple(r[c] for c in columns) for r in rows) ==
                Counter(tuple(r[c] for c in columns) for r in source_rows), 'Staged database differs from source')
        all_results = {key: [] for key in ('training', 'wide', 'support', 'eligibility', 'reconciliation')}
        summaries = []
        for fold in config['folds']:
            result = build_fold(rows, fold['cutoff'], fold['horizon'], config['accident_year_start'],
                                config['accident_year_end'], config['max_development_lag'])
            for key in all_results:
                all_results[key].extend(result[key])
            eligible = [r for r in result['eligibility'] if r['eligible']]
            summaries.append({'cutoff': fold['cutoff'], 'split': fold['split'], 'horizon': fold['horizon'],
                'entities': len({r['GRCODE'] for r in result['training']}),
                'observed_cells': len(result['training']), 'candidate_cells': len(result['eligibility']),
                'eligible_cells': len(eligible), 'excluded_cells': len(result['eligibility'])-len(eligible),
                'entities_with_eligible_cells': len({r['GRCODE'] for r in eligible}),
                'eligible_cells_requiring_pooled_fallback': sum(r['requires_pooled_fallback'] for r in eligible),
                'reconciled_trajectories': len(result['reconciliation'])})
        out = ROOT/'data/processed/triangles'
        out.mkdir(parents=True, exist_ok=True)
        reports = ROOT/'reports/triangles'
        reports.mkdir(parents=True, exist_ok=True)
        # CSVs are machine-readable extracts, not authored Excel workbooks.
        table_map = {'training': 'triangle_observed', 'wide': 'triangle_cumulative_wide',
                     'support': 'triangle_support', 'eligibility': 'triangle_eligibility',
                     'reconciliation': 'triangle_reconciliation'}
        con.execute('BEGIN TRANSACTION')
        try:
            for key, table in table_map.items():
                records = all_results[key]
                path = out/f'{table}.csv'
                write_csv(path, list(records[0]), records)
                types = {c: 'VARCHAR' if c in ('GRCODE','GRNAME','status','source','reason') else
                         'BOOLEAN' if c in ('eligible','requires_pooled_fallback') else 'BIGINT'
                         for c in records[0]}
                con.read_csv(str(path), header=True, columns=types).create_view('incoming_triangle')
                con.execute(f'CREATE OR REPLACE TABLE {table} AS SELECT * FROM incoming_triangle')
            # Separate outcome view: only later scoring code should read this.
            con.execute('''CREATE OR REPLACE VIEW scoring_actuals_restricted AS
                SELECT GRCODE, AccidentYear, DevelopmentYear, DevelopmentLag,
                    CumPaidLoss_B AS cumulative_paid,
                    CumPaidLoss_B - COALESCE(LAG(CumPaidLoss_B) OVER
                    (PARTITION BY GRCODE, AccidentYear ORDER BY DevelopmentLag), 0) AS incremental_paid
                FROM raw_ppauto''')
            # Independent SQL recomputation from observed rows only, per cutoff.
            for fold in config['folds']:
                cutoff = fold['cutoff']
                expected = con.execute('''SELECT GRCODE, AccidentYear, DevelopmentLag, CumPaidLoss_B,
                    CumPaidLoss_B - COALESCE(LAG(CumPaidLoss_B) OVER
                    (PARTITION BY GRCODE, AccidentYear ORDER BY DevelopmentLag), 0)
                    FROM raw_ppauto WHERE DevelopmentYear <= ?''', [cutoff]).fetchall()
                actual = con.execute('''SELECT GRCODE, AccidentYear, DevelopmentLag,
                    cumulative_paid, incremental_paid FROM triangle_observed WHERE cutoff = ?''', [cutoff]).fetchall()
                require(Counter(expected) == Counter(actual), 'Independent SQL triangle reconciliation failed')
            con.execute('COMMIT')
        except Exception:
            con.execute('ROLLBACK')
            raise
    write_csv(reports/'fold_summary.csv', list(summaries[0]), summaries)
    excluded = [r for r in all_results['eligibility'] if not r['eligible']]
    write_csv(reports/'exclusions.csv', list(all_results['eligibility'][0]), excluded)
    verification = {'rules_status': config['status'], 'source_sha256': manifest['sha256'],
        'rules_sha256': hashlib.sha256(rule_path.read_bytes()).hexdigest(),
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'completed_at_utc': datetime.now(timezone.utc).isoformat(), 'duckdb': duckdb.__version__,
        'folds': summaries, 'reconciliation_failures': 0, 'independent_sql_comparison': 'pass',
        'future_outcome_values_exported': False, 'models_fitted': False,
        'scoring_view_note': 'Logical separation only, not an access-control boundary. No actual holdout totals computed.'}
    (reports/'verification.json').write_text(json.dumps(verification, indent=2)+'\n', encoding='utf-8')
    example = [r for r in all_results['wide'] if r['cutoff'] == 1997 and r['GRCODE'] == '43']
    lines = ['# Example cumulative paid triangle', '', 'Entity 43; valuation 31 December 1997.',
             'Original source units (Schedule P convention: USD thousands). A dash means future/unobserved, not zero.', '',
             '| Accident year | '+' | '.join(str(i) for i in range(1,11))+' |',
             '| --- | '+' | '.join(['---:']*10)+' |']
    for r in example:
        lines.append('| '+str(r['AccidentYear'])+' | '+' | '.join('-' if r[f'age_{a}'] is None else
                     str(r[f'age_{a}']) for a in range(1,11))+' |')
    (reports/'example_triangle.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps(summaries, indent=2))


if __name__ == '__main__':
    main()
