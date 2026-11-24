"""DPDF-only state-preserving recovery of bounded, expired input gaps."""
from threading import Lock


class GapInference:
    def __init__(self, backend, lag_samples=2654, max_gap_ms=240, restart_warmup_ms=1200):
        self.backend = backend
        self.packet = backend.packet_size
        if self.packet != 480 or backend.native_sr != 16000 or lag_samples != 2654:
            raise ValueError('Gap policy requires calibrated 16 kHz DPDF / 10 ms packets')
        self.guard = ((lag_samples+self.packet-1)//self.packet)*self.packet
        self.max_gap = max_gap_ms*48
        self.restart_warmup = restart_warmup_ms*48
        self.lock = Lock()
        self.last = None
        self.guard_until = 0
        self.episode_gap = 0
        self.gaps = self.skipped_samples = self.withheld = self.rejected_gaps = self.resets = 0

    def process(self, item):
        key, samples = item
        with self.lock:
            if self.last is None:
                # On a nonzero first packet (e.g. restart), do not expose a
                # cold-start history. Normal initial packet zero is unchanged.
                if key != 0:self.guard_until = key+self.restart_warmup
            else:
                expected = self.last+self.packet
                gap = key-expected
                if gap < 0 or gap % self.packet:
                    raise RuntimeError('Invalid DPDF input clock')
                if expected >= self.guard_until:self.episode_gap = 0
                if gap:
                    if self.episode_gap+gap > self.max_gap:
                        self.rejected_gaps += 1
                        raise RuntimeError('DPDF skipped input exceeds validated gap bound')
                    self.gaps += 1
                    self.skipped_samples += gap
                    self.episode_gap += gap
                    self.guard_until = max(self.guard_until,key+self.guard)
            self.last = key
        # Model state is advanced only by its existing single worker owner.
        y = self.backend.process(samples)
        with self.lock:
            if key < self.guard_until:
                self.withheld += 1
                return None
        return y

    def reset(self):
        self.backend.reset()
        with self.lock:
            self.last = None
            self.guard_until = self.episode_gap = 0
            self.resets += 1

    def state(self):
        with self.lock:
            return dict(gaps=self.gaps,skipped_samples=self.skipped_samples,
                        withheld=self.withheld,rejected_gaps=self.rejected_gaps,
                        resets=self.resets,guard_samples=self.guard,
                        max_gap_samples=self.max_gap,
                        guard_active=self.last is not None and self.last<self.guard_until)
