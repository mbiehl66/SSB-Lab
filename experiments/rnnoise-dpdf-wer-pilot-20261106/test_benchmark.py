import unittest,numpy as np,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark import edits,prepare_input,dpdf_process
class TestBenchmark(unittest.TestCase):
 def test_wer_deletion(self):
  self.assertEqual(edits('THE SIGNAL IS WEAK','the signal weak')['D'],1)
 def test_wer_insertion(self):
  self.assertEqual(edits('hello','hello there')['I'],1)
 def test_substitution(self):
  self.assertEqual(edits('hello world','hello mars')['S'],1)
 def test_wer_empty(self):
  self.assertEqual(edits('a b','')['D'],2)
 def test_snr(self):
  rng=np.random.default_rng(9)
  x=.1*np.sin(np.arange(80000)*2*np.pi*1000/8000).astype(np.float32)
  for snr in [-10,-5,0,5]:
   from benchmark import BAND_SOS
   from scipy.signal import sosfilt
   speech=sosfilt(BAND_SOS,x)
   y=prepare_input(x,'gaussian',snr,np.random.default_rng(7),None)
   measured=20*np.log10(np.sqrt(np.mean(speech**2))/np.sqrt(np.mean((y-speech)**2)))
   self.assertAlmostEqual(measured,snr,delta=.15)
 def test_rnnoise_wrapper_frame_alignment_with_mock_engine(self):
  # A mock delayed-identity 480-sample stream verifies the interface,
  # native 48kHz framing, and 10-ms alignment. It is NOT an RNNoise WER test.
  from types import SimpleNamespace
  from unittest.mock import patch
  from benchmark import rnnoise_process
  class IdentityOneFrameDelayed:
   def __init__(self,sample_rate):
    assert sample_rate==48000
   def denoise_chunk(self,pcm):
    assert pcm.ndim==2 and pcm.shape[0]==1
    prev=np.zeros(480,dtype=np.float32)
    for start in range(0,pcm.shape[1],480):
     yield (np.array([1.0]),prev.reshape(1,480))
     prev=pcm[0,start:start+480].astype(np.float32)/32768
  x=.2*np.sin(np.arange(24000)*2*np.pi*1100/8000).astype(np.float32)
  with patch.dict(sys.modules,{'pyrnnoise':SimpleNamespace(RNNoise=IdentityOneFrameDelayed)}):
   y=rnnoise_process(x)
  self.assertEqual(len(y),len(x))
  self.assertGreater(np.corrcoef(x[500:-500],y[500:-500])[0,1],.998)
 def test_dpdf_causal_length(self):
  from benchmark import DPDF_MODEL
  if not DPDF_MODEL.exists():self.skipTest('model missing')
  x=np.zeros(4000,dtype=np.float32)
  y=dpdf_process(x,DPDF_MODEL)
  self.assertEqual(len(y),len(x))
  self.assertTrue(np.isfinite(y).all())
if __name__=='__main__':unittest.main()