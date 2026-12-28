"""Client for the separate RTTY/PSK modem program in ``plugins/rtty_psk``.

The program runs in its own process and exchanges audio and text through pipes;
its README describes the messages. No code of it is imported here.
"""
from __future__ import annotations

from collections import deque
import itertools
import json
import subprocess
import sys
import threading
import weakref

import numpy as np

from ssb import config

PROGRAM = config.APP_DIR / 'plugins' / 'rtty_psk' / 'plugin.py'
TIMEOUT_S = 60.0


def available():
    return PROGRAM.is_file()


class ModemPlugin:
    """One long-lived modem process, started on first use."""

    def __init__(self):
        self._lock = threading.Lock()
        self._process = None
        self._closed = deque()  # receivers to release with the next request

    def _start(self):
        if not available():
            raise RuntimeError('The RTTY/PSK plugin is not installed')
        options = {}
        if sys.platform == 'win32':
            options['creationflags'] = subprocess.CREATE_NO_WINDOW
        self._closed.clear()
        self._process = subprocess.Popen([sys.executable, str(PROGRAM)], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, **options)

    def _stop(self):
        process, self._process = self._process, None
        if process is not None:
            process.kill()
            process.wait()
            for pipe in (process.stdin, process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass

    def request(self, command, data=b'', process=None, **fields):
        """Send one request and return (process, answer, audio bytes).

        ``process`` is the one that holds the caller's receiver. A restarted
        process has lost that receiver's state, so the request then fails.
        """
        fields['command'] = command
        if data:
            fields['bytes'] = len(data)
        with self._lock:
            if self._process is not None and self._process.poll() is not None:
                self._stop()
            if process is not None and process is not self._process:
                raise RuntimeError('The RTTY/PSK plugin was restarted; restart the decoder')
            if self._process is None:
                self._start()
            current = self._process
            closed = []
            while self._closed:
                owner, number = self._closed.popleft()
                if owner is current:
                    closed.append(number)
            if closed:
                fields['close'] = closed
            watchdog = threading.Timer(TIMEOUT_S, current.kill)
            watchdog.daemon = True
            watchdog.start()
            try:
                current.stdin.write(json.dumps(fields).encode() + b'\n' + data)
                current.stdin.flush()
                answer = json.loads(current.stdout.readline())
                size = answer.get('bytes', 0)
                audio = current.stdout.read(size) if size else b''
                if len(audio) != size:
                    raise EOFError
            except (OSError, EOFError, ValueError) as error:
                self._stop()
                raise RuntimeError('The RTTY/PSK plugin stopped unexpectedly') from error
            finally:
                watchdog.cancel()
        if 'error' in answer:
            raise (ValueError if answer.get('invalid') else RuntimeError)(answer['error'])
        return current, answer, audio

    def stop(self):
        with self._lock:
            self._stop()


PLUGIN = ModemPlugin()
_NUMBERS = itertools.count(1)


class PluginReceiver:
    """One continuous 48 kHz receive stream decoded by the plugin."""

    def __init__(self, mode, tone_hz, reverse=False, qpsk_tracking=False):
        self.tone_hz = float(tone_hz)
        self.wpm = 0.0
        self._id = next(_NUMBERS)
        self._process, _, _ = PLUGIN.request('open', id=self._id, mode=mode, tone_hz=self.tone_hz,
                                             reverse=bool(reverse), qpsk_tracking=bool(qpsk_tracking))
        # Only queue the release: this may run at any moment, even inside a request.
        weakref.finalize(self, PLUGIN._closed.append, (self._process, self._id)).atexit = False

    def process(self, samples):
        data = np.asarray(samples, dtype='<f4').reshape(-1).tobytes()
        if not data:
            return ''
        return PLUGIN.request('receive', data, self._process, id=self._id)[1]['text']

    def diagnostics(self):
        return PLUGIN.request('diagnostics', process=self._process, id=self._id)[1]['diagnostics']


def transmit_audio(text, mode, tone_hz):
    """Return 48 kHz transmit audio. Keying the radio is the caller's job."""
    data = PLUGIN.request('transmit', text=text, mode=mode, tone_hz=float(tone_hz))[2]
    return np.frombuffer(data, dtype='<f4').astype(np.float32)
