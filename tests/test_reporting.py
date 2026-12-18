"""Independent reconciliation of the generated reporting artifacts."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / 'data/processed/reporting'

def test_report_totals_and_yearly_breakdown_reconcile():
    results = pd.read_csv(EXPORT/'Results.csv')
    timeline = pd.read_csv(EXPORT/'Timeline.csv')
    assert len(results) == 438
    assert not results.duplicated(['GRCODE','Model']).any()
    sums = timeline.groupby(['GRCODE','Model'])[['Actual','Predicted']].sum()
    target = results.set_index(['GRCODE','Model'])[['Actual','Predicted']].sort_index()
    np.testing.assert_allclose(sums.sort_index(), target, atol=1e-7)
    for _, group in results.groupby('Model'):
        assert group['Actual'].sum() == 15618034
        np.testing.assert_allclose(group['AbsoluteError'], abs(group['Predicted']-group['Actual']), atol=1e-7)

def test_reserves_are_deduplicated_and_never_asserted_comparable():
    source = pd.read_csv(ROOT/'data/raw/ppauto_pos.csv')
    reserves = pd.read_csv(EXPORT/'Reserves.csv')
    assert len(reserves) == 146
    assert reserves['GRCODE'].is_unique
    assert not reserves['Comparable'].any()
    original = source.groupby('GRCODE')['PostedReserve97_B'].first()
    pd.testing.assert_series_equal(reserves.set_index('GRCODE')['PostedReserveSourceUnits'].sort_index(), original.sort_index(), check_names=False)

def test_shap_reconstructs_every_saved_forecast():
    explanations = pd.read_csv(EXPORT/'shap_cells.csv')
    assert len(explanations) == 6570
    contributions = [c for c in explanations if c.startswith('shap_')]
    assert len(contributions) == 4
    expected = explanations['expected_value'] + explanations[contributions].sum(axis=1)
    np.testing.assert_allclose(expected, explanations['predicted_incremental_paid'], atol=1e-7)

def test_dashboard_fields_exist_and_defaults_cover_both_uses():
    project = ROOT/'reports/reporting/dashboard'
    model = json.loads((project/'Claims.SemanticModel/model.bim').read_text())['model']
    fields = {t['name']: {c['name'] for c in t['columns']} | {m['name'] for m in t.get('measures', [])} for t in model['tables']}
    for table in model['tables']:
        column_types = {c['name']:c['dataType'] for c in table['columns']}
        assert column_types['GRCODE'] == 'string'
        for name in ['Insurer', 'Model', 'InsurerLabel', 'Feature']:
            if name in column_types:
                assert column_types[name] == 'string'
    for path in (project/'Claims.Report/definition/pages').glob('*/visuals/*/visual.json'):
        visual = json.loads(path.read_text())['visual']
        for role in visual.get('query',{}).get('queryState',{}).values():
            for projection in role['projections']:
                field = next(iter(projection['field'].values()))
                assert field['Property'] in fields[field['Expression']['SourceRef']['Entity']]
    measures = {m['name']:m['expression'] for m in model['tables'][0]['measures']}
    assert '"Gradient boosting"' in measures['Forecast USDm']
    assert '"Chain-Ladder"' in measures['Review Forecast USDm']
