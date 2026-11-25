"""Bounded thread-to-event-loop handoff, with at most one pending wakeup."""
from collections import deque
from threading import Lock


class LoopMailbox:
    def __init__(self, loop, capacity, deliver):
        if capacity < 1:
            raise ValueError('Mailbox capacity must be positive')
        self.loop, self.capacity, self.deliver = loop, capacity, deliver
        self.lock = Lock()
        self.queue = deque()
        self.scheduled = self.closed = False
        self.evicted = self.high_water = self.wakeups = 0

    def offer(self, item):
        with self.lock:
            if self.closed:
                return False
            if len(self.queue) >= self.capacity:
                self.queue.popleft()
                self.evicted += 1
            self.queue.append(item)
            self.high_water = max(self.high_water, len(self.queue))
            if self.scheduled:
                return True
            self.scheduled = True
            self.wakeups += 1
        try:
            self.loop.call_soon_threadsafe(self.drain)
        except RuntimeError:
            self.close()
            return False
        return True

    def drain(self):
        with self.lock:
            items = list(self.queue)
            self.queue.clear()
            self.scheduled = False
            if self.closed:
                return
        for item in items:
            self.deliver(*item)

    def state(self):
        with self.lock:
            return dict(depth=len(self.queue), capacity=self.capacity,
                        high_water=self.high_water, evicted=self.evicted,
                        wakeups=self.wakeups)

    def close(self):
        with self.lock:
            self.closed = True
            self.queue.clear()
            self.scheduled = False
