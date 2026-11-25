"""Explicit hardware selection; bounded raw and processed PCM fan-out."""
import asyncio
import itertools
import time
from dataclasses import asdict
from .profiles import RATE, HEADER, FLAG_OVERFLOW, FLAG_DISCONTINUITY
from .continuity import LoopMailbox
from .metrics import LatencyWindow, SignalLevelWindow

class Capture:
    def __init__(self, profile, receiver=None):
        self.profile = profile
        self.receiver = receiver
        self.sideband = None
        self.digital_decoder = None
        self.worker = None
        self.display = None
        self.display_generation = None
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
        self.raw_handoff = None
        self.running = False
        self.raw_handoff_age = LatencyWindow()
        self.loop_lag = LatencyWindow()
        self.loop_lag_max_ms = 0.
        self.receiver_resets = self.input_gap_resets = self.overflow_resets = 0
        self.input_missing_packets = 0
        self.raw_delivery_expired = 0
        self.client_evictions = {'raw': 0, 'processed': 0}
        self.client_expired = {'raw': 0, 'processed': 0}
        self.send_timeouts = {'raw': 0, 'processed': 0}
        self.send_time = {kind: LatencyWindow() for kind in ('raw', 'processed')}
        self.input_rms_dbfs = SignalLevelWindow()
        self.input_peak_dbfs = SignalLevelWindow()
        # These describe the USB/CoreAudio ADC samples before IF demodulation.
        self.capture_rms_dbfs = SignalLevelWindow()
        self.capture_peak_dbfs = SignalLevelWindow()

    def subscribe(self, processed=False):
        q = asyncio.Queue(maxsize=self.profile.queue_blocks)
        (self.listen_clients if processed else self.clients).add(q)
        return q

    def unsubscribe(self, q):
        self.clients.discard(q)
        self.listen_clients.discard(q)

    def ingest(self, packet, callback_ns):
        """Hardware callback: submit stateful input before the event-loop hop."""
        if not self.running:
            return
        if self.worker is not None:
            self.worker.submit(packet, callback_ns)
        self.raw_handoff.offer((packet, callback_ns))

    def publish(self, packet, callback_ns):
        """Loop-side entry point for manual/test producers (not hardware)."""
        if not self.running:
            return
        if self.worker is not None:
            self.worker.submit(packet, callback_ns)
        self.publish_raw(packet, callback_ns)

    def publish_raw(self, packet, callback_ns):
        if not self.running:
            return
        age = (time.monotonic_ns() - callback_ns) / 1e6
        self.raw_handoff_age.observe(age)
        if age > self.profile.max_queue_ms:
            self.expired += 1
            self.raw_delivery_expired += 1
            return
        self.published += 1
        self._fanout(self.clients, packet, callback_ns)
        if self.receiver is not None and self.worker is None:
            self._fanout(self.listen_clients, self.process_packet(packet), callback_ns)

    def process_packet(self, packet):
        import numpy as np
        seq, adc, callback_ns, flags = HEADER.unpack_from(packet)
        side_changed = self.sideband.apply(self.receiver.receiver) if self.sideband else False
        gap = self.last_sequence is not None and seq != self.last_sequence+1
        if flags & FLAG_OVERFLOW or gap or side_changed:
            self.receiver.reset()
            self.receiver_resets += 1
            self.overflow_resets += bool(flags & FLAG_OVERFLOW)
            self.input_gap_resets += bool(gap)
            if gap:
                self.input_missing_packets += max(0, seq-self.last_sequence-1)
        self.last_sequence = seq
        samples = np.frombuffer(packet, dtype="<f4", offset=HEADER.size)
        capture_rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64)))) if len(samples) else 0.0
        capture_peak = float(np.max(np.abs(samples))) if len(samples) else 0.0
        self.capture_rms_dbfs.observe(20.0 * np.log10(max(capture_rms, 1e-7)))
        self.capture_peak_dbfs.observe(20.0 * np.log10(max(capture_peak, 1e-7)))
        if (hasattr(self.receiver, "receiver")
                and hasattr(self.receiver, "process_demodulated")):
            demodulated = self.receiver.receiver.process(samples)
            af = self.receiver.process_demodulated(demodulated)
        else:
            demodulated = self.receiver.process(samples)
            af = demodulated
        rms = float(np.sqrt(np.mean(np.square(demodulated, dtype=np.float64)))) if len(demodulated) else 0.0
        peak = float(np.max(np.abs(demodulated))) if len(demodulated) else 0.0
        self.input_rms_dbfs.observe(20.0 * np.log10(max(rms, 1e-7)))
        self.input_peak_dbfs.observe(20.0 * np.log10(max(peak, 1e-7)))
        if self.display is not None:self.display.submit(demodulated, af)
        generation=getattr(self.receiver,'render_generation',None)
        changed=self.display_generation is not None and generation!=self.display_generation
        self.display_generation=generation
        decoder = self.digital_decoder
        if decoder is not None and decoder.status == "running":
            try:
                # Thin digital mode applies the user-selected receiver bandpass
                # and optional front-end notches, never speech suppression.
                digital_path=getattr(self.receiver,'current',{}).get('signal_mode')=='digital'
                decoder.feed(af if digital_path else demodulated)
            except RuntimeError:
                # Decoder start/stop is independent of the audio deadline.
                pass
        header = HEADER.pack(seq, adc, callback_ns, flags | FLAG_DISCONTINUITY) if side_changed or changed else packet[:HEADER.size]
        return header+af.tobytes()

    def _fanout(self, clients, packet, callback_ns):
        kind = 'processed' if clients is self.listen_clients else 'raw'
        for q in clients:
            if q.full():
                q.get_nowait()
                self.evictions += 1
                self.client_evictions[kind] += 1
            q.put_nowait((packet, callback_ns))

    def start(self, device):
        import sounddevice as sd
        self.loop = asyncio.get_running_loop()
        self.raw_handoff = LoopMailbox(self.loop, self.profile.queue_blocks, self.publish_raw)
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
            self.ingest(packet, now)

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
        try:
            if stream is not None:
                try:
                    stream.stop()
                finally:
                    stream.close()
        finally:
            if self.raw_handoff:
                self.raw_handoff.close()

    def state(self):
        return {"profile": asdict(self.profile), "sample_rate": RATE,
                "format": "float32-le-mono", "running": self.running,
                "reported_input_latency_ms": self.stream.latency * 1000 if self.stream else None,
                "clients": len(self.clients), "listen_clients": len(self.listen_clients),
                "dsp_worker": self.worker.state() if self.worker else None,
                "sideband": self.sideband.state() if self.sideband else None,
                "receiver": self.receiver.mode if self.receiver else None, "overflows": self.overflows,
                "evictions": self.evictions, "expired": self.expired, "published": self.published,
                "raw_handoff": self.raw_handoff.state() if self.raw_handoff else None,
                "raw_handoff_age_ms": self.raw_handoff_age.state(),
                "event_loop_lag_ms": self.loop_lag.state(), "event_loop_max_lag_ms": self.loop_lag_max_ms,
                "input_rms_dbfs": self.input_rms_dbfs.state(),
                "input_peak_dbfs": self.input_peak_dbfs.state(),
                "capture_rms_dbfs": self.capture_rms_dbfs.state(),
                "capture_peak_dbfs": self.capture_peak_dbfs.state(),
                "raw_delivery_expired": self.raw_delivery_expired,
                "client_evictions": dict(self.client_evictions), "client_expired": dict(self.client_expired),
                "send_timeouts": dict(self.send_timeouts),
                "send_ms": {kind: window.state() for kind, window in self.send_time.items()},
                "receiver_resets": self.receiver_resets, "input_gap_resets": self.input_gap_resets,
                "overflow_resets": self.overflow_resets, "input_missing_packets": self.input_missing_packets}
