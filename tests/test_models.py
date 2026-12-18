import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import chainladder as cl
import joblib

from scripts.models import ChainLadder, fit_models, forecast, training_matrix
from scripts.triangles import build_fold


@pytest.fixture
def settings():
    result = json.loads((Path(__file__).resolve().parents[1]/'config/model_settings.json').read_text())
    result['gradient_boosting']['min_samples_leaf'] = 1
    result['gradient_boosting']['n_estimators'] = 10
    return result


@pytest.fixture
def square():
    values = {2000:[100,150,180],2001:[80,120,9999],2002:[60,9999,9999]}
    return [{'GRCODE':code,'GRNAME':f'Entity {code}','AccidentYear':ay,
             'DevelopmentYear':ay+age-1,'DevelopmentLag':age,'CumPaidLoss_B':paid if code == '1' else 0}
            for code in ('1','2') for ay, amounts in values.items() for age,paid in enumerate(amounts,1)]


def fold(square):
    return build_fold(square,2002,'through_age_10',2000,2002,3)


def test_hand_worked_chain_ladder_and_pooled_fallback(square, settings):
    built = fold(square)
    model = ChainLadder().fit(built['training'])
    assert model.factors[('1',1)] == (1.5,'individual')
    assert model.factors[('1',2)] == (1.2,'individual')
    assert model.factors[('2',1)] == (1.5,'pooled')
    result = forecast('chain_ladder',model,built['training'],built['eligibility'],settings)
    amounts = [r['predicted_incremental_paid'] for r in result if r['GRCODE']=='1']
    assert amounts == pytest.approx([24,30,18])
    assert sum(amounts) == pytest.approx((144-120)+(108-60))
    assert all(r['predicted_incremental_paid']==0 for r in result if r['GRCODE']=='2')


def test_chainladder_package_reference(square):
    built = fold(square)
    df = pd.DataFrame([{'origin':r['AccidentYear'],'valuation':r['DevelopmentYear'],
                       'paid':r['cumulative_paid']} for r in built['training'] if r['GRCODE']=='1'])
    for column in ('origin','valuation'):
        df[column] = pd.to_datetime(df[column].astype(str),format='%Y')
    triangle = cl.Triangle(df,origin='origin',development='valuation',columns='paid',cumulative=True)
    development = cl.Development(average='volume').fit_transform(triangle)
    assert np.asarray(development.ldf_.values).reshape(-1) == pytest.approx([1.5,1.2])
    benchmark = cl.Chainladder().fit(development)
    assert np.nansum(benchmark.ibnr_.values) == pytest.approx(72)


def test_feature_lags_are_previous_payments_not_current_labels(square,settings):
    x,y,keys = training_matrix(fold(square)['training'],settings)
    first = keys.index(('1',2000,2))
    assert x[first].tolist() == [2,12,100,100]
    assert y[first] == 50
    assert all(key[2]>=2 for key in keys)


def test_recursive_ml_uses_previous_prediction(square,settings):
    class EchoLag:
        def predict(self,x):
            return x[:,3]*0.5
    built=fold(square)
    result=forecast('linear_regression',EchoLag(),built['training'],built['eligibility'],settings)
    newest=[r for r in result if r['GRCODE']=='1' and r['AccidentYear']==2002]
    assert [r['predicted_incremental_paid'] for r in newest] == [30,15]
    assert [r['previous_cumulative_input'] for r in newest] == [60,90]
    assert [r['lag_input_origin'] for r in newest] == ['observed','predicted']


def test_all_models_future_perturbation_and_deterministic_fit(square,settings):
    original=fold(square)
    changed=deepcopy(square)
    for row in changed:
        if row['DevelopmentYear']>2002:
            row['CumPaidLoss_B']=-123456789
    other=fold(changed)
    a,meta_a=fit_models(original['training'],settings)
    b,meta_b=fit_models(other['training'],settings)
    assert meta_a==meta_b
    for name in a:
        first=forecast(name,a[name],original['training'],original['eligibility'],settings)
        second=forecast(name,b[name],other['training'],other['eligibility'],settings)
        assert first==second
    np.testing.assert_array_equal(a['linear_regression'].named_steps['standardscaler'].mean_,
                                  b['linear_regression'].named_steps['standardscaler'].mean_)


def test_signed_predictions_are_not_clipped(square,settings):
    class Negative:
        def predict(self,x):
            return np.full(len(x),-10.0)
    built=fold(square)
    result=forecast('gradient_boosting',Negative(),built['training'],built['eligibility'],settings)
    assert all(r['predicted_incremental_paid']==-10 for r in result)


def test_future_training_row_rejected(square,settings):
    built=fold(square)
    built['training'][0]['cutoff']=1999
    with pytest.raises(ValueError):
        fit_models(built['training'],settings)


def test_unsupported_factor_fails_instead_of_silent_fallback(square):
    model=ChainLadder().fit(fold(square)['training'])
    with pytest.raises(ValueError,match='Unsupported'):
        model.next_increment('1',4,100)


def test_saved_models_reproduce_forecasts(square,settings,tmp_path):
    built=fold(square)
    models,_=fit_models(built['training'],settings)
    for name,model in models.items():
        path=tmp_path/f'{name}.joblib'
        joblib.dump(model,path)
        restored=joblib.load(path)
        assert forecast(name,restored,built['training'],built['eligibility'],settings) == \
               forecast(name,model,built['training'],built['eligibility'],settings)
