"""Runtime-only VAD regression. Run with app dependencies and bundled ONNX models."""
import sys
import unittest
import numpy as np
from ssb.suppression.neural.vad_inference import VADInference, V7_PATH, V12_PATH, verify_models
from ssb.suppression.neural.vad_stream import VADStream, GateVADStream

class RuntimeVADTest(unittest.TestCase):
    def test_models_and_batches(self):
        verify_models()
        for p in (V7_PATH, V12_PATH):
            m=VADInference(p)
            for frames in (1, 5, 128):
                x=np.random.default_rng(frames).random((2,129,frames),dtype=np.float32)
                both=m.probabilities(x)
                separate=np.array([m.probabilities(x[i:i+1])[0] for i in range(2)])
                np.testing.assert_allclose(both,separate,atol=2e-5,rtol=2e-5)
    def test_streams(self):
        rng=np.random.default_rng(7)
        for cls in (VADStream,GateVADStream):
            m=cls();count=0
            for _ in range(30):
                r=m.process(rng.normal(0,.015,4800).astype(np.float32));count+=r['new_frames']
                self.assertTrue(0 <= r['probability'] <= 1)
                self.assertTrue(0 <= r['speech_state'] <= 1)
            self.assertEqual(count,149)
            if isinstance(m,GateVADStream):
                self.assertEqual(m.threshold,.83);self.assertEqual(m.hold_ms,1000.)
                self.assertIsInstance(r['protected'],bool)
        self.assertNotIn('torch',sys.modules)

if __name__=='__main__':unittest.main()
