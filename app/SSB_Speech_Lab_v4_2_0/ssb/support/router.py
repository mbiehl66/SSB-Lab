"""URL table filled by the packages themselves.

A package registers its paths when its route module is imported, so no central
dispatch table has to be edited to add or change a feature.
"""
from __future__ import annotations

from pathlib import Path

JAVASCRIPT = 'application/javascript; charset=utf-8'


class Router:
    def __init__(self):
        self.gets = {}
        self.posts = {}
        self.assets = {}

    def get(self, path):
        def register(handler):
            self.gets[path] = handler
            return handler
        return register

    def post(self, path):
        def register(handler):
            self.posts[path] = handler
            return handler
        return register

    def asset(self, url, path, content_type=JAVASCRIPT):
        """Serve a file from a package at a stable URL."""
        path = Path(path)
        self.assets[url] = (path, content_type)
        return path

    def asset_paths(self):
        return {url: path for url, (path, _) in self.assets.items()}


ROUTER = Router()
