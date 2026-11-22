"""DeepCW posterior smoothing, greedy CTC decoding and transcript stitching."""
from __future__ import annotations
import math
import numpy as np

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
