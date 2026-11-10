from collections import Counter
from pathlib import Path
import json
import torch
import numpy as np
import pytest
from train_long8 import streaming_forward_frames
from make_fresh_validation import freeze_speakers,PREVIOUS_DEV_CLEAN_SPEAKERS,FAMILIES
from suppression_policy import SNR_WEIGHTS

class TinyRecurrent(torch.nn.Module):
    """Causal recurrence with a learned parameter and a delayed effect."""
    def __init__(self):
        super().__init__()
        self.alpha=torch.nn.Parameter(torch.tensor(.72))
        self.wnorm=1.0
        self.forward_calls=0
    def forward(self, frame, state):
        self.forward_calls+=1
        val=frame[...,0,0].reshape(())
        next_state=self.alpha*state+val
        out=next_state.reshape(1,1,1,1).expand(1,1,81,2)
        return out,next_state

def test_checkpoint_forward_and_long_gradient_equal_without_detach():
    frames=torch.zeros((1,12,81,2))
    frames[0,0,0,0]=1.0
    frames[0,5,0,0]=-.3
    a=TinyRecurrent();b=TinyRecurrent()
    b.load_state_dict(a.state_dict())
    out_a,state_a=streaming_forward_frames(a,frames,torch.tensor(0.0),0)
    out_b,state_b=streaming_forward_frames(b,frames,torch.tensor(0.0),3)
    assert torch.allclose(out_a,out_b,atol=1e-7)
    assert torch.allclose(state_a,state_b,atol=1e-7)
    # Credit assignment across four activation-checkpoint pieces, from last
    # output back through the very first audio frame.
    (out_a[:,-1].mean()).backward()
    (out_b[:,-1].mean()).backward()
    assert torch.allclose(a.alpha.grad,b.alpha.grad,atol=1e-6,rtol=1e-6)
    assert b.forward_calls>12 # backward genuinely recomputes activations

def test_checkpoint_does_not_hide_one_second_detach():
    # This test demonstrates the reason to increase true BPTT: an explicit
    # detach at an intermediate point changes gradients despite same output.
    model=TinyRecurrent()
    frames=torch.zeros((1,12,81,2));frames[0,0,0,0]=1.0
    y,st=streaming_forward_frames(model,frames,torch.tensor(0.0),4)
    y[:,-1].mean().backward();full_grad=float(model.alpha.grad)
    model.zero_grad()
    _,st=streaming_forward_frames(model,frames[:,:6],torch.tensor(0.0),3)
    y,_=streaming_forward_frames(model,frames[:,6:],st.detach(),3)
    y[:,-1].mean().backward();truncated_grad=float(model.alpha.grad)
    assert abs(full_grad-truncated_grad)>0.005

def test_fresh_cohort_selection_reproducible_and_disjoint():
    candidate=[str(i) for i in range(100,200)]+list(PREVIOUS_DEV_CLEAN_SPEAKERS)
    a=freeze_speakers(candidate,['101'],['102'],seed=20261110)
    b=freeze_speakers(candidate,['101'],['102'],seed=20261110)
    assert a==b and len(a)==8
    assert not set(a)&(PREVIOUS_DEV_CLEAN_SPEAKERS|{'101','102'})

def test_frozen_manifest_noise_balanced_and_sources_distinct():
    m=json.loads((Path(__file__).resolve().parent.parent/'eval/fresh_dev_clean_40/evaluation_manifest.json').read_text())
    rows=m['rows'];old=set(m['old_validation_speakers'])
    assert len(rows)==40 and len(set(m['speaker_ids_frozen_before_scoring']))==8
    assert not set(m['speaker_ids_frozen_before_scoring'])&old
    assert not set(m['speaker_ids_frozen_before_scoring'])&PREVIOUS_DEV_CLEAN_SPEAKERS
    assert set(int(r['snr_db']) for r in rows)==set(SNR_WEIGHTS)
    assert all(Counter(r['noise_family'] for r in rows if r['snr_db']==snr)==Counter({f:2 for f in FAMILIES}) for snr in SNR_WEIGHTS)
    assert all((Path(__file__).resolve().parent.parent/'eval/fresh_dev_clean_40'/r['input']).exists() for r in rows)
    assert all(len(r['reference'].split())>=14 for r in rows)
    assert not any('test-clean' in str(v) for v in m.values())

def test_selective_activation_checkpoint_matches_full_bptt():
    x=torch.zeros((1,15,81,2))
    x[0,0,0,0]=1.0
    m=TinyRecurrent();n=TinyRecurrent()
    n.load_state_dict(m.state_dict())
    a,_=streaming_forward_frames(m,x,torch.tensor(0.),checkpoint_frames=0)
    b,_=streaming_forward_frames(n,x,torch.tensor(0.),checkpoint_frames=3,checkpoint_prefix_frames=9)
    assert torch.allclose(a,b,atol=1e-7)
    a[:,-1].mean().backward();b[:,-1].mean().backward()
    assert torch.allclose(m.alpha.grad,n.alpha.grad,rtol=1e-6,atol=1e-6)

def test_noise_family_deltas_use_full_paired_samples():
    from monitor_generalization import evaluate
    rows={}
    families=['white','colored','solar','furnace']
    for i in range(8):
        for z,snr in enumerate((-10,-5,0,5,10)):
            family=families[(i//2+z)%4]
            rows[(str(i),snr)]={'speaker':str(i),'snr_db':snr,'noise_family':family,
                'N':20,'S':6 if i else 20,'D':0,'I':0,'reference':'TEST'*3}
    candidate={k:dict(v) for k,v in rows.items()}
    candidate[('1',0)]['S']=2
    report=evaluate(rows,candidate,draws=10)
    effects=report['by_noise_family_snr_untrimmed']
    assert len(effects)==20
    assert all(item['clips']==2 for item in effects.values())
    assert sum(item['delta_WRR_pp'] for item in effects.values())>0