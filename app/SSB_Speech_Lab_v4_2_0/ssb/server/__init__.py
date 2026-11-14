"""Process entry point: build the listener, start the services, serve.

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

from ssb.server.http import Handler, Server

# Route and asset registration happens on import.
from ssb.audio import routes as audio_routes          # noqa: F401
from ssb.audio import sources as audio_sources        # noqa: F401
from ssb.audio.sources import RECORDER
from ssb.interference import routes as interference_routes  # noqa: F401
from ssb.interface import routes as interface_routes  # noqa: F401
from ssb.radio import routes as radio_routes          # noqa: F401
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


def main():
    server = Server(('127.0.0.1', 0), Handler)
    url = f'http://127.0.0.1:{server.server_port}/'
    print('SSB Speech Lab available at', url, flush=True)
    if not os.environ.get('SSB_LAB_NO_BROWSER'):
        _open_browser(url)
    threading.Thread(target=RECORDER.devices, daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        if RECORDER.status()['active']:
            RECORDER.stop()
        server.server_close()
