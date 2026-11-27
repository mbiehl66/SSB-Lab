"""Live neural and VAD sessions.

Sessions are local-only, short-lived, and use a separate inference state per
uninterrupted playback. One session never processes concurrent packets or
packets out of order.
"""
from __future__ import annotations

from threading import Lock

NEURAL_SESSIONS = {}
NEURAL_SESSION_LOCK = Lock()
VAD_SESSIONS = {}
VAD_SESSION_LOCK = Lock()


def vad_session_close(sid):
    with VAD_SESSION_LOCK:
        VAD_SESSIONS.pop(sid, None)


def neural_session_close(sid):
    with NEURAL_SESSION_LOCK:
        session = NEURAL_SESSIONS.pop(sid, None)
    if session is not None:
        with session['lock']:
            session['closed'] = True
            session['model'].close()


def close_all():
    with NEURAL_SESSION_LOCK:
        ids = list(NEURAL_SESSIONS)
    for sid in ids:
        neural_session_close(sid)
    with VAD_SESSION_LOCK:
        vids = list(VAD_SESSIONS)
    for sid in vids:
        vad_session_close(sid)
