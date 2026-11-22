"""LAN listener lifecycle. The application entry point merely calls this API."""
from __future__ import annotations
import sys
import threading

from ssb import config
from ssb.server import lan
from ssb.server.http import Handler, Server
from ssb.server.state import SERVERS

_lan_start_lock = threading.Lock()
_lan_server = None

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


