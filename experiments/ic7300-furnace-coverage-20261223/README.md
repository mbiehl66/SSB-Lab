# Furnace tooth spacing and 3 kHz capacity — 2026-12-23

Executed in ChatGPT container; local commit edb83571c7256cc96e01d5d9efb951b85092b137, complete verified bundle ic7300_furnace_coverage_20261223.bundle SHA256 7dc7173c3868b1c3a253504cc09a08b3aa5fa32f192cb6969edc28c87b7b3c26 includes coverage/check.py and per-case coverage/coverage.csv. Follow-up to b75a3c55c0acc8036f7cd649184218e43f428615.

Confirmed Furnace Noise 1.mp4 SHA256 345ee029b7e579152fdb4766e81c8859c01f7fde89aac5d4f81c1a8874d411d4. Same 8k FFT1024/16ms detector, only search interval and cap changed; 128-slot diagnostic cap never saturated. Magnitude smoothing .04, local prominence >=4dB, estimated width <=60Hz, separation max(18Hz, half estimated widths). Minimum search bin 9 (~70Hz), nominal 0–3000 excludes DC–70Hz. Raw trimmed mono resampled 48k->8k, plus channel-filtered recording and 20 matched mixtures (same four speakers/five SNR anchors, 250–2950Hz channel). Discard first 63 frames. Selected peaks are detector candidates, not verified physical harmonic lines. Adjacent gaps pooled across frames.

| Raw search Hz | Mean | Median | P95 | P99 | Max | Median gap Hz |
|---|---:|---:|---:|---:|---:|---:|
|800–2950|24.188|24|29|31|35|80.04|
|250–3250|31.626|32|37|40|43|80.24|
|0–3000 nominal|33.772|34|40|42.41|47|80.92|

Raw nominal 0–3000 adjacent gaps P10/P50/P90 26.78/80.92/150.379Hz, min 18Hz (detector constraint). Twenty bandpassed mixtures maximum counts 35/47/45 and mean per-case 23.669/32.222/31.637 for the three search ranges above. No frames >48. Recommend 64 selected furnace slots plus separately budgeted retiring states, rather than hard cap16 (which was tested only in restricted 800–2950Hz search). 48 fits this recording but only one slot of headroom. Capacity not guaranteed for arbitrary interference. If simultaneous solar/furnace enabled, provision for combined active capacity and transitions. Retain 800Hz speech protection until full-passband WRR tests establish safe activation. No new WRR, no hardware timing, no production changes.