"""Public HTTP server lifecycle commands for feature route handlers."""
from __future__ import annotations
from threading import Thread
from ssb.server.state import SERVERS


def stop_all_listeners_async():
    """Signal listener shutdown without blocking the request that invoked it."""
    for srv in tuple(SERVERS):
        Thread(target=srv.shutdown, daemon=True).start()
