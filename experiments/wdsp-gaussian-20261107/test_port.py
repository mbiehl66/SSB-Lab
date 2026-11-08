import sys,unittest,hashlib
from pathlib import Path
import numpy as np
from scipy.signal import butter,sosfilt
from run_wdsp import lib,process
from run_compare import get_case

class TestWDSPPort(unittest.TestCase):
    def test_weights_are_original_binary_format(self):
        for slot,size in [(0,2098944),(1,4682240)]:
            b=(Path(__file__).parent/f'linux/wdsp_nnr_{slot}.bin').read_bytes()
            self.assertEqual(len(b),size);self.assertEqual(b[:8],b'WDSPNN\x00\x00');self.assertEqual(b[8:12],b'\x01\x00\x00\x00')
    def test_native_model_metadata(self):
        from ctypes import c_int,c_double,byref
        for s in (0,1):
            q=[c_int() for i in range(5)]; b=[c_double(),c_double()]
            self.assertEqual(lib.nnet_probe_slot(s,*(byref(t) for t in q),*(byref(t) for t in b)),1)
            self.assertEqual(tuple(a.value for a in q),(257,16000,512,256,1))
    def test_bandlimited_identity_and_delay(self):
        rng=np.random.default_rng(100)
        x=sosfilt(butter(4,[300,3100],fs=16000,btype='bandpass',output='sos'),rng.standard_normal(32000)*.03)
        y,d=process(x,slot=0,identity=True)
        self.assertEqual(d,562)
        self.assertGreater(np.corrcoef(x[1000:-1000],y[1000:-1000])[0,1],.9999999)
    def test_neural_models_are_different_and_finite(self):
        n=np.arange(16000)
        x=np.sin(2*np.pi*433*n/16000)*.025
        a,_=process(x,slot=0);b,_=process(x,slot=1)
        self.assertTrue(np.isfinite(a).all() and np.isfinite(b).all())
        self.assertGreater(np.linalg.norm(a-b),.01)
    def test_noise_realization_is_shared_between_snrs(self):
        id='test_260_123286_0000'
        row,a,sa=get_case(id,-10);_,b,sb=get_case(id,-5);_,c,sc=get_case(id,0)
        from zipfile import ZipFile
        import csv,io
        from run_compare import base
        with ZipFile(base.ARCHIVE) as z:
            mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
            _,clean=base.load_source(z,mani,id)
        clean=base.prepare_input(clean,'gaussian',None,None,None)
        noises=[x-clean for x in [a,b,c]]
        for u in [noises[1],noises[2]]:self.assertGreater(np.corrcoef(noises[0],u)[0,1],.9999999999)
        for actual,target in [(sa,-10),(sb,-5),(sc,0)]:self.assertLess(abs(actual-target),.3)

if __name__=='__main__':unittest.main(verbosity=2)