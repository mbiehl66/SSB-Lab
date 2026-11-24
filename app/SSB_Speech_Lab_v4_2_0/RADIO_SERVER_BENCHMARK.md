# Preliminary synthetic transport benchmark — 2026-11-24

Tested source: fb30cd3147c9171a981595016c5c301052ece804. The four
runtime Python modules and capture unit tests were copied from GitHub and
verified using git hash-object. All three unit tests passed (0.009 s).
Linux container, aiohttp 3.13.3, numpy 2.3.5. Server and client in separate
processes on localhost. Simulated sounddevice callback in a separate thread,
48 kHz mono 700 Hz sine, one packet per configured block; concurrent state
GETs at about 10 Hz. Real hardware, actual LAN, decoding, DSP, playback and
CAT/scope are not exercised. Sender/receiver monotonic clock shared on host.

| Mode | Clients | Seconds | Packets across clients | p50 ms | p95 ms | p99 ms | Max ms | Missing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Contest | 1 | 3 | 563 | .184 | .287 | .467 | 2.202 | 0 |
| Normal | 1 | 3 | 282 | .197 | .363 | .922 | 2.822 | 0 |
| Contest | 3 | 3 | 1689 | .295 | .665 | 2.636 | 5.757 | 0 |
| Normal | 3 | 3 | 844 | .314 | .596 | 1.153 | 2.289 | 0 |
| Contest | 1 | 8 | 1501 | .147 | .218 | .322 | 2.191 | 0 |
| Normal | 1 | 8 | 750 | .166 | .328 | .733 | 1.449 | 0 |

Worst client-level statistic for multi-client tests. 5629 total received
packets (not independent trials); no invalid packet lengths/nonfinite samples,
queue evictions or expired blocks. Eight-second HTTP state RTT medians:
contest .517 ms, normal .631 ms; p99 1.711 and 1.271 ms respectively.
The measured interval begins at the capture callback; simulated ADC timing
is not a measurement of USB acquisition. Short trials only, no sustained
reliability or end-to-end compliance established.
