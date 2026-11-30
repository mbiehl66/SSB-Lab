"""CPU-only ONNX inference shared by the causal VAD and QSO evidence paths."""
from pathlib import Path
import numpy as np

MODEL_DIR = Path(__file__).resolve().parent / 'models'
V7_PATH = MODEL_DIR / 'vad_v7_cnn_gru.onnx'
V12_PATH = MODEL_DIR / 'vad_v12_norm.onnx'

class VADInference:
    def __init__(self, model_path):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(str(model_path), sess_options=options,
                                            providers=['CPUExecutionProvider'])

    def probabilities(self, features):
        x = np.ascontiguousarray(features, dtype=np.float32)
        if x.ndim != 3 or x.shape[1] != 129 or not 1 <= x.shape[2] <= 128:
            raise ValueError('Expected VAD features [batch,129,1..128]')
        y = self.session.run(['probability'], {'features': x})[0]
        if y.shape != (x.shape[0],) or not np.isfinite(y).all() or np.any((y < 0) | (y > 1)):
            raise RuntimeError('Invalid ONNX VAD probability')
        return y


def verify_models():
    """Exercise both graphs before removing the obsolete runtime dependency."""
    for path in (V7_PATH, V12_PATH):
        model = VADInference(path)
        for batch, frames in ((1, 1), (2, 128)):
            model.probabilities(np.zeros((batch, 129, frames), dtype=np.float32))
