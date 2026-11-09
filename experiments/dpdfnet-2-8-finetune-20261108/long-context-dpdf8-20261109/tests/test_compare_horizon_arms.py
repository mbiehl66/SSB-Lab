from pathlib import Path
import pytest
from compare_horizon_arms import report


def test_existing_results_can_be_compared():
    base=Path(__file__).parents[1]/'runs'
    # Self-match fixture for the extended arm (before its evaluation exists).
    r=report(base/'validation_stock8',base/'validation_step0001',base/'validation_step0002',base/'validation_step0001',draws=10)
    assert r['extended_vs_step1_trimmed_wrr_pp']==pytest.approx(0)
    assert r['weighted_primary_wrr']['step1']==pytest.approx(50.333,abs=.02)
    assert r['weighted_primary_wrr']['step2_original_2s']==pytest.approx(48.532,abs=.02)
    assert len(r['frozen_trim_stock_cases'])==5