import json
from pathlib import Path
import numpy as np
import torch
import pytest
from long_mixtures import LongMixtureDataset,splice_one_speaker,environmental_noise,SNRS_WEIGHTS
from train_long8 import train_one_long_passage,spectra,loss_for_spectra,DELAY
from suppression_policy import SNR_WEIGHTS, weighted_wrr


class DummyStreaming(torch.nn.Module):
    """Gradient-carrying stateful audio transform. One future state depends on past."""
    def __init__(self):
        super().__init__()
        self.scale=torch.nn.Parameter(torch.tensor(.7))
        self.wnorm=1.0
        self.inits=0
        self.calls=0
        self.start_values=[]
    def initial_state(self,device=None):
        self.inits+=1
        return torch.zeros(1,device=device)
    def forward(self,x,state):
        self.calls+=1
        self.start_values.append(float(state.detach()))
        new=.9*state+.1*x.mean().detach()
        return x*self.scale+state.view(1,1,1,1),new


def make_dataset(tmp_path):
    root=tmp_path
    np.save(root/'utter.npy',np.sin(np.arange(8000*2,dtype=np.float32)*.02).astype('float32')*.1)
    np.save(root/'noise.npy',np.random.default_rng(7).normal(0,.1,8000*3).astype('float32'))
    train=[str(i) for i in range(32)]
    m={'train_speakers':train,'val_speakers':['100'],
       'speech':[{'speaker':s,'path':'utter.npy','split':'train'} for s in train]+[{'speaker':'100','path':'utter.npy','split':'val'}],
       'noise':[{'split':'train','path':'noise.npy'},{'split':'train','path':'noise.npy'},
                {'split':'val','path':'noise.npy'}]}
    p=root/'manifest.json';p.write_text(json.dumps(m));return p


def test_long_mixture_is_deterministic_speaker_disjoint(tmp_path):
    p=make_dataset(tmp_path)
    ds=LongMixtureDataset(p,clip_s=5.)
    a,ca,snr1,sp1=ds[0]
    b,cb,snr2,sp2=ds[0]
    assert len(a)==5*8000 and sp1 in ds.speakers and sp1!='100'
    np.testing.assert_array_equal(a,b)
    np.testing.assert_array_equal(ca,cb)
    assert snr1==snr2 and sp1==sp2
    assert SNRS_WEIGHTS.sum()==pytest.approx(1.)
    assert np.isfinite(a).all() and np.isfinite(ca).all()


def test_state_continuity_across_tbptt_windows():
    torch.set_num_threads(1)
    model=DummyStreaming()
    opt=torch.optim.SGD(model.parameters(),lr=1e-4)
    audio=np.random.default_rng(3).normal(0,.05,80*20).astype('float32')
    outcome=train_one_long_passage(model,opt,audio,audio,tbptt_frames=8)
    assert outcome['frames_processed']==21
    assert outcome['frames_scored']==17
    assert outcome['tbptt_chunks']==3
    assert outcome['state_resets']==1 and model.inits==1
    assert model.calls==21
    assert abs(model.start_values[8])>1e-8
    assert abs(model.start_values[16])>1e-8
    assert outcome['optimizer_updates']==1
    assert outcome['grad_norm']>0 and np.isfinite(outcome['loss'])


def test_no_recurrent_state_reset_by_boundary():
    torch.set_num_threads(1)
    seed=np.random.default_rng(8).normal(0,.02,80*30).astype('float32')
    full=DummyStreaming();chunked=DummyStreaming()
    for model in (full,chunked):
        model.eval()
    spec=spectra(torch.as_tensor(seed).reshape(1,-1))
    def simulate(chunk_frames,model):
        state=model.initial_state();outs=[]
        for i in range(0,len(spec[0]),chunk_frames):
            for j in range(i,min(len(spec[0]),i+chunk_frames)):
                y,state=model(spec[:,j:j+1],state)
                outs.append(y.detach())
            state=state.detach()
        return torch.cat(outs,dim=1)
    a=simulate(31,full);b=simulate(9,chunked)
    torch.testing.assert_close(a,b,atol=0,rtol=0)


def test_loss_shape_guard():
    p=torch.zeros(1,5,81,2)
    q=torch.zeros(1,4,81,2)
    with pytest.raises(ValueError):loss_for_spectra(p,q)


def test_grad_tail_preserves_long_context():
    torch.set_num_threads(1)
    model=DummyStreaming()
    opt=torch.optim.SGD(model.parameters(),lr=.0001)
    audio=np.random.default_rng(4).normal(0,.1,80*40).astype('float32')
    result=train_one_long_passage(model,opt,audio,audio,tbptt_frames=8,grad_tail_frames=16)
    assert model.calls==41
    assert model.inits==1
    assert result['warmup_frames']==25
    assert result['frames_scored']==16
    assert result['state_resets']==1
    assert model.start_values[25]!=0.0


def test_restored_snr_sampling_and_weighted_wrr():
    expected={-10:.05,-5:.35,0:.35,5:.20,10:.05}
    assert SNR_WEIGHTS==expected
    np.testing.assert_allclose(SNRS_WEIGHTS, [expected[k] for k in sorted(expected)],rtol=0,atol=1e-15)
    # A perfect -10 dB score contributes only 5 percentage points to the objective.
    assert weighted_wrr({k:100. if k==-10 else 0. for k in expected})==pytest.approx(5.)
    assert weighted_wrr({k:100. if k in (-5,0) else 0. for k in expected})==pytest.approx(70.)