"""Page presence: is a browser page still there to supervise the transmitter?

Only Quit (or closing Terminal) stops the app. A closed page must still never
leave the radio transmitting, and it need not hold the audio input forever.
"""
from __future__ import annotations

import time
from threading import Lock

# The page reports every 5 s. Browsers may slow a hidden page to once a minute.
VISIBLE_LEASE_S = 15.0
HIDDEN_LEASE_S = 75.0
# Without a page or any other listener, release the audio input after this long.
IDLE_AUDIO_S = 600.0


class Activity:
    def __init__(self):
        self.lock = Lock()
        self.active = False
        self.last_seen = None

    def touch(self, active):
        with self.lock:
            self.active = bool(active)
            self.last_seen = time.monotonic()

    def lease(self):
        return VISIBLE_LEASE_S if self.active else HIDDEN_LEASE_S

    def silent_for(self):
        """Seconds since any page reported; None before the first page."""
        with self.lock:
            return None if self.last_seen is None else time.monotonic() - self.last_seen

    def page_gone(self):
        silent = self.silent_for()
        return silent is not None and silent > self.lease()


ACTIVITY = Activity()


def supervise(voice, text_tx, manual_ptt, audio):
    """One watchdog pass; called about once a second."""
    manual_ptt.check(ACTIVITY.lease())
    if not ACTIVITY.page_gone():
        return
    if voice.keyed or voice.remote_keyed or voice.vox:
        print('Page closed; stopping voice transmit.', flush=True)
        voice.stop()
    if text_tx.active:
        print('Page closed; stopping digital transmit.', flush=True)
        text_tx.stop()
    if audio.stream is not None and not audio.subscribers and ACTIVITY.silent_for() > IDLE_AUDIO_S:
        audio.stop()
