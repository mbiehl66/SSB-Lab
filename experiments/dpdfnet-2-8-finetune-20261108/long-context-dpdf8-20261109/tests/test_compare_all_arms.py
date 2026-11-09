from pathlib import Path
import pytest
from compare_all_arms import compare,LABELS

def test_existing_five_arm_paired_monitor():
    root=Path(__file__).resolve().parents[1]/'runs'
    fixture={
       'stock':root/'validation_stock8','step1':root/'validation_step0001',
       'step2_original_2s':root/'validation_step0002',
       'step2_horizon_4s':root/'validation_step0001',
       'step2_magnitude_loss':root/'validation_step0001'}
    r=compare(fixture,draws=10)
    assert r['n_trimmed']==35
    assert r['models']['step1']['trimmed_weighted_wrr']==pytest.approx(50.333,abs=.02)
    assert r['models']['step2_original_2s']['trimmed_weighted_wrr']==pytest.approx(48.532,abs=.02)
    assert r['models']['step2_horizon_4s']['change_vs_step1_trimmed_wrr_pp']==pytest.approx(0)