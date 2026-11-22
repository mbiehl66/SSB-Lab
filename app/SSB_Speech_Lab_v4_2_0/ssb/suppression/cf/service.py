"""Public API for the offline conventional-processing job.

Audio sources, digital decoding and UI routes must use this service instead
of importing the mutable JOB singleton or acquiring its lock themselves.
All job-state transitions remain serialized on the original lock.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from .job import JOB


def snapshot():
    """Return the stable /api/status processing fields, without mutable aliases."""
    with JOB.lock:
        return {
            'selected': str(JOB.selected) if JOB.selected else '',
            'busy': JOB.busy,
            'status': JOB.status,
            'error': JOB.error,
            'result': deepcopy(JOB.result),
        }


def selected_source():
    """Return the selected recording, or None (never expose the job lock)."""
    with JOB.lock:
        return JOB.selected


def available_source():
    """Return the current source only when it still exists on disk."""
    path = selected_source()
    return path if path is not None and path.is_file() else None


def require_source():
    path = available_source()
    if path is None:
        raise FileNotFoundError('Load a recording first')
    return path


def is_busy():
    with JOB.lock:
        return bool(JOB.busy)


def ensure_selection_allowed(recording_active=False):
    with JOB.lock:
        if JOB.busy or recording_active:
            raise RuntimeError('Stop the current job before selecting another recording')


def select_source(path):
    """Atomically replace the input selection and invalidate old job results."""
    with JOB.lock:
        if JOB.busy:
            raise RuntimeError('Stop the current job before selecting another recording')
        JOB.selected = Path(path)
        JOB.result = None
        JOB.error = ''
        return JOB.selected


def track_path(name):
    """Authorize only files advertised in the most recent processing result."""
    with JOB.lock:
        if (JOB.result is None or JOB.output_dir is None
                or name not in [x['file'] for x in JOB.result.get('tracks', [])]):
            raise FileNotFoundError('Track is unavailable')
        return JOB.output_dir / name


def begin_processing(output_dir, recording_active=False):
    """Claim the sole worker slot and return its selected source."""
    with JOB.lock:
        if JOB.busy:
            raise RuntimeError('Already processing')
        if recording_active:
            raise RuntimeError('Stop recording before processing')
        if not JOB.selected or not JOB.selected.exists():
            raise ValueError('Load a WAV or record audio before processing')
        source = JOB.selected
        JOB.busy = True
        JOB.status = 'Starting DSP'
        JOB.result = None
        JOB.output_dir = Path(output_dir)
        JOB.error = ''
        return source


def set_progress(message):
    with JOB.lock:
        JOB.status = message


def finish_processing(result=None, error=None):
    """Publish the terminal state of the worker, then release its slot."""
    with JOB.lock:
        if error is None:
            JOB.result = result
            JOB.status = 'Finished'
        else:
            JOB.error = str(error)
            JOB.status = 'Processing failed'
        JOB.busy = False
