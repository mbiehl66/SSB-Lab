import unittest,sys,ctypes,hashlib
from pathlib import Path
import numpy as np, torch
sys.path.insert(0,str(Path(__file__).parent))
from train_ssb import F32Dataset, loss_fn
from evaluate_native import NativeRNNoise
R=Path(__file__).parent
class Tests(unittest.TestCase):
    def test_feature_shapes(self):
        a=F32Dataset(R/'train_features.f32',200,2)
        self.assertEqual(a[0][0].shape,(200,65))
        self.assertEqual(a[0][1].shape,(200,32))
        self.assertEqual(a[0][2].shape,(200,1))
    def test_losses(self):
        g=torch.full((2,196,32),.5,requires_grad=True)
        v=torch.full((2,196,1),.5,requires_grad=True)
        target=torch.full((2,200,32),.5)
        vad=torch.ones(2,200,1)
        vad[:,60:90]=0
        loss,*_=loss_fn(g,v,target,vad)
        self.assertTrue(torch.isfinite(loss));loss.backward()
        self.assertTrue(torch.isfinite(g.grad).all());self.assertTrue(torch.isfinite(v.grad).all())
    def test_onset_loss_increases(self):
        g=torch.full((1,196,32),.3)
        v=torch.full((1,196,1),.8)
        target=torch.full((1,200,32),.8)
        vad=torch.ones(1,200,1);vad[:,20:70]=0
        a,*_=loss_fn(g,v,target,vad,onset_weight=1)
        b,*_=loss_fn(g,v,target,vad,onset_weight=4)
        self.assertGreater(b.item(),a.item())
    def test_deterministic_native(self):
        p=R/'native_test/librnnoise_ssb.so'
        if not p.exists():self.skipTest('native not compiled')
        m=NativeRNNoise(p)
        a=np.zeros(8_000,np.float32);a[4000:4200]=.4
        x=m.process(a);y=m.process(a)
        self.assertEqual(len(x),len(a));self.assertTrue(np.isfinite(x).all());self.assertTrue(np.array_equal(x,y))
if __name__=='__main__':unittest.main()