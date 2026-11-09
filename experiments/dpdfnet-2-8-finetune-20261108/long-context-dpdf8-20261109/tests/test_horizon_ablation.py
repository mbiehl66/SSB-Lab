from pathlib import Path
from types import SimpleNamespace
import pytest
import train_horizon_ablation as h


def simple_config():
    return {'blocks':8,'clip_seconds':30.,'tbptt_seconds':1.,'grad_tail_seconds':2.,
            'lr':3e-6,'seed':20261109,'source_hash':'A','manifest_hash':'B',
            'snr_sampling_weights':{'-10':0.05,'-5':0.35,'0':0.35,'5':0.2,'10':0.05},
            'wrr_selection_weights':{'-10':0.05,'-5':0.35,'0':0.35,'5':0.2,'10':0.05}}


def test_horizon_ablation_configuration(monkeypatch):
    monkeypatch.setattr(h,'hash_file',lambda p: 'A' if str(p)=='initial' else 'B')
    prior={'step':1,'config':simple_config()}
    cfg=h.ablation_config(prior,Path('initial'),Path('manifest'),4.)
    assert cfg['baseline_gradient_tail_seconds']==2.
    assert cfg['gradient_tail_seconds']==4.
    assert cfg['loss_version']=='legacy_complex_mag_v1_unchanged'
    assert cfg['new_absolute_step']==2
    assert cfg['wrr_selection_weights']['-5']==0.35


def test_no_contaminated_parent(monkeypatch):
    monkeypatch.setattr(h,'hash_file',lambda p: 'A' if str(p)=='initial' else 'B')
    prior={'step':1,'config':simple_config()}
    for key,v in [('grad_tail_seconds',4.),('lr',3e-5),('seed',123),('wrr_selection_weights',{})]:
        fake=dict(prior,config=dict(prior['config'],**{key:v}))
        with pytest.raises(ValueError):h.ablation_config(fake,Path('initial'),Path('manifest'),4.)
    with pytest.raises(ValueError):h.ablation_config(dict(prior,step=2),Path('initial'),Path('manifest'),4.)
    with pytest.raises(ValueError):h.ablation_config(prior,Path('initial'),Path('manifest'),2.)