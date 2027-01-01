"""Serialize native PortAudio control operations, never from an audio callback.

PortAudio lists the devices once, when it starts. ``refresh_devices`` restarts
it so that a radio connected later appears. That invalidates every open stream,
so it refuses while any stream in this process is open. Device numbers can
change: resolve a device by name and open it while holding ``PA_LOCK``.
"""
import gc
import logging
import re
import time
from threading import RLock

LOG = logging.getLogger('ssb.audio.native')

PA_LOCK = RLock()

# The IC-7300 and many other radios; some systems report two spaces.
USB_CODEC = re.compile(r'USB\s+Audio\s+CODEC', re.I)


def same_name(a, b):
    """Compare device names the way a browser shows them, ignoring extra spaces."""
    return ' '.join(str(a).split()) == ' '.join(str(b).split())


def open_streams():
    """Every open sounddevice stream, including any not opened through this module."""
    import sounddevice as sd
    return [o for o in gc.get_objects() if issubclass(type(o), sd._StreamBase) and not o.closed]


def refresh_devices():
    import sounddevice as sd
    with PA_LOCK:
        if open_streams():
            raise RuntimeError('Audio is in use. Stop listening, transmitting and digital decoding, then rescan.')
        LOG.warning('audio device refresh begin')
        sd._terminate()
        sd._initialize()
        LOG.warning('audio device refresh end')


def query_devices(*args, **kwargs):
    import sounddevice as sd
    with PA_LOCK:
        started = time.monotonic()
        LOG.warning('audio enumerate begin args=%r kwargs=%r', args, kwargs)
        try:
            return sd.query_devices(*args, **kwargs)
        except Exception:
            LOG.exception('audio enumerate failed')
            raise
        finally:
            LOG.warning('audio enumerate end elapsed_ms=%.1f', (time.monotonic()-started)*1000)


def open_stream(factory, **kwargs):
    with PA_LOCK:
        stream = factory(**kwargs)
        try:
            stream.start()
        except BaseException:
            stream.close()
            raise
        return stream


def close_stream(stream):
    if stream is None:
        return
    with PA_LOCK:
        try:
            stream.abort()
        finally:
            stream.close()
