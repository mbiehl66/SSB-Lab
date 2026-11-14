"""SSB Speech Lab packages.

Each major function is its own package, and a change should stay inside the
package that owns the function:

    server/       HTTP listener and request routing
    interface/    the served page, version/status endpoints
    audio/        recordings, file import, output stage
    radio/
      ic7300/     IF detection and IF demodulation for the IC-7300
    suppression/
      cf/         conventional/spectral suppression, live and offline
      neural/     neural suppression engines, VAD, inference transport
    interference/ impulse blankers, notch/bandpass front end, solar comb

Imports point downwards only: a package may import ``ssb.config`` and
``ssb.support``; a feature package may use another feature package's public
API, never its internals. Route modules register their own URLs with
``ssb.support.router`` at import time, so adding or changing a feature never
requires editing a central route table.
"""
