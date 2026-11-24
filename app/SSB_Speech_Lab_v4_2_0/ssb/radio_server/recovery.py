"""Opt-in bounded recovery of one stateful inference owner, not the DSP chain."""
import time


class RecoveringWorker:
    def __init__(self, worker, warmup_samples, clock=time.monotonic):
        self.worker = worker
        self.warmup_samples = warmup_samples
        self.clock = clock
        self.retry_at = None
        self.valid_from = None
        self.attempts = self.faults = self.withheld = self.skipped = 0
        self.recovered = self.consecutive = 0
        self.last_fault = None

    def _fault(self):
        error, busy = self.worker.health()
        if error is not None and self.retry_at is None:
            self.faults += 1
            self.last_fault = error
            self.retry_at = self.clock() + min(2., .25 * 2 ** min(self.consecutive, 3))
            self.consecutive += 1
        return error, busy

    def submit(self, key, value, **kwargs):
        error, busy = self._fault()
        if error is not None:
            if busy or self.clock() < self.retry_at:
                self.skipped += 1
                return False
            # The owner has returned from its in-flight operation. No waiting,
            # no concurrent model reset, and no replay of obsolete input.
            self.worker.reset()
            self.attempts += 1
            self.retry_at = None
            self.valid_from = key + self.warmup_samples
        accepted = self.worker.submit(key, value, **kwargs)
        if not accepted:
            self.skipped += 1
            self._fault()
        return accepted

    def drain(self):
        self._fault()
        out = self.worker.drain()
        if self.valid_from is None:
            return out
        valid = [item for item in out if item[0] >= self.valid_from]
        self.withheld += len(out) - len(valid)
        if valid:
            self.recovered += 1
            self.consecutive = 0
            self.valid_from = None
        return valid

    def reset(self):
        self.worker.reset()
        self.retry_at = self.valid_from = None
        self.consecutive = 0

    def state(self):
        return dict(self.worker.state(), recovery=dict(
            faults=self.faults, attempts=self.attempts, recovered=self.recovered,
            skipped=self.skipped, withheld=self.withheld, last_fault=self.last_fault,
            warming_up=self.valid_from is not None, waiting=self.retry_at is not None,
            warmup_samples=self.warmup_samples))

    def close(self):
        self.worker.close()
