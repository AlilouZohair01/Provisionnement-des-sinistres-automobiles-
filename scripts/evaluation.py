"""Scoring and aggregation, kept separate from feature construction and prediction."""
from collections import defaultdict
from math import fsum, isfinite


def require(condition, message):
    if not condition:
        raise ValueError(message)


def actual_increments(rows):
    histories = defaultdict(dict)
    for r in rows:
        key = (r['GRCODE'],r['AccidentYear'])
        age = r['DevelopmentLag']
        require(age not in histories[key], 'Duplicate actual key')
        histories[key][age] = r['CumPaidLoss_B']
    result = {}
    for (code,ay), amounts in histories.items():
        require(sorted(amounts) == list(range(1,max(amounts)+1)), 'Missing actual development age')
        previous = 0
        for age in sorted(amounts):
            require(isfinite(amounts[age]), 'Nonfinite actual')
            result[(code,ay,age)] = amounts[age]-previous
            previous = amounts[age]
    return result


def score(predictions, actuals, expected_keys):
    require(len(predictions) == len(expected_keys), 'Prediction coverage/count mismatch')
    found = set()
    result = []
    for p in predictions:
        key = (p['GRCODE'],p['AccidentYear'],p['DevelopmentLag'])
        require(key in expected_keys and key not in found, 'Unexpected or duplicate prediction key')
        require(key in actuals, 'Missing actual outcome')
        found.add(key)
        predicted, actual = p['predicted_incremental_paid'], actuals[key]
        require(isfinite(predicted) and isfinite(actual), 'Nonfinite scored value')
        error = predicted-actual
        result.append({**p,'actual_incremental_paid':actual,'signed_error':error,'absolute_cell_error':abs(error)})
    require(found == expected_keys, 'Incomplete forecast coverage')
    return result


def aggregate(scored):
    groups = defaultdict(list)
    for r in scored:
        groups[(r['model'],r['candidate'],r['cutoff'],r['split'],r['GRCODE'])].append(r)
    insurers = []
    for (model,candidate,cutoff,split,code), records in sorted(groups.items()):
        actual = fsum(r['actual_incremental_paid'] for r in records)
        predicted = fsum(r['predicted_incremental_paid'] for r in records)
        error = predicted-actual
        insurers.append({'model':model,'candidate':candidate,'cutoff':cutoff,'split':split,
            'GRCODE':code,'GRNAME':records[0].get('GRNAME',code),'eligible_cells':len(records),
            'actual_payments':actual,'predicted_payments':predicted,'signed_error':error,
            'absolute_insurer_error':abs(error)})
    portfolio_groups = defaultdict(list)
    for r in insurers:
        portfolio_groups[(r['model'],r['candidate'],r['cutoff'],r['split'])].append(r)
    portfolios = []
    for (model,candidate,cutoff,split), records in sorted(portfolio_groups.items()):
        actual = fsum(r['actual_payments'] for r in records)
        predicted = fsum(r['predicted_payments'] for r in records)
        error = fsum(r['signed_error'] for r in records)
        absolute = fsum(r['absolute_insurer_error'] for r in records)
        percent = lambda value: 100*value/actual if actual > 0 else None
        portfolios.append({'model':model,'candidate':candidate,'cutoff':cutoff,'split':split,
            'insurers':len(records),'eligible_cells':sum(r['eligible_cells'] for r in records),
            'actual_payments':actual,'predicted_payments':predicted,'signed_error':error,
            'sum_absolute_insurer_errors':absolute,'portfolio_error_percent':percent(abs(error)),
            'signed_bias_percent':percent(error),'aggregate_insurer_error_percent':percent(absolute),
            'cancellation_amount':max(0,absolute-abs(error))})
    return insurers,portfolios


def candidate_ranking(portfolios, candidate_order):
    by_candidate = defaultdict(list)
    for r in portfolios:
        by_candidate[r['candidate']].append(r)
    ranking = []
    for candidate,records in by_candidate.items():
        require({r['cutoff'] for r in records} == {1994,1995,1996} and len(records)==3,
                'Candidate must have exactly three validation folds')
        require(all(r['aggregate_insurer_error_percent'] is not None for r in records), 'Undefined selection metric')
        ranking.append({'model':records[0]['model'],'candidate':candidate,
            'mean_aggregate_insurer_error_percent':fsum(r['aggregate_insurer_error_percent'] for r in records)/3,
            'mean_portfolio_error_percent':fsum(r['portfolio_error_percent'] for r in records)/3,
            'simplicity_order':candidate_order[candidate]})
    return sorted(ranking,key=lambda r:(r['mean_aggregate_insurer_error_percent'],
                                       r['mean_portfolio_error_percent'],r['simplicity_order']))


def recommendations(portfolios):
    order = {'chain_ladder':0,'linear_regression':1,'gradient_boosting':2}
    valid = [r for r in portfolios if r['portfolio_error_percent'] is not None]
    if not valid:
        return {'portfolio_use':None,'insurer_review':None}
    return {
        'portfolio_use':min(valid,key=lambda r:(r['portfolio_error_percent'],r['aggregate_insurer_error_percent'],order[r['model']]))['model'],
        'insurer_review':min(valid,key=lambda r:(r['aggregate_insurer_error_percent'],r['portfolio_error_percent'],order[r['model']]))['model']}
