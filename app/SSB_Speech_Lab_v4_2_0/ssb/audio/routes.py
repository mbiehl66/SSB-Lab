"""Live capture endpoints and the output-worklet assets."""
from __future__ import annotations

import queue

from ssb import config
from ssb.audio.feed import AUDIO
from ssb.audio.voice import VOICE, _UNSET as _VOICE_UNSET
from ssb.support.router import ROUTER


@ROUTER.get('/api/audio/devices')
def audio_devices(self, u):
    return self._respond_json({'devices': AUDIO.devices()})


@ROUTER.get('/api/audio/status')
def audio_status(self, u):
    return self._respond_json(AUDIO.state())


@ROUTER.get('/api/audio/stream')
def audio_stream(self, u):
    if not AUDIO.running:
        raise RuntimeError('Capture is not running')
    sid, q = AUDIO.subscribe()
    try:
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Transfer-Encoding', 'chunked')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        while True:
            try:
                chunk = q.get(timeout=2.0)
            except queue.Empty:
                if not AUDIO.running:
                    break
                continue
            self.wfile.write(b'%x\r\n' % len(chunk))
            self.wfile.write(chunk)
            self.wfile.write(b'\r\n')
            self.wfile.flush()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        AUDIO.unsubscribe(sid)


@ROUTER.post('/api/audio/start')
def audio_start(self, u):
    obj = self._read_json()
    dev = obj.get('device')
    name = obj.get('name')
    return self._respond_json(AUDIO.start(None if dev in (None, '') else int(dev),
                                          name=str(name) if name else None))


@ROUTER.post('/api/audio/stop')
def audio_stop(self, u):
    self._read_json()
    return self._respond_json(AUDIO.stop())


@ROUTER.post('/api/audio/reset')
def audio_reset(self, u):
    self._read_json()
    state = AUDIO.reset()
    return self._respond_json({'state': state, 'devices': AUDIO.devices()})


@ROUTER.get('/api/voice/devices')
def voice_devices(self, u):
    return self._respond_json(VOICE.devices())


@ROUTER.get('/api/voice/status')
def voice_status(self, u):
    return self._respond_json(VOICE.status())


@ROUTER.post('/api/voice/config')
def voice_config(self, u):
    obj = self._read_json()
    return self._respond_json(VOICE.configure(
        input_device=obj.get('input_device', None) if 'input_device' in obj else _VOICE_UNSET,
        vox_threshold=obj.get('vox_threshold')))


@ROUTER.post('/api/voice/ptt')
def voice_ptt(self, u):
    obj = self._read_json()
    return self._respond_json(VOICE.ptt(bool(obj.get('on'))))


@ROUTER.post('/api/voice/vox')
def voice_vox(self, u):
    obj = self._read_json()
    return self._respond_json(VOICE.set_vox(bool(obj.get('on'))))


@ROUTER.post('/api/voice/stop')
def voice_stop(self, u):
    self._read_json()
    return self._respond_json(VOICE.stop())


# Remote transmit: a LAN page captures its own microphone and posts PCM here.
# They are not localhost-only, so the normal API key check applies; the radio
# output device and the PTT client are still the host's.
@ROUTER.post('/api/voice/remote/start')
def voice_remote_start(self, u):
    self._read_json()
    return self._respond_json(VOICE.remote_start())


@ROUTER.post('/api/voice/remote/feed')
def voice_remote_feed(self, u):
    raw = self._read_body()
    return self._respond_json({'fed': VOICE.remote_feed(raw)})


@ROUTER.post('/api/voice/remote/stop')
def voice_remote_stop(self, u):
    self._read_json()
    return self._respond_json(VOICE.remote_stop())


ROUTER.asset('/output_worklet.js', config.WORKLET_DIR / 'output_worklet.js')
ROUTER.asset('/pcm_source_worklet.js', config.WORKLET_DIR / 'pcm_source_worklet.js')
