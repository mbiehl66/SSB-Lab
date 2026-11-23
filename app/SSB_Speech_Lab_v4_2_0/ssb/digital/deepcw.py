"""Streaming DeepCW coordinator and backwards-compatible public API.

Model inference, posterior/CTC decoding and multi-carrier tracking are
separated by responsibility. DeepCwDecoder and its callbacks are unchanged.
"""
from __future__ import annotations
import numpy as np
MIN_PENDING_SECONDS = 2
STEP_SECONDS = 1
KEEP_SECONDS = 16
from .deepcw_model import (available, _load_sessions, _runtime_meta, _hann,
                           _spectrogram, _wide_tensor, _narrow_tensor, _run)
from .deepcw_ctc import (_smoothstep, _view_weight, _log_softmax,
                         _to_dilated_log_probs, _decode_ctc_greedy,
                         _lane_text, PosteriorStitcher)
from .deepcw_tracking import (_percentile, _select_separated,
                               _detect_candidates, MultiCwTracker)

class DeepCwDecoder:
    """Streaming DeepCW decoder; accepts audio at the app's 48 kHz rate."""

    def __init__(self, mode='single', tone_hz=700.0, wpm=15.0, input_rate=48000,
                 lo_hz=100.0, hi_hz=3000.0, auto_tone=False,
                 on_text=None, on_channel_open=None, on_channel_close=None,
                 on_channel_text=None, on_status=None):
        if not available():
            raise RuntimeError('DeepCW models are missing or onnxruntime is not installed')
        self.mode = 'multi' if mode == 'multi' else 'single'
        self.input_rate = int(input_rate)
        self.tone_hz = float(tone_hz or 700.0)
        self.wpm = float(wpm or 0.0)
        self.lo_hz = float(lo_hz or 100.0)
        self.hi_hz = float(hi_hz or 3000.0)
        self.auto_tone = bool(auto_tone) and self.mode == 'single'
        self.on_text = on_text
        self.on_channel_open = on_channel_open
        self.on_channel_close = on_channel_close
        self.on_channel_text = on_channel_text
        self.on_status = on_status
        self.sessions = _load_sessions()
        self.wide_meta = _runtime_meta(self.sessions['wide_meta'], self.input_rate)
        self.narrow_meta = _runtime_meta(self.sessions['narrow_meta'], self.input_rate)

        self.audio = np.zeros(0, dtype=np.float32)
        self.buffer_start = 0
        self.total_samples = 0
        self.last_window_end = 0
        self.transcript = ''
        self.closed = False
        self.stitcher = None
        self.tracker = None
        # The wide model is translation-invariant over 400-1200 Hz; other
        # carriers use the narrow model's three bins around the detected tone.
        self.use_wide = self.mode == 'single' and 400.0 <= self.tone_hz <= 1200.0
        if self.mode == 'single':
            if self.auto_tone:
                self.use_wide = None
            else:
                self.stitcher = PosteriorStitcher(self.wide_meta if self.use_wide else self.narrow_meta)
        else:
            tuned = dict(self.sessions)
            tuned['wide_meta'] = self.wide_meta
            tuned['narrow_meta'] = self.narrow_meta
            self.tracker = MultiCwTracker(tuned,
                                          on_channel_open=on_channel_open,
                                          on_channel_close=on_channel_close,
                                          on_channel_text=on_channel_text,
                                          min_hz=self.lo_hz, max_hz=self.hi_hz,
                                          input_rate=self.input_rate)

    def feed(self, samples, now_ms):
        if self.closed:
            return
        samples = np.asarray(samples, dtype=np.float32)
        if samples.size == 0:
            return
        self.audio = np.concatenate((self.audio, samples))
        self.total_samples += samples.size
        self._step(now_ms)

    def _step(self, now_ms):
        if self.total_samples < MIN_PENDING_SECONDS * self.input_rate:
            return
        if self.mode == 'single':
            self._step_single()
        else:
            self.tracker.update(self.audio, now_ms, self.buffer_start, self.total_samples)
        self._trim()

    def _resolve_single_tone(self):
        """Pick the strongest keyed carrier once enough audio is buffered."""
        candidates = _detect_candidates(self.audio, self.input_rate, self.lo_hz, self.hi_hz)
        if candidates:
            self.tone_hz = float(candidates[0]['frequency'])
        elif self.total_samples < 2 * MIN_PENDING_SECONDS * self.input_rate:
            return False
        else:
            self.tone_hz = 700.0
        self.use_wide = 400.0 <= self.tone_hz <= 1200.0
        self.stitcher = PosteriorStitcher(self.wide_meta if self.use_wide else self.narrow_meta)
        self.auto_tone = False
        return True

    def _step_single(self, final=False):
        if self.auto_tone and not self._resolve_single_tone():
            return
        if (not final and self.last_window_end != 0
                and self.total_samples - self.last_window_end < STEP_SECONDS * self.input_rate):
            return
        end_sample = self.total_samples
        start_frame = self.stitcher.window_start_frame(end_sample)
        start_sample = start_frame * self.stitcher.hop_length - self.buffer_start
        if start_sample < 0:
            return
        if self.audio.size - start_sample < self.stitcher.hop_length * 2:
            return
        if self.use_wide:
            tensor = _wide_tensor(self.audio[start_sample:], self.wide_meta)
            logits = _run(self.sessions['wide'], self.wide_meta, tensor)
        else:
            tensor = _narrow_tensor(self.audio[start_sample:], self.narrow_meta, self.tone_hz)
            logits = _run(self.sessions['narrow'], self.narrow_meta, tensor)
        self.stitcher.add_window(start_frame, logits.reshape(-1), logits.shape[1], final)
        committed = self.stitcher.take(final)['committed']
        if committed and committed['text']:
            text = committed['text']
            if committed['prepend_space'] and self.transcript:
                text = ' ' + text
            self.transcript += text
            if self.on_text:
                self.on_text(text)
        if not final:
            self.last_window_end = end_sample

    def _trim(self):
        if self.total_samples == 0:
            return
        keep = self.total_samples - KEEP_SECONDS * self.input_rate
        keep = max(0, min(int(keep), self.total_samples))
        drop = keep - self.buffer_start
        if drop <= 0:
            return
        self.audio = self.audio[drop:]
        self.buffer_start += drop

    def finish(self):
        if self.closed:
            return
        if self.mode == 'single':
            if self.auto_tone:
                self.tone_hz = 700.0
                self.use_wide = True
                self.stitcher = PosteriorStitcher(self.wide_meta)
                self.auto_tone = False
            try:
                self._step_single(final=True)
            except Exception as error:
                if self.on_status:
                    self.on_status(f'decode error: {error}')
        else:
            self.tracker.finish()
        self.closed = True
