"""Process entry point: build the listeners, start the services, serve.

Route modules import themselves here; that is the only place that knows the
full set of packages.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from http.client import HTTPConnection, HTTPException

from ssb import config
from ssb.server import lan
from ssb.server import http as http_transport
from ssb.server.http import Handler, Server
from ssb.server.state import SERVERS
from ssb.server.lifecycle import supervise

_shutdown_started = threading.Event()
_shutdown_done = threading.Event()
_shutdown_lock = threading.Lock()
_lan_start_lock = threading.Lock()
_lan_server = None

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
    thread = threading.Thread(target=launch, daemon=True)
    thread.start()
    return thread


def _already_running(port):
    """True when this same installation is already serving on ``port``."""
    # Loading the DPDF models can freeze a running app for some seconds.
    connection = HTTPConnection('127.0.0.1', port, timeout=10)
    try:
        connection.request('GET', '/api/app/instance')
        response = connection.getresponse()
        return (response.status == 200 and
                json.loads(response.read()).get('app_directory') == str(config.APP_DIR))
    except (OSError, HTTPException, ValueError, AttributeError):
        return False
    finally:
        connection.close()


def _show_running(port):
    """The app keeps running after its page is closed: show that one again."""
    url = f'http://127.0.0.1:{port}/'
    print('SSB Speech Lab is already running at', url, flush=True)
    if not os.environ.get('SSB_LAB_NO_BROWSER'):
        _open_browser(url).join(5)


def _exit_cleanly_on_signals():
    """Closing Terminal must release the radio, not just kill the process."""
    def stop(*_):
        # A second signal must not interrupt the cleanup.
        for number in numbers:
            signal.signal(number, signal.SIG_IGN)
        # The Terminal may already be gone, so logging to it could fail.
        http_transport.set_logging(False)
        raise KeyboardInterrupt

    numbers = [getattr(signal, name) for name in ('SIGHUP', 'SIGTERM') if hasattr(signal, name)]
    numbers = [n for n in numbers if signal.getsignal(n) != signal.SIG_IGN]
    for number in numbers:
        signal.signal(number, stop)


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
        for transmitter in (digital_routes.DIGITAL_TX.stop, digital_routes.MANUAL_PTT.release):
            try:
                transmitter()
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


def start_network_listener(tls=None):
    """Open the fixed LAN listener once and return it; None when already up.

    ``tls=None`` follows the launch environment. The interface passes True so
    a click behaves like Run_with_Network_Access.command, with the certificate
    that remote Safari needs for audio.
    """
    global _lan_server
    with _lan_start_lock:
        if lan.LISTEN_PORT:
            return None
        try:
            lan_server = Server(('0.0.0.0', config.LAN_PORT), Handler)
        except OSError as e:
            raise OSError(f'LAN port {config.LAN_PORT} is unavailable: {e.strerror or e}') from e
        use_tls = config.TLS_ENABLED if tls is None else bool(tls)
        try:
            if use_tls:
                # Per-connection wrapping also leaves plain HTTP working when a
                # browser is given a bare IP and defaults to http://.
                lan_server.tls_context = lan.tls_context()
        except Exception:
            lan_server.server_close()
            raise
        config.TLS_ENABLED = use_tls
        config.LAN_ENABLED = True
        lan.LISTEN_PORT = lan_server.server_port
        _lan_server = lan_server
        SERVERS.append(lan_server)
        key = lan.access_key()
        scheme = 'https' if use_tls else 'http'
        print('Network access enabled. On this Wi-Fi, open one of:', flush=True)
        for host in lan.lan_hosts():
            print(f'  {scheme}://{host}:{lan_server.server_port}/?key={key}', flush=True)
        print('  Other devices cannot connect? Allow incoming connections for ' + sys.executable +
              ' in System Settings > Network > Firewall, or run: sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add '
              + sys.executable, flush=True)
        if use_tls:
            print('  iPad/iPhone: install ' + str(config.USER_DATA / 'tls-cert.pem') +
                  ' as a profile and trust it under Settings > General > About > Certificate Trust Settings,'
                  ' otherwise Safari blocks audio capture and AudioWorklet.', flush=True)
        threading.Thread(target=lan_server.serve_forever, kwargs={'poll_interval': 0.3}, daemon=True).start()
        return lan_server


def stop_network_listener():
    """Close the LAN listener; the loopback app keeps serving."""
    global _lan_server
    with _lan_start_lock:
        srv = _lan_server
        _lan_server = None
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass
            try:
                SERVERS.remove(srv)
            except ValueError:
                pass
        lan.LISTEN_PORT = 0
        config.LAN_ENABLED = False


def main():
    # Python hands the interpreter to another busy thread only every 5 ms by
    # default. DPDF needs it many times per 40 ms packet, so two busy threads
    # were enough to miss real time. 0.5 ms keeps the added wait small.
    sys.setswitchinterval(0.0005)
    port = int(os.environ.get('SSB_LAB_PORT', '50029'))
    if _already_running(port):
        return _show_running(port)
    try:
        server = Server(('127.0.0.1', port), Handler)
    except OSError:
        # Two launches in quick succession: the other one took the port first.
        if _already_running(port):
            return _show_running(port)
        server = Server(('127.0.0.1', 0), Handler)
    SERVERS.append(server)
    url = f'http://127.0.0.1:{server.server_port}/'
    print('SSB Speech Lab available at', url, flush=True)

    ownership.startup()
    if config.LAN_ENABLED:
        try:
            start_network_listener(tls=True)
        except Exception as e:
            # Network access is optional; the local window must still open.
            print('Network access could not start:', e, flush=True)
    if not os.environ.get('SSB_LAB_NO_BROWSER'):
        _open_browser(url)

    threading.Thread(target=lambda: RECORDER.devices(force=True), daemon=True).start()
    threading.Thread(target=ownership.radio_watch, daemon=True).start()
    from ssb.suppression.neural.dpdf_native import preload_listening_models
    threading.Thread(target=preload_listening_models, daemon=True).start()

    def watchdog():
        while not _shutdown_started.wait(1.0):
            try:
                supervise(VOICE, digital_routes.DIGITAL_TX, digital_routes.MANUAL_PTT, AUDIO)
            except Exception as e:
                print('[watchdog]', e, flush=True)

    threading.Thread(target=watchdog, daemon=True).start()
    _exit_cleanly_on_signals()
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
