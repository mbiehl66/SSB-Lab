"""Read-only CAT sideband selection; actual changes belong to the DSP owner."""
from threading import Lock
import time

class SidebandControl:
    def __init__(self, initial, auto=False, clock=time.monotonic):
        if initial not in ('usb','lsb'):raise ValueError('Invalid initial sideband')
        self.lock=Lock();self.clock=clock
        self.policy='auto' if auto else initial
        self.applied=initial;self.observed=None;self.observed_at=None
        self.poll_error=None;self.changes=0

    def configure(self, policy):
        if policy not in ('auto','usb','lsb'):raise ValueError('Expected auto, usb or lsb')
        with self.lock:self.policy=policy

    def observe(self, reply, error=None):
        with self.lock:
            if reply is not None and not reply.get('cached'):
                self.observed=reply.get('mode');self.observed_at=self.clock()
            self.poll_error=error

    def _desired(self):
        if self.policy!='auto':return self.policy
        if (self.observed_at is not None and self.clock()-self.observed_at<=3
                and self.observed in ('usb','lsb')):return self.observed
        return self.applied

    def apply(self, receiver):
        with self.lock:
            side=self._desired()
            if side==self.applied:return False
            receiver.select_sideband(side)
            self.applied=side;self.changes+=1
            return True

    def state(self):
        with self.lock:
            age=None if self.observed_at is None else max(0.,self.clock()-self.observed_at)
            return dict(policy=self.policy,applied=self.applied,requested=self._desired(),
                        radio_mode=self.observed,mode_age_ms=None if age is None else age*1000,
                        synchronized=self.policy=='auto' and age is not None and age<=3 and self.observed==self.applied,
                        poll_error=self.poll_error,changes=self.changes)
