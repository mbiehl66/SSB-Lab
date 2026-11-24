#!/usr/bin/env python3
"""Replay a recorded CW sample through the radio-server capture decode tap."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from ssb.digital.digital import DigitalSession
from ssb.radio_server.capture import Capture
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.legacy import LegacyPipeline
from ssb.radio_server.profiles import HEADER, PROFILES, RATE


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sample', required=True, type=Path)
    p.add_argument('--seconds', type=float, default=30.0)
    p.add_argument('--mode', choices=('cw_deepcw', 'cw_deepcw_multi'),
                   default='cw_deepcw_multi')
    p.add_argument('--wpm', type=float, default=15.0)
    p.add_argument('--config', required=True, type=Path,
                   help='Production DPDF/VAD server settings JSON')
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    audio, sample_rate = sf.read(str(args.sample), dtype='float32', always_2d=True)
    audio = audio[:, 0][:round(args.seconds * sample_rate)]
    if sample_rate != RATE:
        audio = resample_poly(audio, RATE, int(sample_rate)).astype(np.float32)
    audio = np.asarray(audio, dtype=np.float32)

    decoder = DigitalSession()
    decoder.start_stream(args.mode, wpm=args.wpm, queue_blocks=128)
    receiver = LegacyPipeline(Receiver('af'), 'dpdfnet', True,
                              json.loads(args.config.read_text()))
    capture = Capture(PROFILES['contest'], receiver)
    capture.digital_decoder = decoder
    sequence = 0
    deadline = time.monotonic()
    started = time.monotonic()
    try:
        for offset in range(0, len(audio), 256):
            block = audio[offset:offset + 256]
            packet = HEADER.pack(sequence, 0, time.monotonic_ns(), 0) + block.astype('<f4', copy=False).tobytes()
            capture.process_packet(packet)
            sequence += 1
            deadline += len(block) / RATE
            delay = deadline - time.monotonic()
            if delay > 0:
                time.sleep(delay)
        tail_deadline = time.monotonic() + 2.0
        while decoder.stream_state()['queue_depth'] and time.monotonic() < tail_deadline:
            time.sleep(0.01)
    finally:
        decoder.stop()
        dsp_state = receiver.legacy.schedule_state()
        receiver.close()
    elapsed = time.monotonic() - started
    result = {
        'source': str(args.sample),
        'source_sha256': digest(args.sample),
        'mode': args.mode,
        'sample_rate_hz': RATE,
        'original_sample_rate_hz': sample_rate,
        'duration_s': round(len(audio) / RATE, 3),
        'capture_block_samples': 256,
        'decoder_queue_capacity_blocks': 128,
        'decoder_feed_dropped_blocks': decoder.feed_dropped,
        'elapsed_s': round(elapsed, 3),
        'decoder_status': decoder.status,
        'decoder_error': decoder.error,
        'dsp_scheduler_state': dsp_state,
        'decoded_entries': decoder.text_since(0),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
