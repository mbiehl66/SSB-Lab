"""Live capture endpoints and the output-worklet assets."""
from __future__ import annotations

import queue

from ssb import config
from ssb.audio.feed import AUDIO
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
    return self._respond_json(AUDIO.start(None if dev in (None, '') else int(dev)))


@ROUTER.post('/api/audio/stop')
def audio_stop(self, u):
    self._read_json()
    return self._respond_json(AUDIO.stop())


ROUTER.asset('/output_worklet.js', config.WORKLET_DIR / 'output_worklet.js')
ROUTER.asset('/pcm_source_worklet.js', config.WORKLET_DIR / 'pcm_source_worklet.js')
