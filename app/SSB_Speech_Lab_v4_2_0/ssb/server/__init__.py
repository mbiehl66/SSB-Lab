"""Process entry point: build the listeners, start the services, serve.

Route modules import themselves here; that is the only place that knows the
full set of packages.
"""
from __future__ import annotations

import os
import socket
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
from ssb.server.lifecycle import ACTIVITY

_shutdown_started = threading.Event()
_shutdown_done = threading.Event()
_shutdown_lock = threading.Lock()

# Route and asset registration happens on import.
from ssb.audio import routes as audio_routes          # noqa: F401
from ssb.audio import sources as audio_sources        # noqa: F401
from ssb.audio.feed import AUDIO
from ssb.audio.voice import VOICE
from ssb.audio.sources import RECORDER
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
            if RECORDER.status()['active']:
                RECORDER.stop()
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


def _start_network_listener():
    key = lan.access_key()
    try:
        lan_server = Server(('0.0.0.0', config.LAN_PORT), Handler)
    except OSError:
        lan_server = Server(('0.0.0.0', 0), Handler)
    if config.TLS_ENABLED:
        lan_server.socket = lan.tls_context().wrap_socket(lan_server.socket, server_side=True)
    SERVERS.append(lan_server)
    scheme = 'https' if config.TLS_ENABLED else 'http'
    hostname = socket.gethostname()
    hosts = [hostname] + ([] if hostname.endswith('.local') else [hostname + '.local']) + lan.lan_addresses()
    print('Network access enabled. On this Wi-Fi, open one of:', flush=True)
    for host in hosts:
        print(f'  {scheme}://{host}:{lan_server.server_port}/?key={key}', flush=True)
    print('  Other devices cannot connect? Allow incoming connections for ' + sys.executable +
          ' in System Settings > Network > Firewall, or run: sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add '
          + sys.executable, flush=True)
    if config.TLS_ENABLED:
        print('  iPad/iPhone: install ' + str(config.USER_DATA / 'tls-cert.pem') +
              ' as a profile and trust it under Settings > General > About > Certificate Trust Settings,'
              ' otherwise Safari blocks audio capture and AudioWorklet.', flush=True)
    threading.Thread(target=lan_server.serve_forever, kwargs={'poll_interval': 0.3}, daemon=True).start()
    return lan_server


def main():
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
        _start_network_listener()
    if not os.environ.get('SSB_LAB_NO_BROWSER'):
        _open_browser(url)

    threading.Thread(target=lambda: RECORDER.devices(force=True), daemon=True).start()
    threading.Thread(target=ownership.radio_watch, daemon=True).start()

    def activity_watchdog():
        while True:
            time.sleep(2.0)
            if ACTIVITY.should_shutdown():
                print('Browser window inactive; releasing devices and shutting down.', flush=True)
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
