"""Pre-survey receive capture path, with guarded close and shared recording."""
from __future__ import annotations
import logging
import queue
import time
from threading import RLock
import numpy as np
from ssb.audio.pa_lifecycle import PA_LOCK, open_streams, query_devices, refresh_devices, same_name


LOG = logging.getLogger('ssb.audio.native')


class Subscriber(queue.Queue):
    def __init__(self, maxsize):
        super().__init__(maxsize=maxsize)
        self.dropped_frames = 0
        self.ended = False


class AudioFeed:
    BLOCK = 1024
    STALL_SECONDS = 2.0

    def __init__(self):
        self.lock = RLock()  # callback and snapshots only; never held during native stop/open
        self.start_lock = RLock()  # serialize input transitions
        self.stream = None
        self.device = None
        self.rate = 48000
        self.name = ''
        self.peak = self.rms = 0.0
        self.dropped = 0
        self.frames = 0
        self.last_sample_at = None
        self.opened_at = None
        self.generation = 0
        self.finished_generation = None
        self.reported_finished_generation = None
        self.subscribers = {}
        self.next_id = 0
        self.error = ''
        self.recording_sid = None

    def _healthy_locked(self):
        stamp = self.last_sample_at if self.last_sample_at is not None else self.opened_at
        return self.stream is not None and stamp is not None and time.monotonic() - stamp <= self.STALL_SECONDS

    @property
    def running(self):
        with self.lock:
            return self._healthy_locked()

    def state(self):
        with self.lock:
            running = self._healthy_locked()
            if self.finished_generation == self.generation and self.reported_finished_generation != self.generation:
                self.reported_finished_generation = self.generation
                LOG.warning('input finished generation=%s frames=%s warning=%r', self.generation, self.frames, self.error)
            return {'running': running, 'device': self.device, 'name': self.name,
                    'rate': self.rate, 'peak': round(self.peak, 4), 'rms': round(self.rms, 5),
                    'dropped': self.dropped, 'clients': len(self.subscribers),
                    'frames': self.frames, 'stream_open': self.stream is not None,
                    'sample_age_s': None if self.last_sample_at is None else round(time.monotonic()-self.last_sample_at, 3),
                    'warning': self.error or ('USB audio stream stalled' if self.stream is not None and not running else '')}

    def devices(self):
        from ssb.audio.recorder import Recorder
        return Recorder.devices(force=True)

    def _close_stream(self):
        # Caller holds start_lock. The callback can run while abort()/close() wait.
        with self.lock:
            stream, self.stream = self.stream, None
            self.generation += 1
            self.opened_at = self.last_sample_at = None
            for q in self.subscribers.values():
                q.ended = True
            self.subscribers.clear()
        if stream is not None:
            LOG.warning('input close begin generation=%s frames=%s warning=%r', self.generation, self.frames, self.error)
            # The pre-survey receive stream used a normal stop, not abort.
            # Never hold the callback lock while PortAudio waits for it.
            with PA_LOCK:
                try:
                    stream.stop()
                except Exception:
                    LOG.warning('input stop failed during cleanup', exc_info=True)
                finally:
                    try:
                        stream.close()
                    except Exception:
                        if not stream.closed:
                            raise
                        LOG.warning('input close reported an error after closing', exc_info=True)
            LOG.warning('input close end generation=%s', self.generation)

    def _resolve_device(self, sd, devices, device, name):
        ids = [d['id'] for d in devices]
        device = None if device in (None, '') else int(device)
        if name:
            # Browsers trim names, but macOS reports e.g. 'USB Audio CODEC ' with
            # a trailing space. Never replace a named input with another one.
            matches = [d['id'] for d in devices if same_name(d['name'], name)]
            if not matches:
                raise RuntimeError('The selected audio input is unavailable: ' + name)
            if device not in matches:
                device = matches[0]
        if device not in ids:
            try:
                device = int(sd.default.device[0])
            except Exception:
                device = None
            if device not in ids:
                device = ids[0]
        return device

    def start(self, device=None, name=None, strict_name=False):
        import sounddevice as sd
        with self.start_lock:
            devices = self.devices()
            if not devices:
                raise RuntimeError('No audio input devices are available on this computer')
            if strict_name and (not name or not any(same_name(d['name'], name) for d in devices)):
                raise RuntimeError('The previous audio input is unavailable')
            resolved = self._resolve_device(sd, devices, device, name)
            with self.lock:
                if self._healthy_locked() and self.device == resolved:
                    return self.state()
                if self.recording_sid is not None:
                    raise RuntimeError('Stop recording before changing or reopening the input device')
            self._close_stream()
            info = query_devices(resolved, 'input')
            with self.lock:
                self.generation += 1
                generation = self.generation
                self.device, self.name = int(resolved), str(info['name'])
                self.peak = self.rms = 0.0
                self.dropped = self.frames = 0
                self.error = ''
                self.opened_at = time.monotonic()

            def callback(indata, frames, time_info, status):
                # Restore the pre-survey receive callback: calculate signal
                # levels and immutable PCM, snapshot subscribers briefly, then
                # deliver PCM without holding the capture-state lock.
                block = np.ascontiguousarray(indata[:, 0] if indata.ndim > 1 else indata,
                                             dtype=np.float32)
                level = float(np.max(np.abs(block))) if block.size else 0.0
                rms = float(np.sqrt(np.mean(block * block))) if block.size else 0.0
                payload = block.tobytes()
                with self.lock:
                    if generation != self.generation:
                        return
                    self.last_sample_at = time.monotonic()
                    self.frames += int(block.size)
                    self.peak = max(self.peak * .9, level)
                    self.rms = rms
                    if status:
                        self.error = str(status)
                    queues = list(self.subscribers.values())
                for q in queues:
                    if q.ended:
                        continue
                    if status and getattr(status, 'input_overflow', False):
                        q.dropped_frames += int(block.size)
                    try:
                        q.put_nowait(payload)
                    except queue.Full:
                        try:
                            stale = q.get_nowait()
                            lost = len(stale) // 4
                            q.dropped_frames += lost
                            self.dropped += lost
                            q.put_nowait(payload)
                        except (queue.Empty, queue.Full):
                            q.dropped_frames += int(block.size)
                            self.dropped += int(block.size)
            def finished():
                # Native callback: record a flag only, no logging or device calls.
                self.finished_generation = generation

            LOG.warning('input open begin generation=%s device=%s name=%r rate=48000 block=%s', generation, resolved, self.name, self.BLOCK)
            try:
                # Historical native input construction/start, retaining only
                # serialization with other native control operations.
                with PA_LOCK:
                    stream = sd.InputStream(device=resolved, channels=1,
                                            samplerate=48000, blocksize=self.BLOCK,
                                            dtype='float32', callback=callback, finished_callback=finished)
                    try:
                        stream.start()
                    except BaseException:
                        stream.close()
                        raise
            except Exception as exc:
                LOG.exception('input open failed generation=%s', generation)
                with self.lock:
                    self.opened_at = self.last_sample_at = None
                    self.error = str(exc)
                raise RuntimeError('Unable to open USB audio; restart Speech Lab if the device was reconnected: '+str(exc)) from exc
            with self.lock:
                self.stream = stream
            LOG.warning('input open end generation=%s', generation)
            return self.state()

    def reset(self):
        """Close the input, look for connected devices again, and reopen it by name."""
        from ssb.audio.recorder import Recorder
        with self.start_lock:
            with self.lock:
                if self.recording_sid is not None:
                    raise RuntimeError('Stop recording before rescanning audio')
                device, name, was_open = self.device, self.name, self.stream is not None
                current = self.stream
            if any(stream is not current for stream in open_streams()):
                raise RuntimeError('Audio is in use. Stop transmitting and digital decoding, then rescan.')
            self._close_stream()
            refresh_devices()
            Recorder._devices_cache = {'at': 0.0, 'list': None}
            if was_open:
                return self.start(device, name or None)
            return self.state()

    def stop(self, force=False):
        with self.start_lock:
            with self.lock:
                if self.recording_sid is not None and not force:
                    # A browser stopping playback must not cut off the raw recorder.
                    return self.state()
            self._close_stream()
            return self.state()

    def subscribe(self, maxsize=6):
        q = Subscriber(maxsize)
        with self.lock:
            if not self._healthy_locked():
                raise RuntimeError('USB capture is not delivering audio')
            self.next_id += 1
            self.subscribers[self.next_id] = q
            return self.next_id, q

    def unsubscribe(self, sid):
        with self.lock:
            q = self.subscribers.pop(sid, None)
            if q is not None:
                q.ended = True

    def start_recording(self, device):
        # Device and subscription are acquired as one transaction.
        with self.start_lock:
            with self.lock:
                if self.recording_sid is not None:
                    raise RuntimeError('Recording is already active')
                if self._healthy_locked() and self.device != int(device):
                    raise RuntimeError('Select the live input device for recording, or stop live listening first')
                was_open = self._healthy_locked()
            if not was_open:
                devices = self.devices()
                if not any(d['id'] == int(device) for d in devices):
                    raise ValueError('Selected recording device is unavailable')
                self.start(device)
            sid, q = self.subscribe(maxsize=256)
            with self.lock:
                self.recording_sid = sid
            return sid, q, not was_open

    def finish_recording(self, sid, owned):
        with self.start_lock:
            self.unsubscribe(sid)
            with self.lock:
                if self.recording_sid == sid:
                    self.recording_sid = None
                others = bool(self.subscribers)
            if owned and not others:
                self.stop()


AUDIO = AudioFeed()
