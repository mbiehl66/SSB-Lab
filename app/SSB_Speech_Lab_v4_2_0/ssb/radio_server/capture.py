"""Explicit hardware selection; bounded, per-subscriber raw PCM fan-out."""
import asyncio
import itertools
import time
from dataclasses import asdict
from .profiles import RATE, HEADER, FLAG_OVERFLOW

class Capture:
    def __init__(self, profile, receiver=None):
        self.profile = profile
        self.receiver = receiver
        self.digital_decoder = None
        self.worker = None
        self.listen_clients = set()
        self.last_sequence = None
        self.clients = set()
        self.sequence = itertools.count()
        self.overflows = 0
        self.evictions = 0
        self.expired = 0
        self.published = 0
        self.stream = None
        self.loop = None
        self.running = False

    def subscribe(self, processed=False):
        q = asyncio.Queue(maxsize=self.profile.queue_blocks)
        (self.listen_clients if processed else self.clients).add(q)
        return q

    def unsubscribe(self, q):
        self.clients.discard(q)
        self.listen_clients.discard(q)

    def publish(self, packet, callback_ns):
        if not self.running:
            return
        if (time.monotonic_ns() - callback_ns) / 1e6 > self.profile.max_queue_ms:
            self.expired += 1
            return
        self.published += 1
        self._fanout(self.clients, packet, callback_ns)
        if self.receiver is not None:
            if self.worker is not None:
                self.worker.submit(packet, callback_ns)
            else:
                self._fanout(self.listen_clients, self.process_packet(packet), callback_ns)

    def process_packet(self, packet):
        import numpy as np
        seq, _, _, flags = HEADER.unpack_from(packet)
        if flags & FLAG_OVERFLOW or (self.last_sequence is not None and seq != self.last_sequence+1):
            self.receiver.reset()
        self.last_sequence = seq
        samples = np.frombuffer(packet, dtype="<f4", offset=HEADER.size)
        if (hasattr(self.receiver, "receiver")
                and hasattr(self.receiver, "process_demodulated")):
            demodulated = self.receiver.receiver.process(samples)
            af = self.receiver.process_demodulated(demodulated)
        else:
            demodulated = self.receiver.process(samples)
            af = demodulated
        decoder = self.digital_decoder
        if decoder is not None and decoder.status == "running":
            try:
                decoder.feed(demodulated)
            except RuntimeError:
                # Decoder start/stop is independent of the audio deadline.
                pass
        return packet[:HEADER.size]+af.tobytes()

    def _fanout(self, clients, packet, callback_ns):
        for q in clients:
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
                "clients": len(self.clients), "listen_clients": len(self.listen_clients),
                "dsp_worker": self.worker.state() if self.worker else None,
                "receiver": self.receiver.mode if self.receiver else None, "overflows": self.overflows,
                "evictions": self.evictions, "expired": self.expired, "published": self.published}
