"""DeepCW single- and multi-channel CW decoder.

Port of radiom's CNN+CTC decoder (models and stitching logic vendored from
e04/deepcw-engine and e04/web-deep-cw-decoder, MIT). The model consumes 3.2 kHz
audio as a 256-point STFT (48-sample hop, 65 bins for 400-1200 Hz). The narrow
model reads three bins around a carrier, which is how multi-channel decoding
tracks several keyed tones at once.

Everything here works at an input rate that is an integer multiple of 3200 Hz
(the app feeds 48 kHz). Detection runs on the 48 kHz stream with a 4096-point
FFT, which keeps the 11.7 Hz bin width of the reference 1024-point/12 kHz
front end.
"""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parent / 'models' / 'deepcw'
MIN_PENDING_SECONDS = 2
STEP_SECONDS = 1
PILEUP_WINDOW_SECONDS = 8
DETECT_INTERVAL_MS = 250
PILEUP_FILTER_WIDTH_HZ = 50
PILEUP_MATCH_HZ = 15
PILEUP_MAX_PEAKS = 5
PILEUP_LOCK_SNR_DB = 12
PILEUP_RELEASE_SNR_DB = 9
PILEUP_CONFIRM_MS = 400
PILEUP_HOLD_MS = 5000
SIDEBAND_MASK_HZ = 150
SIDEBAND_MASK_DB = 18
PROMINENCE_SEARCH_BINS = 10
MIN_PROMINENCE_DB = 6
MAX_CANDIDATE_DYNAMIC_RANGE_DB = 35
DECODE_INTERVAL_MS = 1000
KEEP_SECONDS = 16
RETUNE_WINDOW_SECONDS = 4
# ONNX Runtime 1.16.3, the last version for macOS 10.15, reads IR versions up to 9.
MAX_IR_VERSION = 9

_sessions = None
_sessions_lock = threading.Lock()


def available():
    """True when the models and onnxruntime are present (does not load them)."""
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        return False
    return all((MODEL_DIR / name).is_file()
               for name in ('model.onnx', 'model_narrow.onnx',
                            'model.onnx.json', 'model_narrow.onnx.json'))


def _model_bytes(path):
    """Model file contents, labelled with an IR version every supported runtime reads.

    The published files declare IR version 10 but use nothing newer than 9. The
    files stay identical to upstream; only the in-memory copy is relabelled.
    """
    data = bytearray(path.read_bytes())
    # ModelProto starts with field 1 (ir_version): tag 0x08, then a one-byte varint.
    if data[0] == 0x08 and MAX_IR_VERSION < data[1] < 0x80:
        data[1] = MAX_IR_VERSION
    return bytes(data)


def _load_sessions():
    global _sessions
    with _sessions_lock:
        if _sessions is not None:
            return _sessions
        import onnxruntime as ort
        wide_meta = json.loads((MODEL_DIR / 'model.onnx.json').read_text())
        narrow_meta = json.loads((MODEL_DIR / 'model_narrow.onnx.json').read_text())
        wide = ort.InferenceSession(_model_bytes(MODEL_DIR / 'model.onnx'),
                                    providers=['CPUExecutionProvider'])
        narrow = ort.InferenceSession(_model_bytes(MODEL_DIR / 'model_narrow.onnx'),
                                      providers=['CPUExecutionProvider'])
        _sessions = {'wide': wide, 'narrow': narrow,
                     'wide_meta': wide_meta, 'narrow_meta': narrow_meta}
        return _sessions


def _runtime_meta(meta, input_rate):
    """Retune the model's STFT contract to the incoming sample rate.

    The model was trained on 12.5 Hz bins and 15 ms frames. Keeping that
    time-frequency tiling at 48 kHz (3840-point FFT, 720-sample hop) produces
    the same spectrogram the model sees after its 3.2 kHz front end, without a
    resampler that would discard carriers above 1.5 kHz.
    """
    tuned = dict(meta)
    tuned['sample_rate'] = int(input_rate)
    tuned['fft_length'] = int(round(input_rate / 12.5))
    tuned['win_length'] = tuned['fft_length']
    tuned['hop_length'] = int(round(input_rate * 0.015))
    tuned['output_time_stride'] = 2
    return tuned



def _hann(length):
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(length) / length)).astype(np.float64)


def _spectrogram(audio, meta, bin_indices):
    fft_length = int(meta['fft_length'])
    hop = int(meta['hop_length'])
    win_length = int(meta.get('win_length') or fft_length)
    audio = np.asarray(audio, dtype=np.float32)
    if audio.size < fft_length:
        raise ValueError(f'Audio is too short for fft_length={fft_length}')
    pad = fft_length // 2
    padded = np.pad(audio, (pad, pad), mode='reflect')
    frames = 1 + (padded.size - fft_length) // hop
    view = np.lib.stride_tricks.sliding_window_view(padded, fft_length)[::hop][:frames]
    window = np.zeros(fft_length, dtype=np.float64)
    window[:win_length] = _hann(win_length)
    spectrum = np.fft.rfft(view * window, axis=1)
    values = np.abs(spectrum[:, bin_indices]).astype(np.float64)

    quantile = float(meta.get('noise_level_quantile', 0.9))
    sorted_values = np.sort(values.ravel())
    if sorted_values.size:
        rayleigh = math.sqrt(-2 * math.log(1 - quantile))
        index = int(math.floor(quantile * (sorted_values.size - 1)))
        noise = max(sorted_values[index] / max(rayleigh, 1e-9),
                    sorted_values[-1] * 1e-3, 1e-5)
        values = np.log1p(values / max(noise, 1e-12))
    return values.astype(np.float32)


def _wide_tensor(audio, meta):
    bin_hz = float(meta['sample_rate']) / float(meta['fft_length'])
    start = math.ceil(float(meta['spectrogram_min_freq_hz']) / bin_hz)
    stop = math.floor(float(meta['spectrogram_max_freq_hz']) / bin_hz) + 1
    bins = list(range(start, stop))
    if len(bins) != int(meta['spectrogram_frequency_bins']):
        raise RuntimeError(f'Wide bin count {len(bins)} != metadata {meta["spectrogram_frequency_bins"]}')
    data = _spectrogram(audio, meta, bins)
    return data.reshape(1, 1, data.shape[0], data.shape[1])


def _narrow_tensor(audio, meta, carrier_hz):
    if not np.isfinite(carrier_hz):
        raise ValueError(f'Invalid carrier frequency: {carrier_hz}')
    bin_hz = float(meta['sample_rate']) / float(meta['fft_length'])
    target = int(round(carrier_hz / bin_hz))
    limit = int(meta['fft_length']) // 2
    bins = [max(0, min(limit, target + delta)) for delta in (-1, 0, 1)]
    data = _spectrogram(audio, meta, bins)
    return data.reshape(1, 1, data.shape[0], data.shape[1])


def _run(session, meta, tensor):
    name = meta['onnx_input_name']
    output = session.run([meta['onnx_output_name']], {name: tensor})[0]
    return np.asarray(output, dtype=np.float32)


def _smoothstep(value):
    t = max(0.0, min(1.0, value))
    return t * t * (3 - 2 * t)


def _view_weight(left_seconds, right_seconds):
    return max(1e-3, _smoothstep(left_seconds / 2.0) * _smoothstep(right_seconds / 1.0))


def _log_softmax(values):
    peak = float(np.max(values))
    return values - (peak + math.log(float(np.sum(np.exp(values - peak)))))


def _to_dilated_log_probs(logits, frame_count, class_count, blank_index):
    log_probs = np.array(logits[:frame_count * class_count], dtype=np.float64).reshape(frame_count, class_count)
    log_probs = np.vstack([_log_softmax(row) for row in log_probs])
    dilated = log_probs.copy()
    for frame in range(frame_count):
        first = max(0, frame - 1)
        last = min(frame_count - 1, frame + 1)
        if last > first:
            for index in range(class_count):
                if index != blank_index:
                    dilated[frame, index] = max(dilated[frame, index],
                                                float(np.max(log_probs[first:last + 1, index])))
        dilated[frame] = _log_softmax(dilated[frame])
    return dilated.astype(np.float32)


def _decode_ctc_greedy(scores, vocabulary, context):
    blank_index = vocabulary['blank_index']
    space_index = vocabulary['space_index']
    chars = vocabulary['chars']
    word_boundary_frames = vocabulary['word_boundary_frames']
    frame_count, class_count = scores.shape
    argmax = np.argmax(scores, axis=1).astype(np.int32)

    indices = argmax.copy()
    if space_index >= 0:
        if context['previous_symbol'] == 'char':
            previous = -2
        elif context['previous_symbol'] == 'space':
            previous = space_index
        else:
            previous = -1
        frame = 0
        while frame < frame_count:
            if indices[frame] != blank_index:
                previous = int(indices[frame])
                frame += 1
                continue
            run_start = frame
            while frame < frame_count and indices[frame] == blank_index:
                frame += 1
            next_index = int(indices[frame]) if frame < frame_count else -1
            run_length = frame - run_start + (context['blank_frames'] if run_start == 0 else 0)
            if (run_length >= word_boundary_frames and previous != -1
                    and previous != space_index and next_index >= 0
                    and next_index != space_index):
                indices[run_start:frame] = space_index

    spans = []
    previous_index = -1
    active = None
    for frame in range(frame_count):
        index = int(indices[frame])
        if index == blank_index:
            previous_index = -1
            active = None
            continue
        if index == previous_index:
            if active is not None:
                active['end_frame'] = frame
            continue
        previous_index = index
        char = chars[index] if 0 <= index < len(chars) else ''
        if not char:
            active = None
            continue
        active = {'char': char, 'start_frame': frame, 'end_frame': frame}
        spans.append(active)
    return spans, argmax


def _lane_text(spans, prepend_space):
    text = ''
    has_leading_space = prepend_space
    pending_space = False
    for span in spans:
        if span['char'].isspace():
            if not text:
                has_leading_space = True
            else:
                pending_space = True
            continue
        if pending_space:
            text += ' '
            pending_space = False
        text += span['char']
    return {'text': text, 'prepend_space': has_leading_space}


class PosteriorStitcher:
    def __init__(self, meta, start_frame=0):
        stride = int(meta.get('output_time_stride') or 1)
        self.hop_length = int(meta['hop_length']) * stride
        self.frames_per_second = float(meta['sample_rate']) / self.hop_length
        self.max_segment_samples = int(round(12 * float(meta['sample_rate'])))
        self.left_context_frames = int(round(4 * float(meta['sample_rate']) / self.hop_length))
        self.freeze_guard_frames = int(round(2 * float(meta['sample_rate']) / self.hop_length))
        chars = list(meta['chars'])
        self.vocabulary = {
            'chars': chars,
            'blank_index': int(meta['blank_index']),
            'space_index': chars.index(' ') if ' ' in chars else -1,
            'word_boundary_frames': int(math.ceil(134 / stride)),
        }
        self.class_count = int(meta['num_classes'])
        self.row_base = int(start_frame)
        self.sums = np.zeros((0, self.class_count), dtype=np.float32)
        self.weights = np.zeros(0, dtype=np.float32)
        self.covered_end = self.row_base
        self.frozen_end = self.row_base
        self.committed_end = self.row_base
        self.context = {'previous_symbol': 'none', 'blank_frames': 0}
        self.has_committed_text = False

    @property
    def context_start_frame(self):
        return max(self.row_base, self.frozen_end - self.left_context_frames)

    def window_start_frame(self, end_sample):
        return max(self.context_start_frame,
                   int(math.ceil((end_sample - self.max_segment_samples) / self.hop_length)))

    def add_window(self, start_frame, logits, frame_count, is_final=False):
        if frame_count <= 0:
            if is_final:
                self.frozen_end = self.covered_end
            return
        class_count = self.class_count
        end_frame = start_frame + frame_count
        self._ensure_rows(end_frame)
        log_probs = _to_dilated_log_probs(logits, frame_count, class_count,
                                          self.vocabulary['blank_index'])
        first = max(0, self.frozen_end - start_frame)
        for frame in range(first, frame_count):
            left = math.inf if start_frame == 0 else frame / self.frames_per_second
            right = math.inf if is_final else (frame_count - 1 - frame) / self.frames_per_second
            weight = _view_weight(left, right)
            row = start_frame + frame - self.row_base
            self.sums[row] += weight * log_probs[frame]
            self.weights[row] += weight
        self.covered_end = max(self.covered_end, end_frame)
        self.frozen_end = self.covered_end if is_final else max(
            self.frozen_end, end_frame - self.freeze_guard_frames)

    def take(self, final=False):
        start_frame = self.committed_end
        frame_count = self.covered_end - start_frame
        if frame_count <= 0:
            return {'committed': None, 'pending': _lane_text([], False)}

        starts_word = not self.has_committed_text or self.context['previous_symbol'] == 'space'
        relative_spans, argmax = _decode_ctc_greedy(
            self._read_scores(start_frame, self.covered_end), self.vocabulary, self.context)
        spans = [{**span,
                  'start_frame': span['start_frame'] + start_frame,
                  'end_frame': span['end_frame'] + start_frame}
                 for span in relative_spans]
        commit_limit = math.inf if final else self.frozen_end
        committed_count = 0
        for index, span in enumerate(spans):
            if span['end_frame'] + 1 >= commit_limit:
                break
            if not span['char'].isspace():
                committed_count = index + 1

        committed = None
        if committed_count:
            committed_spans = spans[:committed_count]
            committed = _lane_text(committed_spans, starts_word)
            self.has_committed_text = True
            self.committed_end = committed_spans[committed_count - 1]['end_frame'] + 1
            self.context = {'previous_symbol': 'char', 'blank_frames': 0}

        remaining = spans[committed_count:]
        next_character = next((span for span in remaining if not span['char'].isspace()), None)
        release_limit = self.covered_end if final else self.frozen_end
        release_end = min(release_limit, next_character['start_frame'] if next_character else math.inf) - 1
        previous_symbol = self.context['previous_symbol']
        blank_frames = self.context['blank_frames']
        for frame in range(self.committed_end, int(max(self.committed_end, release_end))):
            if argmax[frame - start_frame] == self.vocabulary['space_index']:
                previous_symbol = 'space'
                blank_frames = 0
            else:
                blank_frames += 1
        if release_end > self.committed_end:
            self.context = {'previous_symbol': previous_symbol, 'blank_frames': blank_frames}
            self.committed_end = int(release_end)
        self._drop_rows_before(self.committed_end)

        pending = _lane_text([span for span in remaining if span['end_frame'] >= self.committed_end],
                             not self.has_committed_text
                             or self.context['previous_symbol'] == 'space')
        return {'committed': committed, 'pending': pending}

    def _ensure_rows(self, end_frame):
        needed = end_frame - self.row_base
        if needed <= self.weights.size:
            return
        capacity = max(needed, self.weights.size * 2, 256)
        sums = np.zeros((capacity, self.class_count), dtype=np.float32)
        sums[:self.sums.shape[0]] = self.sums
        weights = np.zeros(capacity, dtype=np.float32)
        weights[:self.weights.size] = self.weights
        self.sums = sums
        self.weights = weights

    def _drop_rows_before(self, frame):
        drop = min(frame - self.row_base, self.weights.size)
        if drop <= 0:
            return
        self.sums[:self.sums.shape[0] - drop] = self.sums[drop:]
        self.sums[self.sums.shape[0] - drop:] = 0
        self.weights[:self.weights.size - drop] = self.weights[drop:]
        self.weights[self.weights.size - drop:] = 0
        self.row_base += drop

    def _read_scores(self, start_frame, end_frame):
        class_count = self.class_count
        scores = np.full((end_frame - start_frame, class_count), -30.0, dtype=np.float32)
        for frame in range(start_frame, end_frame):
            row = frame - self.row_base
            weight = self.weights[row] if 0 <= row < self.weights.size else 0.0
            target = frame - start_frame
            if not weight > 0:
                scores[target, self.vocabulary['blank_index']] = 0.0
                continue
            scores[target] = self.sums[row] / weight
        return scores


def _percentile(values, fraction):
    if values.size == 0:
        return 0.0
    index = int(min(values.size - 1, max(0, math.floor(fraction * (values.size - 1)))))
    return float(values[index])


def _select_separated(candidates, max_candidates=PILEUP_MAX_PEAKS,
                      min_separation_hz=PILEUP_FILTER_WIDTH_HZ):
    selected = []
    for candidate in candidates:
        if len(selected) >= max_candidates:
            break
        if all(abs(current['frequency'] - candidate['frequency']) >= min_separation_hz
               for current in selected):
            selected.append(candidate)
    return selected


def _detect_candidates(samples, rate, min_hz=100.0, max_hz=3000.0):
    from scipy.ndimage import maximum_filter1d
    rate = int(rate)
    window_samples = min(samples.size, PILEUP_WINDOW_SECONDS * rate)
    if window_samples < 1024:
        return []
    samples = np.asarray(samples[-window_samples:], dtype=np.float32)
    fft_size = 4096 if rate >= 48000 else 1024
    hop = max(1, rate // 50)
    bin_hz = rate / fft_size
    min_bin = max(1, math.ceil(min_hz / bin_hz))
    max_bin = min(fft_size // 2 - 1, math.floor(max_hz / bin_hz))
    frames = 1 + (samples.size - fft_size) // hop
    if frames <= 0 or max_bin < min_bin:
        return []
    view = np.lib.stride_tricks.sliding_window_view(samples, fft_size)[::hop][:frames]
    spectrum = np.fft.rfft(view * _hann(fft_size), axis=1)
    powers = (np.abs(spectrum[:, min_bin:max_bin + 1]) ** 2).astype(np.float64)

    noise_power = float(np.median(powers))
    if not noise_power > 0:
        return []
    sorted_columns = np.sort(powers, axis=0)
    index = int(math.floor(0.9 * (frames - 1)))
    on_power = sorted_columns[index]
    snr = 10 * np.log10(np.maximum(on_power, 1e-12) / max(noise_power, 1e-12))

    mask_bins = math.ceil(SIDEBAND_MASK_HZ / bin_hz)
    local = maximum_filter1d(snr, size=2 * mask_bins + 1, mode='nearest')
    snr = np.where(local > snr + SIDEBAND_MASK_DB, 0.0, snr)

    bins = snr.size
    candidates = []
    for index in range(1, bins - 1):
        if snr[index] < PILEUP_RELEASE_SNR_DB:
            continue
        if snr[index] < snr[index - 1] or snr[index] < snr[index + 1]:
            continue
        left_floor = float(np.min(snr[max(0, index - PROMINENCE_SEARCH_BINS):index + 1]))
        right_floor = float(np.min(snr[index:min(bins, index + PROMINENCE_SEARCH_BINS + 1)]))
        if snr[index] - max(left_floor, right_floor) < MIN_PROMINENCE_DB:
            continue
        candidates.append({'frequency': (min_bin + index) * bin_hz,
                           'snr_db': float(snr[index])})
    if not candidates:
        return []
    strongest = max(candidate['snr_db'] for candidate in candidates)
    in_range = [candidate for candidate in candidates
                if candidate['snr_db'] >= strongest - MAX_CANDIDATE_DYNAMIC_RANGE_DB]
    in_range.sort(key=lambda candidate: candidate['snr_db'], reverse=True)
    return _select_separated(in_range)


class MultiCwTracker:
    def __init__(self, sessions, on_channel_open=None, on_channel_close=None,
                 on_channel_text=None, min_hz=100.0, max_hz=3000.0, input_rate=48000):
        self.narrow = sessions['narrow']
        self.narrow_meta = sessions['narrow_meta']
        self.on_channel_open = on_channel_open
        self.on_channel_close = on_channel_close
        self.on_channel_text = on_channel_text
        self.min_hz = float(min_hz)
        self.max_hz = float(max_hz)
        self.input_rate = int(input_rate)
        self.min_channel_samples = 2 * self.input_rate
        self.tracked = []
        self.channels = {}
        self.next_id = 1
        self.last_detect_ms = -math.inf

    def update(self, samples, now_ms, buffer_start, total_samples):
        if now_ms - self.last_detect_ms >= DETECT_INTERVAL_MS:
            self.last_detect_ms = now_ms
            raw = _detect_candidates(samples, self.input_rate, self.min_hz, self.max_hz)
            retained = [candidate for candidate in raw
                        if candidate['snr_db'] >= PILEUP_LOCK_SNR_DB
                        or (candidate['snr_db'] >= PILEUP_RELEASE_SNR_DB
                            and any(abs(track['frequency'] - candidate['frequency']) < PILEUP_MATCH_HZ
                                    for track in self.tracked))]
            self._update_tracked(retained, now_ms)
            self._sync_channels(now_ms, total_samples)
        for channel in list(self.channels.values()):
            self._decode_channel(channel, samples, now_ms, buffer_start, total_samples)

    def _update_tracked(self, raw, now_ms):
        matched = set()
        for candidate in raw:
            match = None
            for index, track in enumerate(self.tracked):
                if index in matched:
                    continue
                if abs(track['frequency'] - candidate['frequency']) < PILEUP_MATCH_HZ:
                    match = index
                    break
            if match is not None:
                matched.add(match)
                track = self.tracked[match]
                track['frequency'] = track['frequency'] * 0.3 + candidate['frequency'] * 0.7
                track['snr_db'] = candidate['snr_db']
                track['last_seen'] = now_ms
                continue
            self.tracked.append({'id': self.next_id,
                                 'frequency': candidate['frequency'],
                                 'snr_db': candidate['snr_db'],
                                 'first_seen': now_ms,
                                 'last_seen': now_ms})
            self.next_id += 1
        self.tracked = [track for track in self.tracked
                        if now_ms - track['last_seen'] < PILEUP_HOLD_MS]

    def _confirmed(self, now_ms):
        confirmed = [track for track in self.tracked
                     if now_ms - track['first_seen'] >= PILEUP_CONFIRM_MS]
        confirmed.sort(key=lambda track: track['snr_db'], reverse=True)
        picked = _select_separated(confirmed)
        return sorted(({'id': track['id'], 'frequency': int(round(track['frequency']))}
                       for track in picked), key=lambda track: track['frequency'])

    def _sync_channels(self, now_ms, total_samples):
        confirmed = self._confirmed(now_ms)
        live_ids = {track['id'] for track in confirmed}
        for channel_id, channel in list(self.channels.items()):
            if channel_id in live_ids:
                continue
            self._finish_channel(channel)
            del self.channels[channel_id]
        hop = self.narrow_meta['hop_length'] * int(self.narrow_meta.get('output_time_stride') or 1)
        for track in confirmed:
            live = next((candidate for candidate in self.tracked
                         if candidate['id'] == track['id']), None)
            if live is None:
                continue
            channel = self.channels.get(track['id'])
            if channel is None:
                anchor = max(0, math.ceil((total_samples - self.min_channel_samples) / hop))
                channel = {'id': track['id'], 'hz': int(round(live['frequency'])),
                           'frequency': live['frequency'], 'text': '',
                           'stitcher': PosteriorStitcher(self.narrow_meta, anchor),
                           'last_run_ms': -math.inf}
                self.channels[track['id']] = channel
                if self.on_channel_open:
                    self.on_channel_open(channel['hz'])
            else:
                channel['frequency'] = live['frequency']

    def _decode_channel(self, channel, samples, now_ms, buffer_start, total_samples):
        if total_samples < self.min_channel_samples:
            return
        if now_ms - channel['last_run_ms'] < DECODE_INTERVAL_MS:
            return
        channel['last_run_ms'] = now_ms
        start_frame = channel['stitcher'].window_start_frame(total_samples)
        start_sample = start_frame * channel['stitcher'].hop_length - buffer_start
        if start_sample < 0 or samples.size - start_sample < channel['stitcher'].hop_length * 2:
            return
        tensor = _narrow_tensor(samples[start_sample:], self.narrow_meta, channel['frequency'])
        logits = _run(self.narrow, self.narrow_meta, tensor)
        channel['stitcher'].add_window(start_frame, logits.reshape(-1), logits.shape[1], False)
        committed = channel['stitcher'].take(False)['committed']
        self._append(channel, committed)

    def _append(self, channel, committed):
        if not committed or not committed['text']:
            return
        text = committed['text']
        if committed['prepend_space'] and channel['text']:
            text = ' ' + text
        channel['text'] += text
        if self.on_channel_text:
            self.on_channel_text(channel['hz'], text)

    def finish(self):
        for channel in list(self.channels.values()):
            self._finish_channel(channel)
        self.channels.clear()

    def _finish_channel(self, channel):
        committed = channel['stitcher'].take(True)['committed']
        self._append(channel, committed)
        if self.on_channel_close:
            self.on_channel_close(channel['hz'])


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
        self.follow_tone = self.auto_tone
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

    def _follow_tone(self):
        """Move to the strongest signal once the current one has gone.

        The wide model hears every tone from 400 to 1200 Hz, so moving between
        two of those needs no change.
        """
        window = RETUNE_WINDOW_SECONDS * self.input_rate
        candidates = [candidate for candidate in _detect_candidates(
                          self.audio[-window:], self.input_rate, self.lo_hz, self.hi_hz)
                      if candidate['snr_db'] >= PILEUP_LOCK_SNR_DB]
        if not candidates:
            return
        if self.use_wide:
            present = any(400.0 <= c['frequency'] <= 1200.0 for c in candidates)
        else:
            present = any(abs(c['frequency'] - self.tone_hz) < PILEUP_FILTER_WIDTH_HZ
                          for c in candidates)
        if present:
            return
        self._emit(self.stitcher.take(True)['committed'])
        self.tone_hz = float(candidates[0]['frequency'])
        self.use_wide = 400.0 <= self.tone_hz <= 1200.0
        meta = self.wide_meta if self.use_wide else self.narrow_meta
        hop = meta['hop_length'] * int(meta['output_time_stride'])
        start = max(self.buffer_start, self.total_samples - window)
        self.stitcher = PosteriorStitcher(meta, math.ceil(start / hop))

    def _emit(self, committed):
        if not committed or not committed['text']:
            return
        text = committed['text']
        if committed['prepend_space'] and self.transcript:
            text = ' ' + text
        self.transcript += text
        if self.on_text:
            self.on_text(text)

    def _step_single(self, final=False):
        if self.auto_tone and not self._resolve_single_tone():
            return
        if (not final and self.last_window_end != 0
                and self.total_samples - self.last_window_end < STEP_SECONDS * self.input_rate):
            return
        if self.follow_tone and not final:
            self._follow_tone()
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
        self._emit(self.stitcher.take(final)['committed'])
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

