"""Serialize native PortAudio control operations, never from an audio callback.

Do not terminate/reinitialize the process-global PortAudio instance at runtime.
Device enumeration following hot unplug may require restarting the server.
"""
import logging
import time
from threading import RLock

LOG = logging.getLogger('ssb.audio.native')

PA_LOCK = RLock()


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
