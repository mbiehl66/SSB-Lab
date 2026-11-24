# Mac recovery and adaptive playback validation — 2026-11-24

Branch: `feature/low-latency-radio-server`, based on `96757cecfeaaf6d28eaa7f97209685242ae6194d`. All hardware checks were receive-only; PTT and tune were disabled. No RF was transmitted. Raw JSON, logs, trial requests, configs, scripts, and failed attempts are retained in this directory.

## Scope and decision

**Phase 20 audit:** Both contest configurations had a 30 ms neural buffer; 30/50 ms refers to transport age. The WRR screen used fixed pre-roll and assumed activation at sample zero. The flexible 60 ms target is the governing requirement. Original measurements and scripts are retained unchanged.

This run validates the opt-in neural recovery and adaptive playback paths and screens the four requested live configurations. Regression and controlled playback/fault checks passed, but live DPDF output was intermittently late in every longer LSB-matched hardware confirmation. No configuration qualified for a 10-minute trial. The normal 25 ms screen stopped early; the normal 35 ms screen had late model packets. Contest 30 and 50 ms screens were clean at 30 seconds but their three-minute confirmations stopped after accumulating late DPDF packets. This is a continuity failure even though the capture stream itself had no overflows or missing input packets.

Do not promote any experimental setting to a default from these data. The neural and adaptive settings remain opt-in. Continue using the existing model, DSP coefficients, VAD settings, solar behavior, and defaults.

## Setup and measured input

- IC-7300 USB Audio CODEC input, CoreAudio device 5; MacBook Pro Speakers output, device 8; 48 kHz mono float32.
- CI-V `/dev/cu.usbserial-113110` connected and read-only radio state reported 3,642,600 Hz. Radio mode readback was `null`; no tuning write was sent.
- The receiver's 12 kHz IF was LSB at the time of the tests. Initial USB-demodulated pilots are retained but are not valid speech-level measurements: the USB passband was about −85 dBFS while raw input was about −26 dBFS. Reprocessing the same IF as LSB raised demodulated AF to about −26 dBFS, a roughly 57 dB difference. This identifies the earlier low AF reading as a sideband mismatch, not a weak USB CODEC signal.
- LSB-matched contest screens measured median raw capture RMS about −25.9 dBFS and peak about −18.2 dBFS. New `capture_rms_dbfs`/`capture_peak_dbfs` state telemetry separates ADC level from post-demodulated level.
- Live ADC callback sweep, 10 seconds each, no overflows: 64 samples 4.417 ms median / 4.449 p99; 128 5.771 / 5.788; 256 8.437 / 8.452; 512 13.799 / 13.845; 1024 24.484 / 24.534. PortAudio reported 4.417, 5.750, 8.417, 13.750, and 24.417 ms respectively. See `raw/capture-block-sweep.json`.

## Regression and recovery

The full Mac regression suite passed: **65 tests, no skips**, recorded in `regression-tests-final.log`. It used the actual repository DPDF checkpoint and CNN-GRU VAD. The exact checkpoint hashes and settings are present in the raw fault-injection outputs/configs.

The actual DPDF inference hook fired for 25, 80, and 120 ms delays and one-shot exceptions. OS-observed sleeps were 34.8, 89.8, and 130.0 ms. These are fault tests, not claims that model inference normally takes that long. The complete recorded AF block loop continued and returned finite audio. Recovery invalidated obsolete work, held output during restart padding (120 10 ms packets in successful single-fault cases), and later reported a recovered worker; no full receiver reset occurred in the harness.

Recovery was not uniformly clean: realistic background load also generated inference queue-capacity faults in this paced replay harness. Single-fault recovery was visible by roughly 3–4 seconds in its 1-second snapshots; one 120 ms injected delay generated a second queue fault before successful recovery at about 4 seconds. The 1.2-second neural warm-up was applied, but the harness does not isolate perceptual settling well enough to call it optimal. In the 20-second repeated-exception run, audio processing returned all 3,750 blocks, but 4 faults / 4 attempts yielded only 1 successful recovery and 389 withheld packets; it ended with no pending call or active wait, while the harness's DPDF monitor counted 372,000 missing samples and 5 late packets. Repeated exceptions therefore did not create an unbounded queue or rapid retry loop, but they did cause extensive fallback and did not demonstrate robust repeated recovery.

Important limitation: even the no-injection paced replay accumulated a large number of late/missing DPDF output samples. The harness invokes `DpdfPackets.process` while replaying recorded AF at real-time pacing and is not the complete radio-server pipeline. Its natural queue pressure is not evidence that the live capture path has the same rate; the full-server LSB hardware runs are the relevant live result. Do not interpret its missing-sample totals as USB input loss.

## Corrected stall sweep

`raw/stall-sweep-corrected.json` contains three repetitions at 10, 25, 45, and 80 ms for event-loop and DSP stalls. All 12 intended DSP stalls were confirmed executed. At 80 ms DSP stalls, the bounded 15-block work queue filled; across repetitions, delivery losses/state-only processing occurred (up to 7 blocks in a repeat), but the receiver did not reset and input packets were not missing. The loop-stall cases also showed increasing delivery age and, at 80 ms, bounded handoff evictions. This validates the stall injection and exposes the expected continuity cost; increasing buffer limits would mask rather than resolve the deadline miss.

## Adaptive playback and browser

The causal 60-second recorded-speech simulation compares fixed and adaptive native playback using the same sample, in both modes, under steady delivery, one/three missing packets, and 10/25/35/80 ms causal delays. It separately records source loss, discarded samples, concealment, unfilled gaps, zero-output time, occupancy, underruns/overruns, and target history (`raw/playback-recorded-causal-60s.json`). Adaptive playback concealed the single missing packet without discarding source samples (256 samples contest, 512 normal) and returned to the baseline target after stable delivery. Under contest 80 ms delay it still discarded 1,024 samples and had 4 overruns/1 underrun; fixed playback discarded 3,766 samples and had 5 overruns/1 underrun. Under normal 80 ms delay adaptive had zero discarded samples in this simulation but 90.6 ms zero-output time; fixed had 2,146 discarded samples and 80 ms zero-output time. These distinct metrics show that lower discard did not always mean less silence. The client target remained bounded and returned after recovery; latency did not accumulate indefinitely.

The browser was exercised at `http://127.0.0.1:8765/?jitter=adaptive` with localhost audio and waterfall activity. It reported a 12 ms target, 80 ms limit, 49.854 ms buffered audio, 5.333 ms device output latency, and zero client underruns, overruns, gaps, concealed/discarded/silent samples. The radio was connected, no receiver resets or capture gaps occurred, and no transmit/tune command was issued. This was a short localhost screen; no LAN or iPad client was available. Python/AudioWorklet deterministic parity remained exact at 44.1 and 48 kHz in the saved parity log. The offline causal simulation is not a physical network test.

## Live LSB hardware screens

All trials used the requested 10 ms neural packet and 40 ms VAD control timing, actual DPDFNet and CNN-GRU VAD, automatic inference recovery, adaptive native playback to speakers, raw and processed localhost probes, and CI-V status where the test could start. Demodulation was explicitly LSB after the −85 dBFS investigation.

| Mode / neural buffer / transport age | Screen | Result |
|---|---:|---|
| Contest 30 ms / 30 ms | 30 s | Clean: 0 capture overflow/missing input, 0 DSP drop, 0 DPDF late/missing sample. Median ADC RMS −25.91 dBFS. |
| Contest 30 ms / 50 ms | 30 s | Clean on same checks. Median ADC RMS −25.91 dBFS. |
| Normal 25 ms / 50 ms | 22.8 s, stopped early | 7 late DPDF packets / 1,936 missing samples; no input overflow or capture gap. No inference worker error or receiver reset. |
| Normal 35 ms / 50 ms | 30 s | 17 late DPDF packets / 5,136 missing samples, 2 worker drops; no input overflow or capture gap. VAD execution max 80.7 ms. |
| Contest 30 ms / 30 ms | 35.1 s, stopped early in 180 s trial | 6 late packets / 992 missing samples, 2 worker drops; no input overflow or missing input. |
| Contest 30 ms / 50 ms | 70.0 s, stopped early in 180 s trial | 3 late packets / 480 missing samples; no input overflow or missing input. |

The first contest finalist was not a ten-minute candidate after the three-minute confirmation. The contest 50 ms transport-age confirmation also failed before its planned duration. No normal configuration passed the short screen with no missing output. Therefore no 10-minute hardware trial was justified. On the 30-second contest screens, the native client and server remained stable; later DPDF output deadlines, rather than the USB input, became the failure mode. The normal 35 ms screen also showed a rare long CNN-GRU VAD call, which merits profiling under the same load.

Two attempted normal-35 startup trials without elevated CoreAudio/serial access are retained as startup failures: the sandbox returned an empty CoreAudio device list and CI-V open failed. Hardware access was restored for the recorded run; do not count these startup errors as DSP faults.

## Intelligibility screen

`raw/wrr-recovery-screen.json` pairs identical speech/noise mixtures, with the established weights (5%, 32.5%, 32.5%, 20%, 10% over −10 to +10 dB), full delay-aligned speech after a fixed 2 s pre-roll, and Whisper base.en CPU int8 beam 1. Descriptive weighted WRR was contest 65.00% without a fault vs 59.77% with an 80 ms recovery fault; normal 59.55% vs 54.32%. The evaluator records activation as sample zero rather than measuring it; therefore this is not the agreed activation-based protocol. This is one 11-word LibriSpeech speaker and a coarse screen, not a statistically supported mode comparison or a human listening study. Identical mixture hashes and per-condition outputs are retained. A 30-second live voice-channel screen followed the user tuning the IC-7300 to 3.983 MHz LSB. The server reported speech activity; the run had 0 input gaps/overflows, 0 DPDF missing/late packets, 0 DSP-worker drops, 0 neural faults, and 0 adaptive-playback underruns/overruns/gaps. Median raw ADC RMS was −27.45 dBFS; neural inference p99 was 3.80 ms (max 6.93 ms). This is one short reception; no human intelligibility rating, transcript, or sustained voice trial was collected.

## Latency and limits

This campaign did not measure physical acoustic input-to-output latency. The established DPDF checkpoint alignment is about 55.3 ms before capture and client playback. Adding the actual 30 ms contest neural scheduling buffer yields about 85.3 ms before acquisition, IF demodulation, client buffering and device output. The agreed contest target is flexible 60 ms (50 ms desirable), not a hard 50 ms limit. Normal mode has more margin, but its tested configurations missed DPDF output deadlines, so continuity and end-to-end latency are not certified. Browser-reported device latency and PortAudio input latency are component measurements, not an acoustic loopback.

## Artifacts and next work

The one production code change adds pre-demodulation ADC RMS/peak telemetry and asserts that capture samples remain unaltered; no DSP/model/default change was made. Scripts/configs and all raw result/failure files are in this directory. Run `git diff --check` and the saved 65-test regression result before commit.

Before recommending a profile, repeat live screens against a clear voice signal at the correct sideband, profile the occasional DPDF/VAD deadline spikes without merely enlarging queues, and obtain an acoustic loopback measurement under browser waterfall and multiple clients. Test on an actual LAN/iPad when available. Broader paired held-out speech and listening evaluation is still needed. No 10-minute configuration, LAN/iPad run, physical end-to-end latency measurement, or sufficiently powered intelligibility evaluation was completed.
