# RTTY and PSK plugin

A separate program that decodes and generates RTTY, BPSK31/63 and QPSK31/63
audio. SSB Speech Lab starts it when one of these modes is used. Without this
folder, SSB Speech Lab still runs and shows these modes as not installed.

**Licence: GPL-3.0-or-later**, see [LICENSE](LICENSE). It covers everything in
this folder and nothing outside it. You may use, change and share this plugin,
commercially too, under those terms. This folder is the complete source code.

- `pydigi_vendor/` is adapted from [ckoval7/pydigi](https://github.com/ckoval7/pydigi)
  at commit `99646af82ab2ddb7b274bc731ace64ec792bc883`, copyright the pydigi
  contributors. Its README lists the origin of each file and the changes.
- The corrections and improvements, the experimental RTTY receivers
  (`rtty_*.py`), `receivers.py` and `plugin.py` are copyright 2026 Markus Biehl,
  VA3MQS.

It needs Python 3.10 or later with NumPy and SciPy.

## Messages

The program reads requests from standard input and answers each one, in order, on
standard output. A message is one line of JSON. If it has a `bytes` field, that
many bytes of 48 kHz mono audio follow, as little-endian 32-bit floats.

| Request | Answer |
|---|---|
| `{"command": "open", "id": 1, "mode": "psk31", "tone_hz": 1000, "reverse": false, "qpsk_tracking": false}` | `{}` |
| `{"command": "receive", "id": 1, "bytes": 8192}` + audio | `{"text": "CQ"}` |
| `{"command": "diagnostics", "id": 1}` | `{"diagnostics": {…}}` |
| `{"command": "transmit", "mode": "rtty", "tone_hz": 1000, "text": "CQ"}` | `{"bytes": 96000}` + audio |

Receive modes are `rtty`, `rtty_pair`, `rtty_selective`, `rtty_locked`, `psk31`,
`psk63`, `qpsk31` and `qpsk63`. Transmit accepts the same modes except the three
RTTY variants. Any request may include `"close": [1]` to end receivers. A failed
request is answered with `{"error": "…", "invalid": true}`, where `invalid` means
that the request itself was wrong. The program ends when its input closes.

It only produces audio. It never opens a sound device or keys a radio.
