"""Native DPDFNet runtime tests: no upstream package needed except reference test."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from ssb.suppression.neural import neural_stream as n
from ssb.suppression.neural.dpdf_native import NativeStream, local_model_path, verify_listening_models


class NativeRuntimeTest(unittest.TestCase):
    def test_real_models_all_packet_sizes(self):
        verify_listening_models()
        rng = np.random.default_rng(20261213)
        for key in n.DPDF_MODEL_FILES:
            for ms in (20,30,40):
                backend = n.StreamBackend('dpdfnet', packet_ms=ms, dpdf_model=key)
                try:
                    for _ in range(20):
                        x = rng.normal(0,.04,48*ms).astype(np.float32)
                        y = backend.process(x)
                        self.assertEqual(y.shape,x.shape)
                        self.assertTrue(np.isfinite(y).all())
                    self.assertEqual(backend.post_start_underflows,0)
                    self.assertEqual(backend.startup_padding,480)
                finally:
                    backend.close()
        for package in ('dpdfnet','librosa','numba','llvmlite','torch'):
            self.assertNotIn(package,sys.modules)

    def test_models_load_once_and_streams_stay_independent(self):
        # Loading holds the interpreter on ONNX Runtime 1.16.3 (macOS 10.15).
        import onnxruntime as ort
        from ssb.suppression.neural import dpdf_native
        x = np.random.default_rng(1).normal(0,.04,1920).astype(np.float32)
        def stream(): return n.StreamBackend('dpdfnet', packet_ms=40, dpdf_model='dpdfnet8')
        with patch.object(dpdf_native,'_SESSIONS',{}), \
             patch.object(ort,'InferenceSession',wraps=ort.InferenceSession) as load:
            dpdf_native.preload_listening_models()
            self.assertEqual(load.call_count,len(n.DPDF_MODEL_FILES))
            first=stream(); expected=[first.process(x) for _ in range(5)]
            busy=stream(); fresh=stream()
            for i in range(5):
                busy.process(-x*.5)
                np.testing.assert_array_equal(fresh.process(x),expected[i])
            busy.close()
            self.assertEqual(fresh.process(x).shape,x.shape)
            self.assertEqual(load.call_count,len(n.DPDF_MODEL_FILES))

    def test_cache_resolution(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,{'DPDFNET_CACHE_DIR':td},clear=True):
            cache=Path(td)/'models'
            cache.mkdir()
            model=cache/'dpdfnet2_8khz.onnx'
            model.write_bytes(b'x')
            self.assertEqual(local_model_path(model.name),model)
            with patch.dict(os.environ,{'DPDFNET_MODEL_DIR':str(cache)}):
                self.assertEqual(local_model_path(model.name),model)
                self.assertEqual(local_model_path('other.onnx',model),model)
            with self.assertRaises(FileNotFoundError):
                local_model_path('missing.onnx')

    @unittest.skipUnless(os.getenv('SSB_TEST_UPSTREAM_DPDF')=='1','reference package is CI-only')
    def test_upstream_waveform_and_state_equivalence(self):
        from dpdfnet import StreamEnhancer
        rng=np.random.default_rng(42)
        t=np.arange(16000*3,dtype=np.float32)/16000
        samples=(.04*rng.normal(size=len(t))+.1*np.sin(2*np.pi*730*t)*(.5+.5*np.sin(2*np.pi*3*t))).astype(np.float32)
        for key,(name,_) in n.DPDF_MODEL_FILES.items():
            path=n.DPDF_MODEL_DIR/name
            old=StreamEnhancer(model='dpdfnet8',onnx_path=str(path))
            new=NativeStream(path,16000)
            try:
                for widths in ((320,480,640),(1,159,801,17,320)):
                    old.reset();new.reset()
                    i=j=0;max_error=0.
                    while i<len(samples):
                        width=widths[j%len(widths)]
                        x=samples[i:i+width];i+=width;j+=1
                        a=old.process(x,sample_rate=16000)
                        b=new.process(x,sample_rate=16000)
                        self.assertEqual(a.shape,b.shape)
                        np.testing.assert_array_equal(a,b)
                        np.testing.assert_array_equal(old._state,new._state)
                        if len(a):max_error=max(max_error,float(np.max(np.abs(a-b))))
                    print(f'{key} chunks={widths}: maximum waveform error {max_error}',flush=True)
            finally:
                new.close()


if __name__=='__main__':unittest.main()
