"""Asynchronous sample-indexed QSO evidence; no model work on the DSP owner."""
import base64
import os
import numpy as np
from .ordered_worker import OrderedWorker


class QsoBridge:
    SESSION = 'server-qso'
    def __init__(self, config, factory=None):
        if factory is None:
            from ssb.suppression.neural.qso_analysis import QsoAnalysis
            factory = lambda: QsoAnalysis(config.get('vad_path') or os.environ.get('SSB_LAB_QSO_VAD_MODEL'), config.get('dpdf_path'))
        self.factory = factory
        self.model = factory()
        self.mode = None
        self.next_packet = 0
        self.failed = False
        self.worker = OrderedWorker(self.infer, self.reset_model, self.close_model,
                                    capacity=3, name='ssb-qso-evidence')

    def infer(self, x):
        return self.model.process(x)['frames']

    def close_model(self):
        close = getattr(getattr(self.model, 'df', None), 'close', None)
        if callable(close):
            close()

    def reset_model(self):
        self.close_model()
        self.model = self.factory()

    def prepare(self, message):
        op = message['op']
        mode = message.get('signal_mode', message.get('config', {}).get('signal_mode', self.mode or 'ssb'))
        if self.mode is not None and (op in ('init','reset') or mode != self.mode):
            self.worker.reset()
            self.next_packet = 0
            self.failed = False
        self.mode = mode
        if op != 'audio' or mode != 'ssb':
            return message
        msg = dict(message)
        frames = [f for _, batch, _ in self.worker.drain() for f in batch]
        if frames and not self.failed:
            msg['qso_evidence'] = frames
        if self.failed or self.worker.health()[0]:
            self.failed = True
            msg['qso_failed'] = True
        return msg

    def receive(self, response):
        if self.mode != 'ssb' or self.failed:
            return
        for packet in response.get('qso_packets', []):
            if packet['sequence'] != self.next_packet:
                self.failed = True
                return
            x = np.frombuffer(base64.b64decode(packet['pcm'], validate=True), dtype='<f4')
            if x.shape != (9600,) or not np.isfinite(x).all():
                self.failed = True
                return
            if not self.worker.submit(self.next_packet, x.copy()):
                self.failed = True
                return
            self.next_packet += 1

    def close(self):
        self.worker.close()
