from collections import defaultdict
import math

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = ['development_age', 'accident_year_offset', 'previous_cumulative_paid', 'previous_incremental_paid']
MODEL_NAMES = ('chain_ladder', 'linear_regression', 'gradient_boosting')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def histories(training):
    grouped = defaultdict(list)
    seen = set()
    for row in training:
        key = (row['GRCODE'], row['AccidentYear'], row['DevelopmentLag'])
        require(key not in seen, 'Duplicate training key')
        seen.add(key)
        require(row['DevelopmentYear'] <= row['cutoff'], 'Future payment in training')
        require(row['DevelopmentYear'] == row['AccidentYear']+row['DevelopmentLag']-1, 'Invalid training calendar')
        require(math.isfinite(row['cumulative_paid']) and math.isfinite(row['incremental_paid']), 'Nonfinite training amount')
        grouped[key[:2]].append(row)
    require(bool(grouped), 'Empty training set')
    for records in grouped.values():
        records.sort(key=lambda r: r['DevelopmentLag'])
        require([r['DevelopmentLag'] for r in records] == list(range(1,len(records)+1)), 'Nonconsecutive training ages')
        prior = 0
        for r in records:
            require(math.isclose(r['cumulative_paid']-prior, r['incremental_paid'], abs_tol=1e-8), 'Invalid incremental arithmetic')
            prior = r['cumulative_paid']
    return grouped


def feature_vector(age, ay, cumulative, increment, year_origin):
    return [age, ay-year_origin, cumulative, increment]


def training_matrix(training, settings):
    require(settings['features'] == FEATURES, 'Unsupported feature configuration')
    require(settings['minimum_training_age'] == 2, 'Baseline predicts development after age 1')
    x, y, keys = [], [], []
    for (code, ay), records in sorted(histories(training).items()):
        for previous, current in zip(records, records[1:]):
            x.append(feature_vector(current['DevelopmentLag'], ay, previous['cumulative_paid'],
                                    previous['incremental_paid'], settings['year_origin']))
            y.append(current['incremental_paid'])
            keys.append((code, ay, current['DevelopmentLag']))
    require(bool(x), 'No consecutive training pairs for regression')
    return np.asarray(x, dtype=float), np.asarray(y, dtype=float), keys


class ChainLadder:
    """Volume-weighted factors with the explicit step-2 pooled fallback policy."""
    def fit(self, training):
        groups = histories(training)
        own = defaultdict(lambda: [0, 0.0, 0.0])
        pool = defaultdict(lambda: [0, 0.0, 0.0])
        for (code, _), records in groups.items():
            for a, b in zip(records, records[1:]):
                for stats in (own[(code, a['DevelopmentLag'])], pool[a['DevelopmentLag']]):
                    stats[0] += 1
                    stats[1] += a['cumulative_paid']
                    stats[2] += b['cumulative_paid']
        def valid(stats):
            return stats[0] > 0 and stats[1] > 0 and stats[2] >= 0
        self.factors = {}
        self.audit = []
        for code in sorted({key[0] for key in groups}):
            for age in range(1,10):
                local, pooled = own[(code,age)], pool[age]
                source = 'individual' if valid(local) else 'pooled' if valid(pooled) else 'unsupported'
                selected = local if source == 'individual' else pooled
                factor = selected[2]/selected[1] if source != 'unsupported' else None
                self.factors[(code,age)] = (factor,source)
                self.audit.append({'GRCODE': code, 'from_age': age, 'to_age': age+1, 'source': source,
                    'factor': factor, 'individual_pairs': local[0], 'individual_denominator': local[1],
                    'individual_numerator': local[2], 'pooled_pairs': pooled[0],
                    'pooled_denominator': pooled[1], 'pooled_numerator': pooled[2]})
        return self

    def next_increment(self, code, age, cumulative):
        factor, source = self.factors.get((code,age-1), (None,'unsupported'))
        require(factor is not None, f'Unsupported Chain-Ladder transition for {code}: {age-1}->{age}')
        return cumulative * (factor-1), source


def fit_models(training, settings):
    require(len({r['cutoff'] for r in training}) == 1, 'Training must contain exactly one cutoff')
    require(not settings['premium_used'] and not settings['clip_negative_predictions'], 'Unsupported baseline policy')
    x, y, keys = training_matrix(training, settings)
    linear = make_pipeline(StandardScaler(), LinearRegression(**settings['linear_regression']))
    boosting = GradientBoostingRegressor(random_state=settings['seed'], **settings['gradient_boosting'])
    models = {'chain_ladder': ChainLadder().fit(training),
              'linear_regression': linear.fit(x,y), 'gradient_boosting': boosting.fit(x,y)}
    return models, {'regression_training_rows': len(y), 'training_keys': keys, 'feature_names': FEATURES}


def forecast(model_name, model, training, targets, settings):
    """Advance each trajectory with its own previous predictions, never future actuals."""
    require(model_name in MODEL_NAMES, 'Unknown model')
    grouped = histories(training)
    cutoffs = {r['cutoff'] for r in training}
    require(len(cutoffs) == 1, 'Mixed training cutoffs')
    cutoff = next(iter(cutoffs))
    wanted = defaultdict(set)
    for t in targets:
        require(t['cutoff'] == cutoff, 'Target cutoff mismatch')
        if not t['eligible']:
            continue
        require(t['AccidentYear'] <= cutoff < t['DevelopmentYear'], 'Target outside forecast horizon')
        require(t['DevelopmentYear'] == t['AccidentYear']+t['DevelopmentLag']-1, 'Invalid target calendar')
        require(1 < t['DevelopmentLag'] <= 10, 'Invalid target age')
        key = (t['GRCODE'],t['AccidentYear'])
        require(t['DevelopmentLag'] not in wanted[key], 'Duplicate target key')
        wanted[key].add(t['DevelopmentLag'])
    result = []
    for (code, ay), ages in sorted(wanted.items()):
        require((code,ay) in grouped, 'Target has no observed trajectory')
        latest = grouped[(code,ay)][-1]
        require(min(ages) > latest['DevelopmentLag'], 'Target already observed')
        cumulative, increment = float(latest['cumulative_paid']), float(latest['incremental_paid'])
        for age in range(latest['DevelopmentLag']+1, max(ages)+1):
            prior_cumulative, prior_increment = cumulative, increment
            if model_name == 'chain_ladder':
                increment, source = model.next_increment(code,age,cumulative)
            else:
                vector = feature_vector(age,ay,cumulative,increment,settings['year_origin'])
                increment = float(model.predict(np.asarray([vector], dtype=float))[0])
                source = 'pooled_regression'
            cumulative += increment
            require(math.isfinite(increment) and math.isfinite(cumulative), 'Nonfinite forecast')
            if age in ages:
                result.append({'model': model_name, 'cutoff': cutoff, 'GRCODE': code, 'GRNAME': latest['GRNAME'],
                    'AccidentYear': ay, 'DevelopmentYear': ay+age-1, 'DevelopmentLag': age,
                    'latest_observed_cumulative': latest['cumulative_paid'], 'latest_observed_age': latest['DevelopmentLag'],
                    'previous_cumulative_input': prior_cumulative, 'previous_incremental_input': prior_increment,
                    'lag_input_origin': 'observed' if age == latest['DevelopmentLag']+1 else 'predicted',
                    'predicted_incremental_paid': increment, 'predicted_cumulative_paid': cumulative,
                    'factor_source': source, 'eligible': True})
    return result
