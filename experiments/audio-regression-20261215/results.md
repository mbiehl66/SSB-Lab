# Audio continuity regression, 2026-12-15
Release v4.6.02-build.47.1; Linux Python 3.13.5, ORT 1.23.2 CPU. User radio recordings, decoded mono 48 kHz, released IF demodulator (LSB) and front end via Node simulated worklet host. Actual StreamBackend, 40 ms packets, continuous state across three 10 s reporting windows per case. No raw recordings committed.

|Input|Model|Audio s|Wall s|Late packets (>40 ms)|Max ms|Invalid|Post-start underflows|100 ms RMS below -70 dBFS|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|AF|2|30|6.4166|0|21.777|0|0|0|
|AF|8|30|13.5301|1|58.791|0|0|0|
|IF|2|30|6.9200|3|83.001|0|0|0|
|IF|8|30|13.9388|2|78.658|0|0|0|

750 packets per case, 480 samples startup padding. IF8 first attempt timed out after 10 s (3 late packets, max 108.210 ms); table reports complete retry. Offline throughput is not browser or CoreAudio scheduling validation. Full-length runs, switching, old CF comparison and native output remain untested. No WRR: no reference transcript. No production code changes.
