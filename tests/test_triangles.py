from copy import deepcopy

import pytest

from scripts.triangles import build_fold


@pytest.fixture
def small_square():
    """Hand-worked 3x3 triangles: one signed history and one zero history."""
    values = {2000: [100, 150, 140], 2001: [80, 120, 999], 2002: [60, 888, 999]}
    return [{'GRCODE': code, 'GRNAME': f'Entity {code}', 'AccidentYear': ay,
             'DevelopmentYear': ay+age-1, 'DevelopmentLag': age,
             'CumPaidLoss_B': amount if code == '1' else 0}
            for code in ('1', '2') for ay, trajectory in values.items()
            for age, amount in enumerate(trajectory, 1)]


def build(rows, cutoff=2002, horizon='through_age_10'):
    return build_fold(rows, cutoff, horizon, start=2000, end=2002, max_age=3)


def test_hand_worked_signed_increments_and_mask(small_square):
    result = build(small_square)
    actual = [r['incremental_paid'] for r in result['training'] if r['GRCODE'] == '1']
    assert actual == [100, 50, -10, 80, 40, 60]
    assert all(r['difference'] == 0 for r in result['reconciliation'])
    newest = next(r for r in result['wide'] if r['GRCODE'] == '1' and r['AccidentYear'] == 2002)
    assert [newest[f'age_{a}'] for a in (1, 2, 3)] == [60, None, None]
    zero = next(r for r in result['wide'] if r['GRCODE'] == '2' and r['AccidentYear'] == 2002)
    assert zero['age_1'] == 0 and zero['age_2'] is None


@pytest.mark.parametrize('cutoff', [2000, 2001, 2002])
def test_future_payment_perturbation_cannot_change_outputs(small_square, cutoff):
    original = build(small_square, cutoff)
    changed = deepcopy(small_square)
    for r in changed:
        if r['DevelopmentYear'] > cutoff:
            r['CumPaidLoss_B'] = -987654321
    assert build(changed, cutoff) == original
    # Future target rows are not even required to derive training or target membership.
    assert build([r for r in changed if r['DevelopmentYear'] <= cutoff], cutoff) == original


def test_zero_history_uses_pooled_support_without_excluding_entity(small_square):
    result = build(small_square)
    support = [r for r in result['support'] if r['GRCODE'] == '2']
    assert [r['source'] for r in support] == ['pooled', 'pooled']
    assert (support[0]['pooled_denominator'], support[0]['pooled_numerator']) == (180, 270)
    targets = [r for r in result['eligibility'] if r['GRCODE'] == '2']
    assert len(targets) == 3 and all(r['eligible'] and r['requires_pooled_fallback'] for r in targets)


def test_early_fold_excludes_unsupported_age_and_new_accident_year(small_square):
    result = build(small_square, 2001, 'next_calendar_year')
    assert len(result['training']) == 6
    assert len(result['eligibility']) == 4
    for r in result['eligibility']:
        assert r['DevelopmentYear'] == 2002
        assert r['AccidentYear'] <= 2001
        assert r['eligible'] == (r['AccidentYear'] == 2001)
        if not r['eligible']:
            assert r['reason'] == 'no_training_support_from_age_2'


def test_nonpositive_denominator_is_not_valid_support(small_square):
    for r in small_square:
        if r['DevelopmentLag'] == 1:
            r['CumPaidLoss_B'] = -abs(r['CumPaidLoss_B'])
    result = build(small_square)
    assert all(r['source'] == 'unsupported' for r in result['support'] if r['from_age'] == 1)


@pytest.mark.parametrize('fault', ['missing', 'duplicate', 'calendar', 'amount'])
def test_invalid_observed_data_fails(small_square, fault):
    if fault == 'missing':
        small_square.pop(0)
    elif fault == 'duplicate':
        small_square.append(dict(small_square[0]))
    elif fault == 'calendar':
        small_square[0]['DevelopmentYear'] = 1999
    else:
        small_square[0]['CumPaidLoss_B'] = None
    with pytest.raises(ValueError):
        build(small_square)
