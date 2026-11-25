"""Host-native DPDFNet inference using the existing continuous FIR backend.

The worklet retains packet scheduling, blending and adaptive reference
alignment. Model files must already exist; this path never downloads weights.
"""
from pathlib import Path
import numpy as np
from ssb.suppression.neural.neural_stream import StatefulDpdfStream, DPDF_SSB_MODEL

def packet_size(config):
    ms = config.get('dpdf_packet_ms', 20)
    if type(ms) is not int or ms not in (10, 20):
        raise ValueError('DPDF packet duration must be 10 or 20 ms')
    return 48 * ms


def validate_schedule(config, contest, block):
    size = packet_size(config)
    buffer_ms = config.get('dpdf_buffer_ms', 30 if contest else 50)
    if type(buffer_ms) is not int or not 10 <= buffer_ms <= 150:
        raise ValueError('DPDF buffer must be 10–150 ms')
    if buffer_ms * 48 < size + block - 1:
        raise ValueError('DPDF buffer too short for packet and capture block scheduling')
    return buffer_ms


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
        self.packet_size = packet_size(config)
        # Both packet sizes assume the existing 10-ms hop and 20-ms STFT.
        if self.stream.model._hop_size*100 != sr or self.stream.model._win_len != 2*self.stream.model._hop_size:
            self.stream.close()
            raise ValueError('Unsupported DPDF frame geometry; expected 10-ms hop and 20-ms window')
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
            raise ValueError(f'DPDF requires {self.packet_size} finite mono samples')
        y = np.asarray(self.stream.process(audio), dtype=np.float32).reshape(-1)
        if not np.isfinite(y).all() or len(y)>3*self.packet_size or (len(y) and np.max(np.abs(y))>64):
            raise RuntimeError('Invalid DPDF output')
        self.pending = np.concatenate((self.pending, y))
        if len(self.pending)>=self.packet_size:
            out,self.pending=self.pending[:self.packet_size],self.pending[self.packet_size:]
        elif not self.started:
            self.startup_padding=self.packet_size-len(self.pending)
            if self.startup_padding>self.packet_size: raise RuntimeError('Excessive DPDF startup underflow')
            out=np.pad(self.pending,(self.startup_padding,0))
            self.pending=np.empty(0,dtype=np.float32)
        else:
            raise RuntimeError('DPDF steady-state underflow')
        self.started=True
        return out.astype('<f4',copy=False)

    def close(self):
        self.stream.close()
