"""Browser-activity lease used to release devices when the app is unattended."""
from __future__ import annotations

import os
import time
from threading import Lock

INACTIVE_TIMEOUT = max(5.0, float(os.environ.get('SSB_LAB_INACTIVE_TIMEOUT', '300')))


class Activity:
    def __init__(self):
        self.lock = Lock()
        self.seen = False
        self.active = False
        self.first_seen = 0.0
        self.last_active = 0.0

    def touch(self, active):
        now = time.monotonic()
        with self.lock:
            if not self.seen:
                self.first_seen = now
            self.seen = True
            self.active = bool(active)
            if self.active:
                self.last_active = now

    def should_shutdown(self):
        with self.lock:
            if not self.seen:
                return False
            # A page that has never been focused still gets one full timeout
            # after its first heartbeat.
            anchor = self.last_active or self.first_seen
            return time.monotonic() - anchor > INACTIVE_TIMEOUT


ACTIVITY = Activity()
