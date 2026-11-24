"""Bounded serial DSP worker: raw capture/CAT never wait for inference."""
import asyncio
import time
from .profiles import HEADER, FLAG_OVERFLOW
from .metrics import LatencyWindow

class DSPWorker:
    def __init__(self, capture):
        self.capture = capture
        self.queue = asyncio.Queue(maxsize=capture.profile.queue_blocks)
        self.task = None
        self.error = None
        self.dropped = 0
        self.completed = 0
        self.processing = LatencyWindow()

    def state(self):
        return {'error': self.error, 'dropped': self.dropped,
                'completed': self.completed, 'queue_depth': self.queue.qsize(),
                'queue_capacity': self.queue.maxsize,
                'processing_ms': self.processing.state()}

    def start(self):
        self.task = asyncio.create_task(self.run())

    def submit(self, packet, at):
        if self.error: return
        if self.queue.full():
            self.queue.get_nowait(); self.dropped += 1
        self.queue.put_nowait((packet, at))

    async def run(self):
        c=self.capture
        while True:
            item=await self.queue.get()
            if item is None: return
            packet, at=item
            if (time.monotonic_ns()-at)/1e6>c.profile.max_queue_ms:
                self.dropped+=1; continue
            started = time.perf_counter()
            try:
                cooked=await asyncio.to_thread(c.process_packet,packet)
            except Exception as exc:
                self.processing.observe((time.perf_counter()-started)*1000)
                self.error=str(exc); return
            self.processing.observe((time.perf_counter()-started)*1000)
            if (time.monotonic_ns()-at)/1e6>c.profile.max_queue_ms:
                self.dropped+=1; continue
            self.completed+=1
            c._fanout(c.listen_clients,cooked,at)

    async def stop(self):
        if self.task:
            # Do not cancel an active to_thread call before closing its engine.
            if not self.task.done():
                while not self.queue.empty(): self.queue.get_nowait()
                self.queue.put_nowait(None)
                await self.task
            self.task=None
