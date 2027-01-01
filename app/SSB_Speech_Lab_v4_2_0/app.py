#!/usr/bin/env python3
"""SSB Speech Lab entry point.

All behaviour lives in the ``ssb`` packages; this file only starts the server.
See ``ssb/__init__.py`` and ``ARCHITECTURE.md`` for the package map.
"""
from ssb.server import main

if __name__ == '__main__':
    main()
