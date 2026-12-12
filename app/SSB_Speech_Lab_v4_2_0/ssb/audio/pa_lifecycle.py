"""Serialize native PortAudio control operations, never from an audio callback.

Do not terminate/reinitialize the process-global PortAudio instance at runtime.
Device enumeration following hot unplug may require restarting the server.
"""
from threading import RLock

PA_LOCK = RLock()


def query_devices(*args, **kwargs):
    import sounddevice as sd
    with PA_LOCK:
        return sd.query_devices(*args, **kwargs)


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
