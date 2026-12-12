# SSB RX Survey v1.2.1 — IC-7300, receive only

Adaptive collection for Speech Lab. Defaults to USB Audio CODEC device **5**, supplied by the operator. If macOS changes device numbers, use `--list-devices` and pass the new ID. Never selects a built-in microphone. No changes to Speech Lab are required.

## Run

Connect the radio and start Speech Lab. Set its Auto-off to at least 90 minutes, keep Mac awake, select Audio file rather than live listening, and close other CAT/digital/remote-control software. On the IC-7300: USB output AF (not IF), normal SSB (DATA off), NR/NB/notch/VOX off, open squelch, consistent FIL1 passband (approximately 300–3100 Hz), AGC, RF gain, USB AF level, antenna. Disable external PTT/keying controls. Do not operate PTT or tuner. Note solar installation and furnace state in operator notes, especially on 40 m.

Double-click `Record_HF.command` or run in Terminal from this folder:

```
python3 collect_radio.py --device 5 --device-name "USB Audio CODEC" --limit 1 --seconds 10
python3 collect_radio.py --device 5 --device-name "USB Audio CODEC"
```

The first command is an optional short test; it may probe several frequencies to identify a candidate. The second starts the full survey. Enter the receiver setup notes. The survey starts automatically after the existing RX-only safety checks; the script releases live input before recording. Do not restart live listening while it runs. If app port differs use `--url http://127.0.0.1:PORT`. No new pip installation is required if the installed Speech Lab Python has V12 ONNX VAD or WebRTC VAD. If neither is available the survey stops before tuning. `--plan frequencies.csv` runs the previous fixed-frequency recording mode without VAD screening.

## Sampling logic

- Five bands (80, 40, 20, 15, 10 m), up to eight randomly ordered 5-kHz-grid probes spread across each band's SSB window. The seed is logged; use `--seed 123` to reproduce a plan. Change `--probes 4` through `--probes 16` and `--probe-seconds 5` through 30 if desired.
- Eight seconds per probe by default. Keep all raw and AF probes. After each probe use available Speech Lab V12 normalized CNN-GRU and/or WebRTC speech activity detector, running in the app's Python interpreter. The analysis reads files, never writes radio or audio output. No models are downloaded. First second ignored for classification startup, not discarded from recording.
- Aim for two speech and two noise candidates per band. Immediately promote qualifying channels to a 60-second recording. Classify longer recording independently. If no suitable contrasting channels are found, use remaining high/low-ranked probes until four recordings per band; do not manufacture positive labels or assume occupancy. Some bands may produce only noise or only uncertain recordings. `--limit` caps long recordings. Up to 40 short probes and 20 longer recordings; actual duration depends on propagation, tuning, conversion and VAD runtime.
- V12 high-confidence speech fraction (>=0.83) must be >=12%, fraction >=0.5 must be >=25%; if WebRTC is available also require >=15% positive frames. Noise candidate requires V12 fraction >=0.5 <=2% and WebRTC positive fraction <=5% when available. With WebRTC alone, >=40% positive frames is a speech candidate; <=5% is a noise candidate. Other results mixed/uncertain. These are heuristic screening thresholds, not validated classifications under all HF conditions. Weak speech and impulsive RFI can be misclassified. No SNR inferred from S-meter or VAD.

## Output

`~/Downloads/SSB_HF_Noise/<UTC session>/`: RAW48 and AF16 PCM WAV, JSON sidecars, manifest.jsonl (flushed every capture), session.json and survey_summary.json. Names include band, frequency, mode, filter, UTC, PROBE or SAMPLE and tentative SPEECH_CANDIDATE, NOISE_CANDIDATE or MIXED_UNCERTAIN. All remain unreviewed; `noise_only_verified` is always false. Metadata includes detector availability and scores, originating probe, RX settings, S-meter, actual duration, clipping, dropped frames, SHA256, device and app version. Raw capture and converted AF are both preserved. Failed capture preserved with error; do not use for evaluation. Zip complete session directory, including JSON. Solar/furnace status recorded as operator notes, not guessed from frequency. Use day/night sessions to vary reception.

## Safety and limitations

Only local app CI-V, frequency/mode/filter changes, recorder start/stop, and live input stop are used. No TX, PTT, tuner, power or output-audio commands. RX status, app voice/digital TX status and mode/frequency checked before tuning and during captures. If TX is active or unknown, abort; physical/external TX is not prevented by polling. Ctrl-C finalizes current capture if server reachable. No automatic restoration of frequency. Live hardware and installed VAD environment have not been tested here. Twelve local software tests passed for v1.2 (mock recorder/API, safety guards, deterministic survey, contrasting selection, fallback, labeling); v1.2.1 removes only the typed confirmation and updates the associated messages. Hardware operation remains unverified. Test one sample first. The app's automatic AF/IF detector must confirm AF; unknown or invalid capture stops the run rather than corrupting the library.
