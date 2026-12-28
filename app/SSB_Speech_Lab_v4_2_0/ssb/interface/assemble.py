"""Build the served page from interface.html and the files in page/."""
from __future__ import annotations

import re

from ssb import config


def assemble_page():
    """Join interface.html with its page/ sources into one document.

    The scripts stay in a single element because startup code calls functions
    that are defined further down.
    """
    return re.sub(rb'^/\* @include (page/[\w-]+\.(?:js|css)) \*/\n',
                  lambda m: (config.INTERFACE_DIR / m[1].decode()).read_bytes(),
                  (config.INTERFACE_DIR / 'interface.html').read_bytes(), flags=re.MULTILINE)
