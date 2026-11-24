"""Bounded serial DSP worker: raw capture/CAT never wait for inference."""
import asyncio
import time
from .profiles import HEADER, FLAG_OVERFLOW

class DSPWorker:
    def __init__(self, capture):
        self.capture = capture
        self.queue = asyncio.Queue(maxsize=capture.profile.queue_blocks)
        self.task = None
        self.error = None
        self.dropped = 0
        self.completed = 0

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
            try:
                cooked=await asyncio.to_thread(c.process_packet,packet)
            except Exception as exc:
                self.error=str(exc); return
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
