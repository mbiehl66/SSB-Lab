"""Isolated model compatibility/archived signal reproduction tests for Radio RNN WER benchmark."""
import unittest,sys
from pathlib import Path
import numpy as np,torch,soundfile as sf
sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_v05_wer import load_net,make_signals,MODEL
from radio_rnn import transform,features,enhance

class TestRadioRNN(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        cls.models={v:load_net(v) for v in ('v04','v05')}
        cls.x,_=sf.read(MODEL/'examples/hf_test_00003/original.wav',dtype='float32')

    def test_checkpoint_shapes(self):
        for v,m in self.models.items():
            self.assertEqual(m.recurrent.hidden_size,80)
            self.assertEqual(m.recurrent.num_layers,2)
            self.assertTrue(all(torch.isfinite(p).all().item() for p in m.parameters()))

    def test_reproduces_archived_audio(self):
        for v,m in self.models.items():
            ref,_=sf.read(MODEL/f'examples/hf_test_00003/{v}.wav',dtype='float32')
            y,_=enhance(m,self.x)
            out=.9*y+.1*self.x
            self.assertEqual(len(out),len(ref))
            # PCM16 stored archives: ~16-bit quantization error
            self.assertLess(np.sqrt(np.mean((ref-out)**2)),3e-5)

    def test_gru_frame_chunk_equivalence(self):
        with torch.inference_mode():
            X=features(transform(torch.from_numpy(self.x).view(1,-1)))
            for v,m in self.models.items():
                g,p,_=m(X)
                state=None;partial=[]
                for k in range(0,X.shape[1],15):
                    tmp,_,state=m(X[:,k:k+15,:],state);partial.append(tmp)
                self.assertTrue(torch.allclose(g,torch.cat(partial,dim=1),atol=1e-5,rtol=1e-5))

    def test_blend_identity_and_finite(self):
        outputs=make_signals(self.x,self.models['v04'],self.models['v05'])
        self.assertTrue(np.isfinite(np.stack(list(outputs.values()))).all())
        self.assertTrue(np.allclose(outputs['radio_v05_85'],outputs['radio_v05_pure']*.85 + self.x*.15,rtol=1e-5,atol=1e-7))
        self.assertTrue(np.allclose(outputs['radio_v05_90'],outputs['radio_v05_pure']*.9 + self.x*.1,rtol=1e-5,atol=1e-7))

if __name__=='__main__':unittest.main()