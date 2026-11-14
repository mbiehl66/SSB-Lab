"""SSB Speech Lab packages.

Each major function is its own package, and a change should stay inside the
package that owns the function:

    server/       HTTP listener, LAN/HTTPS access, request routing
    interface/    the served page, remote-control bridge, monitor broadcast
    audio/        capture, recording, file import, worklet output stage
    radio/        rig ownership (CI-V vs flrig) and flrig process control
      ic7300/     everything the IC-7300 needs: CI-V CAT, scope, IF demod
    suppression/
      cf/         conventional/spectral suppression, live and offline
      neural/     neural suppression engines, VAD, inference transport
    interference/ impulse blankers, notch/bandpass front end, solar comb
    digital/      CW/RTTY/PSK/Olivia modes, fldigi bridge, QSO logging

Imports point downwards only: a package may import ``ssb.config`` and
``ssb.support``; a feature package may use another feature package's public
API, never its internals. Route modules register their own URLs with
``ssb.support.router`` at import time, so adding or changing a feature never
requires editing a central route table.
"""
