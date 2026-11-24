"""Dedicated serial DSP owner; input continuity is independent of delivery."""
import asyncio
import math
import time
from collections import deque
from threading import Condition, Thread
from .profiles import RATE
from .metrics import LatencyWindow
from .continuity import LoopMailbox


class DSPWorker:
    def __init__(self, capture, backlog_ms=None):
        self.capture = capture
        p = capture.profile
        if backlog_ms is None:
            backlog_ms = max(p.max_queue_ms, 80 if p.mode == 'contest' else 120)
        if not p.max_queue_ms <= backlog_ms <= 250:
            raise ValueError('DSP backlog must cover transport age and be <=250 ms')
        self.backlog_ms = backlog_ms
        self.capacity = max(1, math.ceil(backlog_ms * RATE / (1000 * p.block)))
        self.cv = Condition()
        self.queue = deque()
        self.thread = None
        self.outbox = None
        self.stopping = False
        self.error = None
        self.completed = self.state_processed = 0
        self.input_evicted = self.input_expired = self.delivery_expired = 0
        self.state_only = self.high_water = 0
        self.processing = LatencyWindow()
        self.queue_wait = LatencyWindow()
        self.start_age = LatencyWindow()
        self.finish_age = LatencyWindow()
        self.delivery_age = LatencyWindow()
        self.max_observed_ms = 0.

    def state(self):
        out = self.outbox.state() if self.outbox else None
        with self.cv:
            s = dict(error=self.error, completed=self.completed,
                     dropped=self.input_evicted+self.input_expired+self.delivery_expired+(out['evicted'] if out else 0),
                     state_processed=self.state_processed, input_evicted=self.input_evicted,
                     input_expired=self.input_expired, delivery_expired=self.delivery_expired,
                     state_only=self.state_only, queue_depth=len(self.queue),
                     queue_capacity=self.capacity, queue_high_water=self.high_water,
                     state_backlog_ms=self.backlog_ms, max_observed_ms=self.max_observed_ms,
                     output_handoff=out)
        s.update(processing_ms=self.processing.state(), queue_wait_ms=self.queue_wait.state(),
                 start_age_ms=self.start_age.state(), finish_age_ms=self.finish_age.state(),
                 delivery_age_ms=self.delivery_age.state())
        return s

    def start(self):
        if self.thread is not None:
            raise RuntimeError('DSP worker already started')
        self.outbox = LoopMailbox(asyncio.get_running_loop(), self.capture.profile.queue_blocks, self.deliver)
        self.thread = Thread(target=self.run, name='ssb-audio-dsp', daemon=True)
        self.thread.start()

    def submit(self, packet, at):
        with self.cv:
            if self.error or self.stopping:
                return False
            if len(self.queue) >= self.capacity:
                self.queue.popleft()
                self.input_evicted += 1
            self.queue.append((packet, at, time.monotonic_ns()))
            self.high_water = max(self.high_water, len(self.queue))
            self.cv.notify()
            return True

    def run(self):
        c = self.capture
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.stopping or self.queue)
                if self.stopping:
                    return
                packet, at, submitted = self.queue.popleft()
            start = time.monotonic_ns()
            age = (start-at)/1e6
            self.queue_wait.observe((start-submitted)/1e6)
            self.start_age.observe(age)
            if age > self.backlog_ms:
                with self.cv:
                    self.input_expired += 1
                continue
            try:
                cooked = c.process_packet(packet)
            except Exception as exc:
                elapsed = (time.monotonic_ns()-start)/1e6
                self.processing.observe(elapsed)
                with self.cv:
                    self.max_observed_ms = max(self.max_observed_ms, elapsed)
                    self.error = str(exc)
                    self.input_evicted += len(self.queue)
                    self.queue.clear()
                return
            end = time.monotonic_ns()
            elapsed = (end-start)/1e6
            self.processing.observe(elapsed)
            finish_age = (end-at)/1e6
            self.finish_age.observe(finish_age)
            with self.cv:
                self.state_processed += 1
                self.max_observed_ms = max(self.max_observed_ms, elapsed)
                if finish_age > c.profile.max_queue_ms:
                    # Preserve recurrent state; do not replay stale output.
                    self.state_only += 1
                    self.delivery_expired += 1
                    continue
            self.outbox.offer((cooked, at))

    def deliver(self, packet, at):
        c = self.capture
        if not c.running:
            return
        age = (time.monotonic_ns()-at)/1e6
        self.delivery_age.observe(age)
        if age > c.profile.max_queue_ms:
            with self.cv:
                self.delivery_expired += 1
            return
        c._fanout(c.listen_clients, packet, at)
        with self.cv:
            self.completed += 1

    async def stop(self):
        if self.thread is not None:
            with self.cv:
                self.stopping = True
                self.queue.clear()
                self.cv.notify_all()
            # Do not close the receiver until its sole processing owner exits.
            await asyncio.to_thread(self.thread.join)
            self.thread = None
        if self.outbox:
            self.outbox.close()
