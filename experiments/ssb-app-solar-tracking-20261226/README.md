# SSB app solar tracker replay

## Results

Weighted WRR from the pinned app's conventional spectral path, with and without the app solar tracker.

| Source | Condition | Bypass | Solar | Difference (percentage points) | Paired 95% interval |
|---|---|---:|---:|---:|---:|
| Solar 1a | Steady | 49.08% | 48.95% | -0.13 | -0.42 to +0.07 |
| Solar 1a | Jumps | 47.91% | 47.35% | -0.57 | -1.48 to +0.09 |
| Solar 1a | Drift | 49.27% | 48.37% | -0.90 | -1.93 to -0.14 |
| Solar 2a | Steady | 42.28% | 48.99% | +6.71 | +3.42 to +10.13 |
| Solar 2a | Jumps | 42.21% | 45.46% | +3.25 | -0.26 to +6.83 |
| Solar 2a | Drift | 40.99% | 47.03% | +6.04 | +4.54 to +7.92 |

Solar 1a had no lattice lock in any of the 120 mixtures. The tracker occasionally selected one or two individual persistent tones. Solar 2a locked in all 40 inputs per condition. The fraction of scans in locked or hold mode was 77.2% steady, 63.7% with jumps and 73.7% with drift. A lock flag does not guarantee correct alignment. In the single 0 dB trace, the tracker held old estimates after the jumps and sometimes fell back to learning or solo tones.

## Design

The app source was pinned at [d0a3c9fb14d323bce65c622c0b66d5422f634450](https://github.com/mbiehl66/SSB-Lab/commit/d0a3c9fb14d323bce65c622c0b66d5422f634450). The replay calls the actual JavaScript solar tracker, common front end, receiver notch bank and conventional spectral processor. The bypass and solar paths share the same source and front end. No production code changed.

The 48 kHz replay used the app UI's SSB settings of adaptive v3 blanking, 80–3000 Hz bandpass, 95% notch strength, zero extra solar width, threshold 14 and spectral level 3. Generic automatic notches, furnace and other suppressors were off to isolate the solar tracker. Output gain and final audio processing were excluded. The analyser was simulated with a 32768-point Blackman window, magnitude smoothing 0.55, and 100 ms updates aligned to 128-sample blocks. The browser UI scheduler and Web Audio analyser were not run in this batch. A Chromium comparison could not run because its executable was absent.

Eight LibriSpeech development speakers were mixed at -10/-5/0/+5/+10 dB, producing 240 paired inputs and 480 scored outputs. WRR pools hits over reference words at each anchor and uses weights .10/.325/.325/.20/.05. Intervals use 10,000 paired speaker bootstrap draws with seed 20261226. Insertions are reported separately. ASR was Faster-Whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, temperature 0, no VAD or previous-text conditioning. Model SHA-256 is 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef.

Solar 1a is 30.9 seconds and Solar 2a is 4.27 seconds. The latter was crossfade-looped. The noise may contain speech. The experiments score added clean speech, not the original live transmission. Simulated jumps shifted the interference by +8 Hz at 7 s and -11 Hz relative to the original at 11 s. Drift was a 2 Hz sinusoid with an 8 s period. Only the recorded interference was shifted. Repeated loops and overlapping excerpts limit generalization. No listening or hardware test was performed.

The split front-end replay agreed with the integrated worklet to a maximum absolute sample difference of 3.18e-9 over 38,400 test samples. This check does not validate the browser analyser or its scheduling.

## Reproduction

Copy the pinned app's `worklets/live_worklet.js` and `ssb/interference/solar_comb.js` into this experiment's `src` directory. Both are under `app/SSB_Speech_Lab_v4_2_0` in the pinned commit. Use Node, Python with NumPy, SciPy, SoundFile and Faster-Whisper, and ffmpeg. Place this experiment in `WORK/app_solar_test`, the supplied source files in `WORK/project_sources` with their workspace names, and the extracted Whisper model in `WORK/work7300/model`.

Run `node src/verify_core.cjs`, `python src/bench.py`, `python src/analyze.py` and `python src/trace.py` from the experiment directory. The trace records one 0 dB speaker per source and condition. The source audio and model are excluded.
