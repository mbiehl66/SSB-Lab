"""Host-native DPDFNet inference using the existing continuous FIR backend.

The worklet retains packet scheduling, blending and adaptive reference
alignment. Model files must already exist; this path never downloads weights.
"""
from pathlib import Path
import numpy as np
from ssb.suppression.neural.neural_stream import StatefulDpdfStream, DPDF_SSB_MODEL

class DpdfPackets:
    def __init__(self, config):
        profile = config.get('dpdf_profile', 'dpdfnet8')
        path = Path(config.get('dpdf_path', DPDF_SSB_MODEL)).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f'DPDFNet weights not found: {path}; set dpdf_path and dpdf_profile')
        self.stream = StatefulDpdfStream(profile, path)
        meta = self.stream.model._runtime.session.get_modelmeta().custom_metadata_map
        sr = self.stream.native_sr
        if sr not in (8000, 16000) or int(meta.get('sample_rate', sr)) != sr:
            self.stream.close()
            raise ValueError('DPDF model sample rate does not match dpdf_profile')
        self.profile, self.path, self.native_sr = profile, str(path), sr
        self.packet_size = 960
        self.reset()

    def reset(self):
        self.stream.reset()
        # Reset converter state as well as model state on every discontinuity.
        self.stream.rate = type(self.stream.rate)(self.native_sr)
        self.pending = np.empty(0, dtype=np.float32)
        self.started = False
        self.startup_padding = 0

    def process(self, audio):
        if audio.shape != (self.packet_size,) or not np.isfinite(audio).all():
            raise ValueError('DPDF requires 960 finite mono samples')
        y = np.asarray(self.stream.process(audio), dtype=np.float32).reshape(-1)
        if not np.isfinite(y).all() or len(y)>3*self.packet_size or (len(y) and np.max(np.abs(y))>64):
            raise RuntimeError('Invalid DPDF output')
        self.pending = np.concatenate((self.pending, y))
        if len(self.pending)>=self.packet_size:
            out,self.pending=self.pending[:self.packet_size],self.pending[self.packet_size:]
        elif not self.started:
            self.startup_padding=self.packet_size-len(self.pending)
            if self.startup_padding>960: raise RuntimeError('Excessive DPDF startup underflow')
            out=np.pad(self.pending,(self.startup_padding,0))
            self.pending=np.empty(0,dtype=np.float32)
        else:
            raise RuntimeError('DPDF steady-state underflow')
        self.started=True
        return out.astype('<f4',copy=False)

    def close(self):
        self.stream.close()
