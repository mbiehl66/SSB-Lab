"""Optional exact gradient parity test against the recovered actual CEVA network.

Skip when the 14 MB stock PyTorch recovery checkpoint is not present (for
source-only GitHub checkouts); runs when the full experiment archive is unpacked.
"""
from pathlib import Path
import torch
import pytest
from train_adjoint_two_second import reverse_adjoint_bptt, frame_weights, local_loss
from train_long8 import DPDFNet8KHz, streaming_forward_frames, loss_for_spectra

WEIGHTS = Path(__file__).resolve().parent.parent / 'models/recovered8.pt'

@pytest.mark.skipif(not WEIGHTS.exists(),reason='Requires original ONNX-derived stock DPDFNet-8 weights')
def test_real_dpdfnet8_gradient_parity_for_every_parameter():
    torch.set_num_threads(1)
    sd=torch.load(WEIGHTS,map_location='cpu',weights_only=False)['state_dict']
    one=DPDFNet8KHz(dprnn_num_blocks=8)
    two=DPDFNet8KHz(dprnn_num_blocks=8)
    for model in (one,two):
        model.load_state_dict(sd,strict=True)
        model.eval()
        for par in model.enc.lsnr_fc.parameters():par.requires_grad_(False)
    torch.manual_seed(9001)
    frames=torch.randn(1,8,81,2)*.05
    ref=torch.randn_like(frames)*.03
    w=frame_weights(ref)
    prediction,_=streaming_forward_frames(one,frames,one.initial_state())
    full=loss_for_spectra(prediction,ref)
    full.backward()
    check=reverse_adjoint_bptt(two,frames,two.initial_state(),
        lambda y,i:local_loss(y,ref[:,i:i+1],w[:,i:i+1],8))
    assert abs(check['loss']-float(full.detach()))<1e-6
    differences=[]
    for (name,a),(name2,b) in zip(one.named_parameters(),two.named_parameters()):
        assert name==name2
        if a.grad is None:
            assert b.grad is None
        else:
            assert b.grad is not None
            differences.append(float((a.grad-b.grad).abs().max()))
    assert len(differences)>=700
    assert max(differences)<1e-6