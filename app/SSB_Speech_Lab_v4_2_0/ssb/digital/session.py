"""Digital decoding session lifecycle, audio streams and text feeds."""
from __future__ import annotations
import queue
import threading
import time
import numpy as np
from ssb.audio.pa_lifecycle import PA_LOCK
from ssb.radio.flrig import FLRIG
from ssb.radio.ic7300 import civ
from ssb.support.tools import NOT_FOUND, ensure_tool, find_tool
from .deepcw import DeepCwDecoder
from .cw_scan import preferred_input
from .fldigi import FldigiAdapter, FLDIGI
from .modes import DEEPCW_MODES, FLDIGI_MODES, FLDIGI_MODE_NAMES, MODE_LABELS
from .native_rx import NATIVE_RX_MODES, build_receiver, decode_block

class DigitalSession:
    """Live capture -> decoder -> text buffer. CW is decoded in-process."""

    def __init__(self):
        self.lock = threading.Lock()
        self.stream = None
        self.thread = None
        self.stop_evt = threading.Event()
        self.mode = 'cw'
        self.device = None
        self.sample_rate = 48000
        self.decoder = None
        self.entries = []
        self.seq = 0
        self.status = 'stopped'
        self.error = ''
        self.wpm = 0.0
        self._poll_thread = None
        self._feed_thread = None
        self._feed_q = None
        self._adapter = None
        self._multi_text = {}
        self._multi_started = set()
        self._multi_any = False
        self._feed_received = 0
        self._feed_processed = 0
        self._feed_last_at = None
        self._feed_rms_dbfs = None

    def _append_text(self, text):
        if not text:
            return
        with self.lock:
            self.seq += 1
            self.entries.append({'seq': self.seq, 'text': text})
            if len(self.entries) > 2000:
                del self.entries[:500]

    def _deepcw_channel_text(self, hz, text):
        if not text.strip():
            return
        self._multi_any = True
        key = next((k for k in self._multi_text if abs(k - hz) <= 30), hz)
        self._multi_text[key] = (self._multi_text.get(key, '') + text)[-4000:]
        if key not in self._multi_started:
            self._multi_started.add(key)
            chunk = f"\n[{key} Hz] {text.strip()}"
        else:
            chunk = text
        self._append_text(chunk)

    def _deepcw_decoder(self, mode, tone_hz, wpm, lo=None, hi=None):
        multi = mode == 'cw_deepcw_multi'
        return DeepCwDecoder(
            mode='multi' if multi else 'single',
            tone_hz=tone_hz, wpm=wpm, input_rate=self.sample_rate,
            lo_hz=lo if lo else 100.0, hi_hz=hi if hi else 3000.0,
            auto_tone=not multi,
            on_text=None if multi else self._append_text,
            on_channel_text=self._deepcw_channel_text if multi else None,
            on_status=lambda message: setattr(self, 'error', message),
        )

    def _reset_deepcw_state(self, mode):
        self.mode = mode
        self.error = ''
        self.entries = []
        self.seq = 0
        self._multi_text = {}
        self._multi_started = set()
        self._multi_any = False
        self._feed_received = 0
        self._feed_processed = 0
        self._feed_last_at = time.monotonic()
        self._feed_rms_dbfs = None

    def _deepcw_queue_worker(self, decoder):
        # Track time on the AUDIO clock, not packet arrival or inference time.
        # Multi-CW carrier confirmation/hold times then remain correct even if
        # the HTTP stream arrives in bursts or the ONNX worker briefly lags.
        sample_index = 0
        try:
            while not self.stop_evt.is_set():
                try:
                    block = self._feed_q.get(timeout=0.1)
                except queue.Empty:
                    continue
                # Take everything that is waiting, up to 2 s, so that a decoder
                # that fell behind catches up instead of staying late.
                blocks, size = [block], len(block)
                while size < 2 * self.sample_rate:
                    try:
                        blocks.append(self._feed_q.get_nowait())
                    except queue.Empty:
                        break
                    size += len(blocks[-1])
                block = np.concatenate(blocks)
                sample_index += size
                decoder.feed(block, sample_index * 1000.0 / self.sample_rate)
                self._feed_processed = sample_index
            decoder.finish()
        except Exception as error:
            self.error = str(error)
        finally:
            with self.lock:
                if not self.stop_evt.is_set():
                    self.status = 'stopped'

    def _start_deepcw_live(self, device_id, mode, tone_hz, wpm, lo=None, hi=None):
        import sounddevice as sd
        self._reset_deepcw_state(mode)
        self.device = device_id
        self.decoder = self._deepcw_decoder(mode, tone_hz, wpm, lo, hi)
        self.wpm = 0.0
        sd.check_input_settings(device=self.device, channels=1,
                                samplerate=self.sample_rate, dtype='float32')
        self.stop_evt.clear()
        self.status = 'running'
        self._feed_q = queue.Queue(maxsize=256)

        def callback(indata, frames, time_info, status):
            if self.stop_evt.is_set():
                return
            try:
                self._feed_q.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass

        self._poll_thread = threading.Thread(target=self._deepcw_queue_worker,
                                             args=(self.decoder,), daemon=True)
        self._poll_thread.start()
        with PA_LOCK:
            self.stream = sd.InputStream(device=self.device, channels=1,
                                         samplerate=self.sample_rate, dtype='float32',
                                         blocksize=2048, callback=callback)
            self.stream.start()

    def _start_deepcw_file(self, path, mode, tone_hz, wpm, lo=None, hi=None):
        import soundfile as sf
        from scipy.signal import resample_poly
        self._reset_deepcw_state(mode)
        self.device = str(path)
        self.decoder = self._deepcw_decoder(mode, tone_hz, wpm, lo, hi)
        self.wpm = 0.0
        x, fs = sf.read(str(path), dtype='float32', always_2d=True)
        x = x[:, 0]
        if fs != self.sample_rate:
            x = resample_poly(x, self.sample_rate, int(fs)).astype(np.float32)
        rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if x.size else 0.0
        if rms > 1e-7:
            x = np.clip(x * (0.1 / rms), -1.0, 1.0).astype(np.float32)
        self.stop_evt.clear()
        self.status = 'running'

        def worker():
            try:
                step = self.sample_rate // 10
                for index in range(0, x.size, step):
                    if self.stop_evt.is_set():
                        break
                    self.decoder.feed(x[index:index + step],
                                      index / self.sample_rate * 1000)
                if not self.stop_evt.is_set():
                    self.decoder.finish()
                    if mode == 'cw_deepcw_multi' and not self._multi_any:
                        self._append_text('\n(no keyed CW stream found)')
            except Exception as error:
                self.error = str(error)
            finally:
                with self.lock:
                    if not self.stop_evt.is_set():
                        self.status = 'stopped'

        self._poll_thread = threading.Thread(target=worker, daemon=True)
        self._poll_thread.start()

    def _start_deepcw_stream(self, mode, tone_hz, wpm, lo=None, hi=None):
        self._reset_deepcw_state(mode)
        self.device = 'stream'
        self.decoder = self._deepcw_decoder(mode, tone_hz, wpm, lo, hi)
        self.wpm = 0.0
        self.stop_evt.clear()
        self.status = 'running'
        self._feed_q = queue.Queue(maxsize=512)
        self._feed_thread = threading.Thread(target=self._deepcw_queue_worker,
                                              args=(self.decoder,), daemon=True)
        self._feed_thread.start()

    def _native_queue_worker(self, decoder):
        try:
            while not self.stop_evt.is_set():
                try:
                    block = self._feed_q.get(timeout=0.1)
                except queue.Empty:
                    continue
                self._append_text(decode_block(decoder, block))
        except Exception as error:
            self.error = str(error)
        finally:
            with self.lock:
                if not self.stop_evt.is_set():
                    self.status = 'stopped'

    def _native_decoder(self, mode, tone_hz, reverse=False, qpsk_tracking=False,
                        auto_tune=False):
        return build_receiver(mode, tone_hz, reverse=reverse,
                              qpsk_tracking=qpsk_tracking,auto_tune=auto_tune)

    def rx_tuning(self):
        decoder = self.decoder
        if self.mode not in NATIVE_RX_MODES or decoder is None:
            return None
        try:
            return decoder.diagnostics() if hasattr(decoder,'tune_state') else {
                'tone_hz': float(getattr(decoder,'tone_hz',1000)),
                'state': 'manual', 'afc_enabled':False}
        except Exception:
            return None

    def _reset_native_state(self, mode, device, decoder):
        self._reset_deepcw_state(mode)
        self.device = device
        self.decoder = decoder
        self.wpm = 0.0
        self.stop_evt.clear()
        self.status = 'running'

    def _start_native_live(self, device_id, mode, tone_hz, reverse=False,
                           qpsk_tracking=False, auto_tune=False):
        import sounddevice as sd
        decoder = self._native_decoder(mode, tone_hz, reverse, qpsk_tracking,auto_tune)
        sd.check_input_settings(device=device_id, channels=1,
                                samplerate=self.sample_rate, dtype='float32')
        self._reset_native_state(mode, device_id, decoder)
        self._feed_q = queue.Queue(maxsize=256)
        def callback(indata, frames, time_info, status):
            if self.stop_evt.is_set():
                return
            try:
                self._feed_q.put_nowait(indata[:, 0].copy())
            except queue.Full:
                self.error = 'Native decoder input overrun; restart RX'
        self._poll_thread = threading.Thread(target=self._native_queue_worker,
                                             args=(decoder,), daemon=True)
        self._poll_thread.start()
        with PA_LOCK:
            self.stream = sd.InputStream(device=device_id, channels=1,
                                         samplerate=self.sample_rate, dtype='float32',
                                         blocksize=2048, callback=callback)
            self.stream.start()

    def _start_native_file(self, path, mode, tone_hz, reverse=False,
                           qpsk_tracking=False, auto_tune=False):
        import soundfile as sf
        from scipy.signal import resample_poly
        decoder = self._native_decoder(mode, tone_hz, reverse, qpsk_tracking,auto_tune)
        self._reset_native_state(mode, str(path), decoder)
        def worker():
            try:
                with sf.SoundFile(str(path)) as source:
                    rate = int(source.samplerate)
                    samples = source.read(dtype='float32', always_2d=True)[:, 0]
                if rate != self.sample_rate:
                    samples = resample_poly(samples, self.sample_rate, rate).astype(np.float32)
                for pos in range(0, len(samples), self.sample_rate // 2):
                    if self.stop_evt.is_set():
                        break
                    self._append_text(decode_block(decoder, samples[pos:pos+self.sample_rate//2]))
                if not self.stop_evt.is_set() and hasattr(decoder,'finish'):
                    self._append_text(decoder.finish())
            except Exception as error:
                self.error = str(error)
            finally:
                with self.lock:
                    self.status = 'stopped'
        self._poll_thread = threading.Thread(target=worker, daemon=True)
        self._poll_thread.start()

    def _start_native_stream(self, mode, tone_hz, reverse=False,
                             qpsk_tracking=False,auto_tune=False):
        decoder = self._native_decoder(mode, tone_hz, reverse, qpsk_tracking,auto_tune)
        self._reset_native_state(mode, 'stream', decoder)
        self._feed_q = queue.Queue(maxsize=512)
        self._feed_thread = threading.Thread(target=self._native_queue_worker,
                                             args=(decoder,), daemon=True)
        self._feed_thread.start()

    def _attach_fldigi(self, mode):
        """Delegate decoding to fldigi, starting it (and flrig) when needed. Lock held."""
        if find_tool('fldigi') is None:
            raise RuntimeError(f'fldigi {NOT_FOUND}')
        ensure_tool('fldigi', FLDIGI.status)
        try:
            # flrig must not take the serial port while CI-V drives the radio.
            if not civ.STARTED.is_set():
                ensure_tool('flrig', FLRIG.status, timeout=8.0)
        except Exception:
            pass
        adapter = FldigiAdapter()
        if not adapter.status().get('available'):
            raise RuntimeError('fldigi is running but its XML-RPC did not answer; enable XML-RPC in fldigi settings')
        # Observe fldigi; do not select its modem or replay old receive text.
        adapter._seen = max(0, int(adapter._client().text.get_rx_length()))
        self._adapter = adapter
        self.decoder = None
        self.stop_evt.clear()
        self.status = 'running'

        def poll():
            while not self.stop_evt.is_set():
                text = adapter.read()
                if text:
                    with self.lock:
                        self.seq += 1
                        self.entries.append({'seq': self.seq, 'text': text})
                        if len(self.entries) > 2000:
                            del self.entries[:500]
                self.stop_evt.wait(0.2)

        self._poll_thread = threading.Thread(target=poll, daemon=True)
        self._poll_thread.start()

    def start(self, device_id, mode='cw_deepcw', tone_hz=700, wpm=15, lo=None, hi=None,
              reverse=False, qpsk_tracking=False, auto_tune=False):
        if mode not in FLDIGI_MODES and device_id in (None, '', -1):
            device_id = preferred_input()
        with self.lock:
            if self._feed_thread is not None and not self._feed_thread.is_alive():
                self._feed_thread = None
            if self._poll_thread is not None and not self._poll_thread.is_alive():
                self._poll_thread = None
            if self.stream is not None or self._feed_thread is not None or self._poll_thread is not None:
                raise RuntimeError('Digital decode is already running')
            if mode in DEEPCW_MODES:
                self._start_deepcw_live(device_id, mode, tone_hz, wpm, lo, hi)
                return
            if mode in NATIVE_RX_MODES:
                self._start_native_live(device_id, mode, tone_hz, reverse, qpsk_tracking,
                                        auto_tune)
                return
            self.mode = mode
            self.device = device_id
            self.error = ''
            self.entries = []
            self.seq = 0
            if mode in FLDIGI_MODES:
                self._attach_fldigi(mode)
                return
            if mode == 'js8call':
                raise RuntimeError('JS8Call integration is not implemented yet')
            raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} live decode is not implemented yet')

    def start_file(self, path, mode='cw_deepcw', tone_hz=700.0, wpm=15.0, lo=None, hi=None,
                   reverse=False, qpsk_tracking=False, auto_tune=False):
        if mode in DEEPCW_MODES:
            with self.lock:
                if self.stream is not None or self._poll_thread is not None:
                    raise RuntimeError('Digital decode is already running')
            self._start_deepcw_file(path, mode, tone_hz, wpm, lo, hi)
            return
        if mode in NATIVE_RX_MODES:
            with self.lock:
                if self.stream is not None or self._poll_thread is not None or self._feed_thread is not None:
                    raise RuntimeError('Digital decode is already running')
            self._start_native_file(path, mode, tone_hz, reverse, qpsk_tracking,auto_tune)
            return
        if mode in FLDIGI_MODES:
            raise RuntimeError('fldigi cannot decode the app stream; choose a built-in mode')
        raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} file decode is not implemented yet')

    def start_stream(self, mode='cw_deepcw', tone_hz=700.0, wpm=15.0, lo=None, hi=None,
                     reverse=False, qpsk_tracking=False, auto_tune=False):
        """Decode a stream fed with feed(); used for live captures and tests."""
        with self.lock:
            if self.stream is not None or self._feed_thread is not None or self._poll_thread is not None:
                raise RuntimeError('Digital decode is already running')
        if mode in DEEPCW_MODES:
            self._start_deepcw_stream(mode, tone_hz, wpm, lo, hi)
            return
        if mode in NATIVE_RX_MODES:
            self._start_native_stream(mode, tone_hz, reverse, qpsk_tracking,auto_tune)
            return
        if mode in FLDIGI_MODES:
            # fldigi decodes from the radio's own audio device; an app stream
            # cannot be handed to it, so read its RX buffer instead.
            self.mode = mode
            self.device = 'stream'
            self.error = ''
            self.entries = []
            self.seq = 0
            self._attach_fldigi(mode)
            return
        raise RuntimeError(f'{MODE_LABELS.get(mode, mode)} stream decode is not implemented yet')

    def feed(self, block):
        x = np.asarray(block, dtype=np.float32)
        with self.lock:
            q = self._feed_q
            if q is None or self.status != 'running' or self.stop_evt.is_set():
                raise RuntimeError(self.error or 'Digital stream feed is not running')
            try:
                q.put_nowait(x)
            except queue.Full:
                self.error = f'{self.mode.upper()} RX audio overrun: restart the decoder'
                self.status = 'stopped'
                raise RuntimeError(self.error)
            self._feed_received += x.size
            self._feed_last_at = time.monotonic()
            self._feed_rms_dbfs = float(10 * np.log10(max(1e-14, float(np.mean(x.astype(np.float64)**2))))) if x.size else None

    def audio_status(self):
        with self.lock:
            last = self._feed_last_at
            q = self._feed_q
            return {'samples_received': self._feed_received,
                    'samples_processed': self._feed_processed,
                    'rms_dbfs': self._feed_rms_dbfs,
                    'queued_blocks': q.qsize() if q is not None else 0,
                    'stale': self.device == 'stream' and last is not None and time.monotonic()-last > 3.0}

    def stop(self):
        self.stop_evt.set()
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        if self._poll_thread is not None:
            self._poll_thread.join(timeout=3.0)
            if self._poll_thread.is_alive():
                self.status = 'stopped'
                self.error = 'Previous decoder worker is still stopping; retry shortly'
                raise RuntimeError(self.error)
            self._poll_thread = None
        if self._feed_thread is not None:
            self._feed_thread.join(timeout=3.0)
            if self._feed_thread.is_alive():
                self.status = 'stopped'
                self.error = 'Previous decoder worker is still stopping; retry shortly'
                raise RuntimeError(self.error)
            self._feed_thread = None
        self._feed_q = None
        self._adapter = None
        self.decoder = None
        with self.lock:
            self.status = 'stopped'

    def set_wpm(self, wpm):
        with self.lock:
            if self.decoder is not None:
                self.decoder.wpm = float(wpm or 0.0)

    def text_since(self, since=0):
        with self.lock:
            return [e for e in self.entries if e['seq'] > int(since)]

    def _pending(self):
        decoder = self.decoder
        return decoder.pending() if isinstance(decoder, DeepCwDecoder) else []

    def pending_text(self):
        """Newest text of the single CW decoder, which may still change."""
        return ''.join(text for hz, text in self._pending() if hz is None)

    def channels(self):
        with self.lock:
            rows = {hz: {'hz': int(hz), 'text': text, 'pending': ''}
                    for hz, text in list(self._multi_text.items())}
            for hz, text in self._pending():
                if hz is None:
                    continue
                key = next((k for k in rows if abs(k - hz) <= 30), hz)
                rows.setdefault(key, {'hz': int(hz), 'text': '', 'pending': ''})['pending'] = text
            return [rows[hz] for hz in sorted(rows)]
