"""Voice PTT/VOX: capture the computer microphone and send it to the radio.

The receiver capture path is separate. This service opens a full-duplex
sounddevice stream from the chosen input to the radio's USB audio output and
keys PTT through the existing CI-V/flrig client. VOX runs on the same stream:
the input envelope decides when the carrier is keyed, with a hold time so
syllable gaps do not drop the radio.
"""
from __future__ import annotations

import queue
import time
from threading import Event, RLock, Thread

import numpy as np

from ssb import config
from ssb.radio import flrig
from ssb.audio.tx_spectrum import observe_tx
from ssb.audio.pa_lifecycle import PA_LOCK, USB_CODEC, query_devices, open_stream, close_stream

SAMPLE_RATE = 48000
BLOCK = 1024
HARD_LIMIT_S = 120.0
VOX_HOLD_S = 0.45
VOX_MIN_DB = -60.0
VOX_MAX_DB = -10.0
_UNSET = object()


class VoicePTT:
    """One microphone-to-radio stream with manual PTT and VOX keying."""

    def __init__(self, ptt):
        self.ptt_client = ptt
        self.lock = RLock()
        self.ptt_lock = RLock()
        self.stream = None
        self.control = None
        self.stop_event = Event()
        self.manual = False
        self.vox = False
        self.vox_active = False
        self.keyed = False
        self.level_db = -120.0
        self.threshold = self._clamp_threshold(config.setting('voice_vox_threshold', -38.0))
        self.error = ''
        self.overflow_count = 0
        self._idle_token = 0
        self._vox_last = 0.0
        self._keyed_at = 0.0
        self.input_device = self._saved_input()
        self.output_device = self._radio_output()
        self.input_name = ''
        self.output_name = ''
        # Remote-browser microphone path: the same radio output, fed with
        # float32 PCM posted by the remote page. Never open on the host mic.
        self.remote_stream = None
        self.remote_queue = queue.Queue(maxsize=64)
        self.remote_keyed = False
        self.remote_fed = 0
        self.remote_underflows = 0
        self._remote_block = 2048
        self._remote_rest = np.zeros(0, dtype=np.float32)
        self._remote_at = 0
        self._remote_stop = Event()
        self._resolve_names()
        if self.input_device is not None and self.input_name and not config.setting('voice_input_name'):
            config.save_settings({'voice_input_device': self.input_device,
                                  'voice_input_name': self.input_name})

    @staticmethod
    def _clamp_threshold(value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = -38.0
        return max(VOX_MIN_DB, min(VOX_MAX_DB, value))

    @staticmethod
    def _devices():
        import sounddevice as sd
        return list(enumerate(query_devices()))

    def _default_input(self):
        import sounddevice as sd
        devices = self._devices()
        try:
            default = int(sd.default.device[0])
        except Exception:
            default = None
        if default is not None and any(i == default and d['max_input_channels'] > 0 for i, d in devices):
            return default
        for i, d in devices:
            if d['max_input_channels'] > 0:
                return i
        return None

    def _saved_input(self):
        devices = self._devices()
        saved_name = config.setting('voice_input_name', None)
        if saved_name:
            for i, d in devices:
                if d['max_input_channels'] > 0 and d['name'] == saved_name:
                    return i
        return self._default_input()

    def _radio_output(self):
        import sounddevice as sd
        devices = self._devices()
        for i, d in devices:
            if d['max_output_channels'] > 0 and USB_CODEC.search(d['name']):
                return i
        try:
            default = int(sd.default.device[1])
        except Exception:
            default = None
        if default is not None and any(i == default and d['max_output_channels'] > 0 for i, d in devices):
            return default
        for i, d in devices:
            if d['max_output_channels'] > 0:
                return i
        return None

    def refresh(self):
        """Look up the saved devices again after their numbers may have changed."""
        with self.lock:
            if self.stream is None and self.remote_stream is None:
                self.input_device = self._saved_input()
                self.output_device = self._radio_output()
                self._resolve_names()

    def _resolve_names(self):
        import sounddevice as sd
        try:
            if self.input_device is not None:
                self.input_name = str(query_devices(self.input_device)['name'])
            if self.output_device is not None:
                self.output_name = str(query_devices(self.output_device)['name'])
        except Exception:
            pass

    def devices(self):
        inputs = []
        for i, d in self._devices():
            if d['max_input_channels'] > 0:
                inputs.append({'id': i, 'name': str(d['name']),
                               'rate': int(round(d['default_samplerate']))})
        return {'inputs': inputs, 'input': self.input_device,
                'output': self.output_device, 'input_name': self.input_name,
                'output_name': self.output_name}

    def configure(self, input_device=_UNSET, vox_threshold=None):
        changed = False
        if input_device is not _UNSET:
            try:
                value = None if input_device in (None, '', 'default', 'null') else int(input_device)
            except (TypeError, ValueError):
                raise ValueError('Invalid input device')
            if value is None:
                value = self._default_input()
            name = next((d['name'] for i, d in self._devices()
                         if i == value and d['max_input_channels'] > 0), None)
            if value != self.input_device:
                self.input_device = value
                changed = True
            config.save_settings({'voice_input_device': value, 'voice_input_name': name})
        if vox_threshold is not None:
            value = self._clamp_threshold(vox_threshold)
            if value != self.threshold:
                self.threshold = value
            config.save_settings({'voice_vox_threshold': value})
        if changed:
            self._close_stream()
            self.input_device = self._saved_input()
            self._resolve_names()
        return self.status()

    def _ensure_stream(self):
        import sounddevice as sd
        # Hold PA_LOCK so that a device number stays valid until it is opened.
        with self.lock, PA_LOCK:
            if self.stream is not None:
                return
            self.input_device = self._saved_input()
            self.output_device = self._radio_output()
            if self.input_device is None:
                raise RuntimeError('No microphone input device is available')
            if self.output_device is None:
                raise RuntimeError('No radio audio output device is available')
            self._resolve_names()

            def callback(indata, outdata, frames, time_info, status):
                x = indata[:, 0] if indata.ndim > 1 else indata
                level = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
                self.level_db = 20.0 * np.log10(max(level, 1e-7))
                now = time.monotonic()
                if self.vox:
                    if self.level_db >= self.threshold:
                        self._vox_last = now
                        self.vox_active = True
                    elif self.vox_active and now - self._vox_last > VOX_HOLD_S:
                        self.vox_active = False
                else:
                    self.vox_active = False
                if self.keyed:
                    if outdata.ndim > 1:
                        outdata[:, 0] = x
                    else:
                        outdata[:] = x
                    observe_tx(outdata, 'Voice TX')
                else:
                    outdata.fill(0)
                if status:
                    text = str(status)
                    # PortAudio input overflow is a scheduling warning, not a
                    # reason to report the transmitter as failed. The stream is
                    # closed as soon as PTT/VOX goes idle.
                    if 'overflow' in text.lower():
                        self.overflow_count += 1
                    else:
                        self.error = text

            stream = open_stream(sd.Stream, device=(self.input_device, self.output_device),
                               channels=1, samplerate=SAMPLE_RATE,
                               dtype='float32', blocksize=2048,
                               latency='high', callback=callback)
            self.stream = stream
            self.error = ''
            self.stop_event.clear()
            self.control = Thread(target=self._control_loop, daemon=True)
            self.control.start()

    def _control_loop(self):
        while not self.stop_event.is_set():
            target = bool(self.manual or (self.vox and self.vox_active))
            if target != self.keyed:
                ok = self.ptt_client.key(target)
                if target and not ok:
                    self.error = 'PTT failed: ' + (self.ptt_client.last_error or 'flrig not reachable')
                    self.manual = False
                    self.vox_active = False
                    target = False
                self.keyed = target
                if target:
                    self._keyed_at = time.monotonic()
            if self.keyed and time.monotonic() - self._keyed_at > HARD_LIMIT_S:
                self.error = 'TX stopped: 120 s limit'
                self.manual = False
                self.vox = False
                self.vox_active = False
            time.sleep(0.01)

    def ptt(self, on):
        on = bool(on)
        # Serialize on/off: opening the stream can take a moment, and a fast
        # release must not be overwritten by the earlier press completing.
        with self.ptt_lock:
            if on:
                # One transmitter, one audio source: a local PTT replaces a
                # remote stream instead of mixing two microphones onto the air.
                self._close_remote()
                self._ensure_stream()
                self.error = ''
                self.manual = True
            else:
                self.manual = False
        if not on:
            self._schedule_idle_close()
        return self.status()

    def _schedule_idle_close(self):
        self._idle_token += 1
        token = self._idle_token

        def close_if_idle():
            time.sleep(0.6)
            if token != self._idle_token or self.manual or self.vox:
                return
            self._close_stream()

        Thread(target=close_if_idle, daemon=True).start()

    def set_vox(self, on):
        on = bool(on)
        if on:
            self._close_remote()
            self._ensure_stream()
            self.error = ''
            self.vox = True
        else:
            self.vox = False
            self.vox_active = False
            self._schedule_idle_close()
        return self.status()

    def _close_stream(self):
        self._idle_token += 1
        with self.lock:
            stream, self.stream = self.stream, None
            self.manual = False
            self.vox = False
            self.vox_active = False
            self.keyed = False
        self.stop_event.set()
        try:
            self.ptt_client.key(False)
        except Exception:
            pass
        if stream is not None:
            try:
                close_stream(stream)
            except Exception:
                pass
        control, self.control = self.control, None
        if control is not None and control.is_alive():
            control.join(timeout=0.5)
        # Close the race where the control thread was keying while stop started.
        try:
            self.ptt_client.key(False)
        except Exception:
            pass

    # ---- remote microphone ---------------------------------------------
    # A remote browser has no access to the host's audio devices, and the host
    # microphone may be a headset the operator is not wearing. The remote page
    # therefore captures its own microphone and posts float32 PCM here; the
    # same radio output and the same PTT client are used either way.
    def _remote_drain(self):
        while True:
            try:
                self.remote_queue.get_nowait()
            except queue.Empty:
                return

    def _remote_callback(self, outdata, frames, time_info, status):
        """Play queued remote PCM; send silence, never a stale block, when late."""
        out = outdata[:, 0] if outdata.ndim > 1 else outdata
        out.fill(0)
        filled = 0
        while filled < frames:
            if self._remote_at >= len(self._remote_rest):
                try:
                    self._remote_rest = self.remote_queue.get_nowait()
                except queue.Empty:
                    self.remote_underflows += 1
                    break
                self._remote_at = 0
            take = min(frames - filled, len(self._remote_rest) - self._remote_at)
            if take <= 0:
                break
            out[filled:filled + take] = self._remote_rest[self._remote_at:self._remote_at + take]
            filled += take
            self._remote_at += take
        if self.remote_keyed:
            observe_tx(out, 'Remote voice TX')
        if status and 'underflow' not in str(status).lower():
            self.error = str(status)

    def remote_start(self):
        """Key the radio and play the remote browser's microphone stream."""
        import sounddevice as sd
        with self.lock:
            if self.remote_stream is not None:
                return self.status()
            # Host capture and remote PCM share one radio output: never both.
            self._close_stream()
            with PA_LOCK:  # keep the device number valid until it is opened
                self.output_device = self._radio_output()
                if self.output_device is None:
                    raise RuntimeError('No radio audio output device is available')
                self._resolve_names()
                self._remote_drain()
                self._remote_rest = np.zeros(0, dtype=np.float32)
                self._remote_at = 0
                self.error = ''
                stream = open_stream(sd.OutputStream, device=self.output_device, channels=1,
                                         samplerate=SAMPLE_RATE, dtype='float32',
                                         blocksize=self._remote_block, latency='high',
                                         callback=self._remote_callback)
                self.remote_stream = stream
            self.remote_keyed = False
            self.remote_fed = 0
            self._remote_stop.clear()
            if not self.ptt_client.key(True):
                self.error = 'PTT failed: ' + (self.ptt_client.last_error or 'flrig not reachable')
                self._close_remote()
                raise RuntimeError(self.error)
            self.remote_keyed = True
            self._keyed_at = time.monotonic()
            self.remote_underflows = 0
            Thread(target=self._remote_watch, daemon=True).start()
        return self.status()

    def _remote_watch(self):
        """Hard 120 s limit, the same rule as the local PTT path."""
        started = time.monotonic()
        while not self._remote_stop.wait(0.5):
            if self.remote_stream is None:
                return
            if time.monotonic() - started > HARD_LIMIT_S:
                self.error = 'TX stopped: 120 s limit'
                self.remote_stop()
                return

    def remote_feed(self, raw):
        """Queue little-endian float32 mono PCM at 48 kHz from the remote page."""
        if len(raw) % 4:
            raise ValueError('Remote audio must be 32-bit float mono')
        if self.remote_stream is None:
            return 0
        incoming = np.frombuffer(raw, dtype='<f4')
        if not incoming.size:
            return 0
        level = float(np.sqrt(np.mean(incoming * incoming)))
        self.level_db = float(20.0 * np.log10(max(level, 1e-7)))
        queued = 0
        for start in range(0, incoming.size, self._remote_block):
            block = np.array(incoming[start:start + self._remote_block], dtype=np.float32)
            if block.size < self._remote_block:
                block = np.concatenate((block, np.zeros(self._remote_block - block.size,
                                                        dtype=np.float32)))
            while True:
                try:
                    self.remote_queue.put_nowait(block)
                    break
                except queue.Full:
                    # Drop the oldest audio: a stale block is worse than a gap.
                    try:
                        self.remote_queue.get_nowait()
                    except queue.Empty:
                        break
            queued += block.size
        self.remote_fed += queued
        return queued

    def remote_stop(self):
        self._close_remote()
        return self.status()

    def _close_remote(self):
        self._remote_stop.set()
        stream, self.remote_stream = self.remote_stream, None
        was_keyed = self.remote_keyed
        self.remote_keyed = False
        self._remote_rest = np.zeros(0, dtype=np.float32)
        self._remote_at = 0
        self._remote_drain()
        if stream is not None:
            try:
                close_stream(stream)
            except Exception:
                pass
        if was_keyed:
            try:
                self.ptt_client.key(False)
            except Exception:
                pass

    def stop(self):
        self._close_remote()
        self._close_stream()
        return self.status()

    def status(self):
        ptt_status = self.ptt_client.status()
        return {
            'available': bool(ptt_status.get('available')),
            'ptt': bool(self.keyed or self.remote_keyed),
            'remote_keyed': bool(self.remote_keyed),
            'remote_underflows': int(self.remote_underflows),
            'manual': bool(self.manual),
            'vox': bool(self.vox),
            'vox_active': bool(self.vox_active),
            'vox_threshold': round(self.threshold, 1),
            'level_db': round(float(self.level_db), 1),
            'input': self.input_device,
            'input_name': self.input_name,
            'output': self.output_device,
            'output_name': self.output_name,
            'error': self.error,
            'overflow_count': self.overflow_count,
        }


VOICE = VoicePTT(flrig.FLRIG)
