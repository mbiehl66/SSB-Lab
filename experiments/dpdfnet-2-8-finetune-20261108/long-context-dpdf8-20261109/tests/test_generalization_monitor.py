import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from monitor_generalization import load, scored, evaluate, SNRS, select_stock_worst, remove_fixed_worst

def fake(snr,sp, errors=10,insertions=3):
    return {'speaker':sp,'snr_db':snr,'reference':'TEST SAMPLE','N':100,'S':errors,'D':0,'I':insertions}

def dataset(errors=40, insertions=10):
    return {(str(sp),s):fake(s,str(sp),errors,insertions) for sp in range(8) for s in SNRS}

def test_paired_bootstrap_and_exactly_five_exclusions():
    base=dataset(40,10);good=dataset(20,2)
    r=evaluate(base,good,draws=40)
    assert r['gate']=='eligible_for_further_independent_confirmation'
    assert r['n_conditions_primary']==35
    assert abs(r['primary_trimmed']['paired_deltas']['weighted_wrr']-20)<1e-6
    assert r['primary_trimmed']['speaker_bootstrap_95pct_CIs']['weighted_wrr']==[20.,20.]
    assert abs(r['full_untrimmed']['paired_deltas']['weighted_wrr']-20)<1e-6
    assert all(r['primary_trimmed']['candidate']['by_snr'][snr]['clips']==7 for snr in SNRS)

def test_insertions_recorded_but_do_not_block_wrr_advancement():
    base=dataset(40,2);cand=dataset(30,25)
    report=evaluate(base,cand,draws=12)
    assert report['gate']=='eligible_for_further_independent_confirmation'
    assert report['primary_trimmed']['paired_deltas']['weighted_wer']>0
    assert report['primary_trimmed']['paired_deltas']['weighted_insertions_per_100']>0

def test_drop_lowest_baseline_and_keep_matching_candidate_case():
    base=dataset(20,0);cand=dataset(20,0)
    base[('6',-5)] = fake(-5,'6',90,0)
    cand[('6',-5)] = fake(-5,'6',0,0)
    cand[('3',-5)] = fake(-5,'3',100,0) # worst candidate differs; must NOT be trimmed
    drops=select_stock_worst(base)
    assert drops[-5]['speaker']=='6'
    b=remove_fixed_worst(base,drops);c=remove_fixed_worst(cand,drops)
    assert ('6',-5) not in b and ('6',-5) not in c
    assert ('3',-5) in b and ('3',-5) in c
    assert scored(b)['by_snr'][-5]['clips']==7

def test_tie_break_is_stable_stock_only():
    base=dataset(20,0)
    drops=select_stock_worst(base)
    assert all(drops[s]['speaker']=='0' for s in SNRS)
    assert len(remove_fixed_worst(base,drops))==35

def test_missing_keys_are_not_accepted():
    base=dataset();cand=dict(base);cand.pop(('0',-10))
    with pytest.raises(ValueError,match='Incomplete validation'):
        evaluate(base,cand,draws=10)

def test_changing_reference_fails():
    base=dataset();cand={k:dict(v) for k,v in base.items()};cand[('0',0)]['reference']='WRONG'
    with pytest.raises(ValueError,match='Changed reference'):
        evaluate(base,cand,draws=10)

def test_pooled_snr_counts():
    scores=scored(dataset(10,5))
    assert abs(scores['weighted_wrr']-90)<1e-6
    assert abs(scores['weighted_wer']-15)<1e-6
    assert all(x['N']==800 and x['clips']==8 for x in scores['by_snr'].values())

def test_core_snr_decline_still_protects_wrr():
    base=dataset(40,0)
    cand=dataset(30,0)
    # Gain at four SNRs is not enough to excuse a >5-point decline at -5.
    for sp in range(8):cand[(str(sp),-5)]=fake(-5,str(sp),46,0)
    report=evaluate(base,cand,draws=10)
    assert report['gate']=='do_not_advance_on_wrr'
    assert report['primary_trimmed']['by_snr_delta']['-5']['wrr']==-6