#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""RTTY and PSK modem program: audio in, text out, and the reverse for transmit.

This is a separate program. It runs in its own process, imports nothing from
the program that starts it, and exchanges plain data over standard input and
output. README.md describes the messages.
"""
from __future__ import annotations

import json
import os
import signal
import sys


def reply(out, data=b'', **fields):
    if data:
        fields['bytes'] = len(data)
    out.write(json.dumps(fields).encode() + b'\n' + data)
    out.flush()


def main():
    try:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # the parent decides when to stop
    except ValueError:
        pass
    # Keep the protocol stream private; stray prints go to the error stream.
    out = os.fdopen(os.dup(sys.stdout.fileno()), 'wb')
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    source = sys.stdin.buffer

    import numpy as np
    import receivers
    from pydigi_vendor.transmit import psk_encode, rtty_encode

    active = {}
    while True:
        line = source.readline()
        if not line:
            return
        request = json.loads(line)
        size = request.get('bytes', 0)
        data = source.read(size) if size else b''
        if len(data) != size:
            return
        for number in request.get('close', ()):
            active.pop(number, None)
        try:
            command = request['command']
            if command == 'open':
                active[request['id']] = receivers.build(
                    request['mode'], request['tone_hz'],
                    reverse=request['reverse'], qpsk_tracking=request['qpsk_tracking'])
                reply(out)
            elif command == 'receive':
                text = active[request['id']].process(np.frombuffer(data, dtype='<f4'))
                reply(out, text=text)
            elif command == 'diagnostics':
                status = active[request['id']].diagnostics()
                reply(out, diagnostics=json.loads(json.dumps(
                    status, default=lambda value: value.item() if hasattr(value, 'item') else str(value))))
            elif command == 'transmit':
                mode, tone_hz = request['mode'], request['tone_hz']
                if mode == 'rtty':
                    audio = rtty_encode(request['text'], tone_hz=tone_hz, sample_rate=48000)
                else:
                    audio = psk_encode(request['text'],
                                       modulation='qpsk' if mode.startswith('qpsk') else 'bpsk',
                                       speed=63 if mode.endswith('63') else 31,
                                       tone_hz=tone_hz, sample_rate=48000)
                reply(out, audio.astype('<f4').tobytes())
            else:
                raise ValueError('Unknown command: ' + str(command))
        except Exception as error:
            reply(out, error=str(error) or type(error).__name__,
                  invalid=isinstance(error, ValueError))


if __name__ == '__main__':
    main()
