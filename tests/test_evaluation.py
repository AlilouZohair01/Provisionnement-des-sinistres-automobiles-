import pytest

from scripts.evaluation import actual_increments, score, aggregate, candidate_ranking, recommendations


def row(code,actual,predicted,age=2):
    return {'model':'chain_ladder','candidate':'fixed','cutoff':1997,'split':'final_holdout',
            'GRCODE':code,'AccidentYear':1997-age+2,'DevelopmentLag':age,
            'actual_incremental_paid':actual,'predicted_incremental_paid':predicted}


def test_portfolio_cancellation_and_absolute_insurer_error():
    insurers,portfolio=aggregate([row('1',100,120),row('2',100,80)])
    assert len(insurers)==2
    assert portfolio[0]['portfolio_error_percent']==0
    assert portfolio[0]['signed_bias_percent']==0
    assert portfolio[0]['aggregate_insurer_error_percent']==20
    assert portfolio[0]['cancellation_amount']==40


def test_absolute_error_is_taken_after_aggregation_within_insurer():
    _,p=aggregate([row('1',100,120),row('1',100,80,3)])
    assert p[0]['aggregate_insurer_error_percent']==0


@pytest.mark.parametrize('actual',[0,-100])
def test_nonpositive_denominator_disables_percentages(actual):
    _,p=aggregate([row('1',actual,20)])
    assert p[0]['portfolio_error_percent'] is None
    assert p[0]['signed_error']==20-actual
    assert recommendations(p)=={'portfolio_use':None,'insurer_review':None}


def test_signed_bias_and_negative_actuals_preserved():
    _,p=aggregate([row('1',100,80),row('2',-10,-5)])
    assert p[0]['actual_payments']==90
    assert p[0]['signed_bias_percent']==pytest.approx(-100*15/90)
    assert p[0]['aggregate_insurer_error_percent']==pytest.approx(100*25/90)


def test_actual_increments_and_outstanding_identity():
    rows=[{'GRCODE':'1','AccidentYear':1997,'DevelopmentLag':i+1,'CumPaidLoss_B':p}
          for i,p in enumerate([100,150,140])]
    increments=actual_increments(rows)
    assert list(increments.values())==[100,50,-10]
    assert sum(v for k,v in increments.items() if k[2]>1)==140-100


def test_score_rejects_missing_or_duplicate_coverage():
    p={'GRCODE':'1','AccidentYear':1997,'DevelopmentLag':2,'predicted_incremental_paid':20}
    keys={('1',1997,2),('2',1997,2)}
    with pytest.raises(ValueError,match='coverage'):
        score([p],{('1',1997,2):10},keys)
    with pytest.raises(ValueError,match='duplicate'):
        score([p,p],{('1',1997,2):10},keys)


def test_selection_uses_all_folds_equal_weight_then_other_metric():
    records=[{'candidate':candidate,'model':'gradient_boosting','cutoff':year,
              'aggregate_insurer_error_percent':10,'portfolio_error_percent':error}
             for candidate,error in [('a',3),('b',2)] for year in [1994,1995,1996]]
    assert candidate_ranking(records,{'a':0,'b':1})[0]['candidate']=='b'


def test_recommendation_ranks_unrounded_values():
    rows=[{'model':'chain_ladder','portfolio_error_percent':1.004,'aggregate_insurer_error_percent':3},
          {'model':'gradient_boosting','portfolio_error_percent':1.003,'aggregate_insurer_error_percent':4}]
    assert recommendations(rows)=={'portfolio_use':'gradient_boosting','insurer_review':'chain_ladder'}
