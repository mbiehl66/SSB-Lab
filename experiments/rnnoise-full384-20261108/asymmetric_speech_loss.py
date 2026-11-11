"""Experimental asymmetric speech-preserving gain loss, custom SSB 8 kHz frontend.

Compare to original stateful20.frame_loss on identical 20-s passages,
initial 320-update checkpoint and optimizer, matched learning rate/data.

NOT a directly differentiable WRR objective. Source archive from the
conversation provides the matched 48-update trainer and 5 unit tests.
Literature: Wang et al. (2020) VoiceFilter-Lite,
https://arxiv.org/abs/2009.04323 ; Xu et al. (2021),
https://link.springer.com/article/10.1186/s13636-021-00207-6 .
"""
import torch
import torch.nn.functional as F

GAMMA = 0.25
BASE_WEIGHTS = torch.tensor([1.5 if 6 <= i < 18 else 1.0 for i in range(32)])

def gain_components(pred_g, pred_v, ideal_gain, speech_vad, onset, asymmetry=2.0):
    """Differentiable mask loss; all tensors time-aligned on 2000 frames.

    Oracle target ideal_gain and speech_vad exist only at training time.
    Avoid blanket high-frequency gain or dry/clean-signal mixing.
    """
    assert pred_g.shape == ideal_gain.shape and pred_g.shape[-1] == 32
    assert pred_v.shape == speech_vad.shape == onset.shape
    assert asymmetry >= 0
    weights=BASE_WEIGHTS.to(device=pred_g.device,dtype=pred_g.dtype).view(1,1,32)
    ideal_gain=ideal_gain.clamp(0,1)
    target=ideal_gain * torch.tanh(8*ideal_gain).square()
    delta=pred_g.clamp(min=1e-6).pow(GAMMA)-target.clamp(min=1e-6).pow(GAMMA)
    importance=(1+5*speech_vad)*(1+2*onset)*weights
    symmetric_gain=(importance*delta.square()).mean()
    reliable=speech_vad * ideal_gain.square()
    extra_under=(importance*reliable*torch.relu(-delta).square()).mean()
    vad=F.binary_cross_entropy(pred_v.clamp(1e-5,1-1e-5),speech_vad)
    old_loss=symmetric_gain+0.001*vad
    new_loss=old_loss+asymmetry*extra_under
    return dict(legacy=old_loss,revised=new_loss,symmetric_gain=symmetric_gain,
                extra_under=extra_under,vad=vad)

def full_context_step(net,x,y,t,optimizer=None,*,revised=True,asymmetry=2.0):
    """Exactly one untruncated 20-second backpropagation graph."""
    if optimizer is not None:optimizer.zero_grad(set_to_none=True)
    from stateful20 import onset_mask
    g,v,_=net(x)
    assert g.shape[1]==2000 and x.shape[1]==2004
    comp=gain_components(g,v,y[:,3:-1,:],t[:,3:-1,:],onset_mask(t),asymmetry)
    loss=comp['revised' if revised else 'legacy']
    if optimizer is not None:
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),5)
        optimizer.step()
    return {k:float(value.detach()) for k,value in comp.items()}
