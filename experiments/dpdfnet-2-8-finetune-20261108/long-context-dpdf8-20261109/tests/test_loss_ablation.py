import pytest,torch
from train_loss_ablation import speech_magnitude_loss


def test_loss_finite_and_has_gradients():
    ref=torch.randn((1,10,81,2),dtype=torch.float32)*.1
    pred=(ref*.8).clone().detach().requires_grad_()
    loss=speech_magnitude_loss(pred,ref)
    assert torch.isfinite(loss)
    loss.backward()
    assert pred.grad is not None and torch.isfinite(pred.grad).all()
    assert pred.grad.abs().sum()>0


def test_loss_does_not_depend_on_phase_as_strongly_as_complex_l1():
    ref=torch.randn((1,10,81,2),dtype=torch.float32)
    rotated=torch.stack((-ref[...,1],ref[...,0]),dim=-1)
    # Phase rotation carries same magnitude. Only small complex term penalizes it.
    compared=speech_magnitude_loss(rotated,ref)
    heavily=speech_magnitude_loss(ref*.5,ref)
    assert compared < heavily


def test_loss_rejects_wrong_shape():
    with pytest.raises(ValueError):speech_magnitude_loss(torch.zeros(2,81),torch.zeros(2,81))