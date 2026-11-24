"""Explicit hardware selection; bounded, per-subscriber raw PCM fan-out."""
import asyncio
import itertools
import time
from dataclasses import asdict
from .profiles import RATE, HEADER, FLAG_OVERFLOW

class Capture:
    def __init__(self, profile):
        self.profile = profile
        self.clients = set()
        self.sequence = itertools.count()
        self.overflows = 0
        self.evictions = 0
        self.expired = 0
        self.published = 0
        self.stream = None
        self.loop = None
        self.running = False

    def subscribe(self):
        q = asyncio.Queue(maxsize=self.profile.queue_blocks)
        self.clients.add(q)
        return q

    def unsubscribe(self, q):
        self.clients.discard(q)

    def publish(self, packet, callback_ns):
        if not self.running:
            return
        if (time.monotonic_ns() - callback_ns) / 1e6 > self.profile.max_queue_ms:
            self.expired += 1
            return
        self.published += 1
        for q in self.clients:
            if q.full():
                q.get_nowait()
                self.evictions += 1
            q.put_nowait((packet, callback_ns))

    def start(self, device):
        import sounddevice as sd
        self.loop = asyncio.get_running_loop()
        self.running = True

        def callback(indata, frames, timing, status):
            now = time.monotonic_ns()
            seq = next(self.sequence)
            flags = FLAG_OVERFLOW if status.input_overflow else 0
            self.overflows += bool(flags)
            # PortAudio's timestamps share its own clock; map only their
            # difference to monotonic. Zero means no usable ADC estimate.
            age = timing.currentTime - timing.inputBufferAdcTime
            adc = now - int(age * 1e9) if timing.inputBufferAdcTime > 0 and 0 <= age <= 2 else 0
            packet = HEADER.pack(seq, adc, now, flags) + indata[:, 0].astype("<f4", copy=True).tobytes()
            try:
                self.loop.call_soon_threadsafe(self.publish, packet, now)
            except RuntimeError:
                pass

        try:
            sd.check_input_settings(device=device, channels=1, samplerate=RATE, dtype="float32")
            self.stream = sd.InputStream(device=device, channels=1, samplerate=RATE,
                blocksize=self.profile.block, dtype="float32", latency="low", callback=callback)
            self.stream.start()
        except BaseException:
            self.stop()
            raise

    def stop(self):
        self.running = False
        stream, self.stream = self.stream, None
        if stream is not None:
            try:
                stream.stop()
            finally:
                stream.close()

    def state(self):
        return {"profile": asdict(self.profile), "sample_rate": RATE,
                "format": "float32-le-mono", "running": self.running,
                "reported_input_latency_ms": self.stream.latency * 1000 if self.stream else None,
                "clients": len(self.clients), "overflows": self.overflows,
                "evictions": self.evictions, "expired": self.expired, "published": self.published}
