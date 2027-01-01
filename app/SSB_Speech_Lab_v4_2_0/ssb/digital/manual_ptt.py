"""The Digital TX button: PTT held by a page, released without one."""
from __future__ import annotations

import threading
import time


class ManualPTT:
    HARD_LIMIT_S = 120.0
    RELEASE_TRIES = 10

    def __init__(self, ptt):
        self.ptt = ptt
        self.lock = threading.RLock()
        self.since = None      # set while the radio is, or may be, keyed
        self.renewed = 0.0
        self.releasing = 0     # failed release attempts so far

    def key(self, on):
        with self.lock:
            if not on:
                return self.release()
            # Before keying: a lost reply can still leave the radio transmitting.
            self.since = self.renewed = time.monotonic()
            self.releasing = 0
            ok = self.ptt.key(True)
            if not ok:
                self.release()
            return ok

    def release(self):
        with self.lock:
            ok = self.ptt.key(False)
            self.releasing += 1
            if ok or self.releasing >= self.RELEASE_TRIES:
                self.since = None
                self.releasing = 0
            elif self.since is None:
                self.since = time.monotonic()
            return ok

    def renew(self):
        """The page that holds the TX button is still open."""
        with self.lock:
            self.renewed = time.monotonic()

    def check(self, lease):
        with self.lock:
            if self.since is None:
                return
            now = time.monotonic()
            if self.releasing or now - self.renewed > lease or now - self.since > self.HARD_LIMIT_S:
                self.release()
