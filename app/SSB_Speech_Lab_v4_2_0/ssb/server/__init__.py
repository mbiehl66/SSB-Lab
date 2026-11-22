"""Process entry point: build the listeners, start the services, serve.

Route modules import themselves here; that is the only place that knows the
full set of packages.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import webbrowser

from ssb import config
from ssb.server import lan
from ssb.server import http as http_transport
from ssb.server.http import Handler, Server
from ssb.server.state import SERVERS
from ssb.server.lifecycle import ACTIVITY, INACTIVE_TIMEOUT
from ssb.server.network import start_network_listener, stop_network_listener

_shutdown_started = threading.Event()
_shutdown_done = threading.Event()
_shutdown_lock = threading.Lock()

# Route and asset registration happens on import.
from ssb.audio import routes as audio_routes          # noqa: F401
from ssb.audio import sources as audio_sources        # noqa: F401
from ssb.audio.feed import AUDIO
from ssb.audio.voice import VOICE
from ssb.audio.service import recording_status, stop_recording, recording_devices
from ssb.digital import routes as digital_routes      # noqa: F401
from ssb.interference import routes as interference_routes  # noqa: F401
from ssb.interface import routes as interface_routes  # noqa: F401
from ssb.radio import ownership, routes as radio_routes  # noqa: F401
from ssb.suppression.cf import routes as cf_routes    # noqa: F401
from ssb.suppression.neural import routes as neural_routes  # noqa: F401


def _open_browser(url):
    def launch():
        time.sleep(0.6)
        if sys.platform == 'darwin':
            try:
                subprocess.Popen(['/usr/bin/open', url],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except OSError:
                pass
        webbrowser.open(url)
    threading.Thread(target=launch, daemon=True).start()


def _release_and_close():
    """Release devices, stop both listeners, then let the process exit.

    HTTP requests run in daemon threads.  Once we have stopped the audio
    devices there is nothing left for them to do, but they can still be inside
    ``sys.stderr.write`` when the interpreter finalizes, which aborts CPython
    with ``_enter_buffered_busy``.  Stop request logging first, shut the
    sockets down, and exit explicitly after cleanup.
    """
    if _shutdown_started.is_set():
        return
    with _shutdown_lock:
        if _shutdown_started.is_set():
            return
        _shutdown_started.set()
    try:
        http_transport.set_logging(False)
        try:
            VOICE.stop()
        except Exception:
            pass
        try:
            AUDIO.stop()
        except Exception:
            pass
        try:
            if recording_status()['active']:
                stop_recording()
        except Exception:
            pass
        for srv in SERVERS:
            try:
                srv.shutdown()
            except Exception:
                pass
        for srv in SERVERS:
            try:
                srv.server_close()
            except Exception:
                pass
    finally:
        _shutdown_done.set()


def main():
    try:
        saved_minutes = float(config.setting('auto_off_minutes', INACTIVE_TIMEOUT / 60.0))
        ACTIVITY.set_timeout(saved_minutes * 60.0)
    except (TypeError, ValueError):
        pass
    port = int(os.environ.get('SSB_LAB_PORT', '50029'))
    try:
        server = Server(('127.0.0.1', port), Handler)
    except OSError:
        server = Server(('127.0.0.1', 0), Handler)
    SERVERS.append(server)
    url = f'http://127.0.0.1:{server.server_port}/'
    print('SSB Speech Lab available at', url, flush=True)

    ownership.startup()
    if config.LAN_ENABLED:
        try:
            start_network_listener(tls=True)
        except OSError as e:
            print('Network access could not start:', e, flush=True)
    if not os.environ.get('SSB_LAB_NO_BROWSER'):
        _open_browser(url)

    threading.Thread(target=lambda: recording_devices(force=True), daemon=True).start()
    threading.Thread(target=ownership.radio_watch, daemon=True).start()

    def activity_watchdog():
        while True:
            time.sleep(2.0)
            if ACTIVITY.should_shutdown():
                print('Browser inactive; releasing devices and shutting down.', flush=True)
                _release_and_close()
                return

    threading.Thread(target=activity_watchdog, daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        _release_and_close()
        _shutdown_done.wait(10)
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        os._exit(0)
