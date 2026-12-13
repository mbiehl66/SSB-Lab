"""Runtime-only VAD regression. Run with app dependencies and bundled ONNX models."""
import sys
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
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

class ListeningModelCleanupTest(unittest.TestCase):
    def test_local_model_selection(self):
        from ssb.suppression.neural import neural_stream as n
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True), patch.object(n, 'DPDF_MODEL_DIR', Path(d)):
            p2, p8 = [Path(d)/n.DPDF_MODEL_FILES[k][0] for k in ('dpdfnet2', 'dpdfnet8')]
            p2.write_bytes(b'x')
            p8.write_bytes(b'x')
            for choice, expected in [(None,p2),('auto',p2),('dpdfnet2',p2),('dpdfnet8',p8),('16k',p8),('16k-ssb',p8),(str(p8),p8)]:
                self.assertEqual(n._dpdf_model_choice(choice), ('dpdfnet8', expected))
            with patch.dict(os.environ, {'SSB_LAB_DPDF_MODEL':'auto'}):
                self.assertEqual(n._dpdf_model_choice()[1], p2)
            with self.assertRaises(RuntimeError):
                n._dpdf_model_choice('8k')
            p2.unlink()
            with self.assertRaises(RuntimeError):
                n._dpdf_model_choice()
            p8.write_bytes(b'')
            with self.assertRaises(RuntimeError):
                n._dpdf_model_choice('dpdfnet8')

    def test_bootstrap_uses_bundled_models(self):
        import bootstrap_environment as b
        with tempfile.TemporaryDirectory() as d, patch.object(b, 'ROOT', Path(d)), patch.object(b, 'python_is_local', return_value=True), patch.object(b, 'verify', return_value=True), patch.object(b, 'run') as run:
            models = Path(d)/'ssb/suppression/neural/models'
            models.mkdir(parents=True)
            for name in ('dpdfnet2_highrange_step25.onnx', 'dpdfnet8_ssb_step1000.onnx'):
                (models/name).write_bytes(b'x')
            self.assertEqual(b.install_neural(), [])
            run.assert_not_called()
            (models/'dpdfnet8_ssb_step1000.onnx').unlink()
            self.assertIn('dpdfnet8_ssb_step1000.onnx', b.install_neural()[0])
            run.assert_not_called()

if __name__=='__main__':unittest.main()
