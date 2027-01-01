"""Host page publishes UI state; remote pages submit control commands."""
from __future__ import annotations

import threading
import time
from collections import deque


class RemoteBridge:
    def __init__(self):
        self.cond = threading.Condition()
        self.state = None
        self.seq = 0
        self.commands = deque(maxlen=64)
        self.cmd_seq = 0
        self.viewed_at = None

    def viewed(self):
        """A remote page asked for the state; it does so four times a second."""
        with self.cond:
            first = not self._watching()
            self.viewed_at = time.monotonic()
            if first:
                self.cond.notify_all()

    def _watching(self, window=5.0):
        return self.viewed_at is not None and time.monotonic() - self.viewed_at < window

    def watching(self):
        with self.cond:
            return self._watching()

    def wake(self):
        with self.cond:
            self.cond.notify_all()

    def publish(self, state):
        with self.cond:
            self.state = state
            self.seq += 1

    def snapshot(self):
        with self.cond:
            return {'state': self.state, 'seq': self.seq}

    def command(self, cmd):
        with self.cond:
            self.cmd_seq += 1
            self.commands.append((self.cmd_seq, cmd))
            self.cond.notify_all()
            return self.cmd_seq

    def commands_since(self, since):
        with self.cond:
            return [c for s, c in self.commands if s > since], self.cmd_seq


BRIDGE = RemoteBridge()
HOST_LOCK = threading.Lock()
HOST_OWNER = {'id': None, 'until': 0.0}


def host_claim(host_id, lease=9.0, force=False):
    """Exactly one localhost page may publish state and consume commands."""
    now = time.monotonic()
    with HOST_LOCK:
        if force or HOST_OWNER['id'] == host_id or now > HOST_OWNER['until']:
            HOST_OWNER.update(id=host_id, until=now + lease)
            return True
        return False


def host_free():
    with HOST_LOCK:
        return HOST_OWNER['id'] is None or time.monotonic() > HOST_OWNER['until']


def host_touch(host_id, lease=9.0):
    now = time.monotonic()
    with HOST_LOCK:
        if HOST_OWNER['id'] != host_id or now > HOST_OWNER['until']:
            return False
        HOST_OWNER['until'] = now + lease
        return True
