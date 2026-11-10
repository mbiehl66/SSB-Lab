import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import torch
from train_adjoint_two_second import reverse_adjoint_bptt,frame_weights,local_loss
from train_long8 import loss_for_spectra

class Toy(torch.nn.Module):
    def __init__(self):
        super().__init__();self.w=torch.nn.Parameter(torch.tensor(.68));self.wnorm=1.
    def forward(self,x,state):
        st=state*self.w+x[:,0,0,0].reshape(())
        return st.reshape(1,1,1,1).expand(1,1,81,2),st

def test_exact_adjoint_matches_untruncated_gradient():
    torch.manual_seed(3)
    model=Toy();comparison=Toy();comparison.load_state_dict(model.state_dict())
    x=torch.randn(1,17,81,2)/3
    ref=torch.randn(1,17,81,2)/2
    w=frame_weights(ref)
    y=[];s=torch.tensor(0.)
    for t in range(x.shape[1]):
        out,s=comparison(x[:,t:t+1],s);y.append(out)
    pred=torch.cat(y,dim=1)
    full=loss_for_spectra(pred,ref)
    full.backward()
    exact=reverse_adjoint_bptt(model,x,torch.tensor(0.),lambda z,t:local_loss(z,ref[:,t:t+1],w[:,t:t+1],x.shape[1]))
    assert torch.allclose(model.w.grad,comparison.w.grad,rtol=1e-5,atol=1e-6)
    assert abs(exact['loss']-float(full.detach()))<1e-6
    assert exact['frames_gradient_connected']==17

def test_gradient_flows_across_more_than_one_segment():
    model=Toy();x=torch.zeros(1,18,81,2);x[0,0,0,0]=1.
    ref=torch.zeros_like(x);w=torch.ones(1,18,81)
    # Output loss only on final frame: this gradient depends on frame 0.
    result=reverse_adjoint_bptt(model,x,torch.tensor(0.),lambda z,t: (z.square().mean() if t==17 else z.sum()*0))
    assert abs(float(model.w.grad))>1e-5
    assert result['state_resets_inside_gradient_window']==0