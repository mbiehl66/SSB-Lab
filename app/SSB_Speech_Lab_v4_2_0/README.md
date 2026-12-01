# SSB Speech Lab 4.6.00 — distribution

**Current macOS installation:** use the [standalone SSB Speech Lab Manager](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Manager.zip?raw=true). It downloads and updates the runtime automatically; no manual source ZIP or model download is required. Historical setup notes below describe earlier builds.

**Start with `Run.command`.** Managed release ZIPs also include `Update.command` and `Rollback.command`. Quit the running server before using either. For private GitHub authentication, install `gh` and run `gh auth login` once. `RELEASE.json` identifies the exact build and commit. The existing `Update_or_Run_v4_2.command` remains the dependency bootstrap and launcher.

## Install and run (macOS)

1. Extract the **entire** ZIP into a new writable directory. Leave the files and the `ssb/` package tree and `worklets/` together.
2. Install Python 3.12 if your Mac does not already have a supported Python 3.10–3.13. Ensure internet access and sufficient disk space for neural model downloads.
3. Double-click **`Update_or_Run_v4_2.command`**. If Gatekeeper blocks it, use Finder's context menu **Open**; if executable permission is missing, run `chmod +x Update_or_Run_v4_2.command` in Terminal.
4. The launcher creates and maintains **only this folder's `.venv`**, installs core dependencies (including sounddevice for audio device capture), installs DPDFNet-8, optional WebRTC VAD, and downloads DPDFNet-8 16 kHz weights. Subsequent launches reuse the local environment.
5. If a neural engine failed to install and internet access has been restored, run in Terminal from this directory: `./Update_or_Run_v4_2.command --retry-neural`. This retries the optional packages before opening the application. A failing optional package does not prevent the normal launcher from starting conventional DSP.

**What “update” means:** the launcher verifies and installs this release's *Python dependencies*, not updates of SSB Speech Lab's application source. It does not reuse other releases' `.venv` and does not require any earlier SSB Speech Lab folder. It does not bundle the Python interpreter, third-party packages, or neural weights: this is an **independently installable, online-first-setup distribution**, not an offline app bundle.

## Access from another device on the local network

Network access starts automatically with the app: the desktop window keeps using `http://127.0.0.1:50029/`, and a second listener opens on all interfaces on port 50030, HTTPS by default. Set `SSB_LAB_LAN=0` before launching to keep it off until the button is pressed. The **Network** button under **Ready** is a toggle: it is highlighted while the listener is on, and clicking it stops or restarts the listener without restarting the app. The key link is also printed in Terminal. The footer, directly above the copyright line, shows the keyed address using the numeric LAN address first. The `<Mac-name>.local` name is still printed in Terminal as a secondary option, but macOS may advertise it with IPv6 loopback entries that a browser tries before the reachable IPv4 address, so the numeric link is the reliable one. The access key is persisted in `~/Music/SSB Speech Lab/access-key.txt`, so the key stays the same across launches; give the Mac a DHCP reservation if the IP must never change.

- Every non-loopback request needs the printed key (`?key=…`, also stored in `~/Music/SSB Speech Lab/access-key.txt`). Opening the link once sets a 30-day cookie; loopback requests stay unrestricted.
- The certificate is self-signed and generated once in `~/Music/SSB Speech Lab/tls-cert.pem`. On iPad/iPhone, download `https://<host>:50030/tls-cert.crt`, install the profile, then trust it under **Settings › General › About › Certificate Trust Settings**. Safari only grants microphone access and AudioWorklet on a trusted HTTPS origin.
- macOS must allow incoming connections for the app's Python interpreter: **System Settings › Network › Firewall**, or `sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add /path/to/.venv/bin/python`. Stealth mode blocks connections until this is done.
- **Hear audio** (Display box, remote page only) plays the audio processed on the host machine: the host browser publishes its final monitor mix as 16-bit 48 kHz PCM, and the remote device buffers ~0.35 s. Nothing opens until the first tap, because iPad Safari otherwise leaves the audio context suspended; that tap starts playback and the display then reads “Receiving host audio”. The button stays as an explicit stop/start. The laptop **Mute** is local-only: the monitor feed is tapped before it. The remote **Mute** attenuates only the remote playback, so either side can be silenced independently.
- One localhost page holds a 9 s host lease and is the only writer of mirrored state and consumer of remote commands; commands reach it over a long-poll, so a backgrounded laptop tab still responds immediately. If no host page is connected the remote page says so instead of silently doing nothing.
- Remote filter changes are **forwarded to the host**: engine selection, suppression steps, quick stage switches, bandwidth presets, selectivity and the band-edge/centre bars all apply to the host's audio graph, and the host mirrors its spectrum, notches and meters back every half second. Capture and processing still run on the host's audio hardware, so audio exists only while the host is playing.
- This is LAN-only. Do not forward the port from the internet; the app has no user accounts and the key travels in the URL.

## Digital modes (4.5.8)

- A **Digital** switch in the header replaces the speech workspace; the speech chain is bypassed.
- **CW** is built in with the DeepCW CNN+CTC engine: single-channel (wide 400-1200 Hz model) and multi-channel (automatic carrier detection, one narrow decoder per channel), plus the encoder. The 48 kHz front end keeps the model's 12.5 Hz / 15 ms tiling, so tones anywhere in the 150-3000 Hz passband decode without resampling.
- The mode list offers **CW (DeepCW single - built in)**, **CW (DeepCW multi - built in)** and **CW (fldigi)**. The 4.5.8 release removed the former `cw-dit` wrapper, its bundled binary and the duplicate `label — decoder` option text; the vendored models live in `ssb/digital/models/deepcw/` (MIT).
- Single-channel uses the wide model across 400-1200 Hz and the narrow model for carriers outside that band. Multi-channel opens one narrow decoder per tracked carrier (capped at five, about 2 s of audio before the first channel appears) and labels each transcript line with its carrier frequency.
- The digital panel places **Mode**, **CW speed** and **Reset decode** on one row. The CW speed field sets transmit timing only — the CTC decoder does not estimate WPM — and the former CW tone / auto-tune controls are gone because carriers are detected automatically.
- Engine contract, verification runs and limits are in `TEST_RESULTS_4.5.8.md`.
- RTTY, PSK31, PSK63 and Olivia are decoded by **fldigi**, which the app starts automatically (together with **flrig** for PTT) when one of those modes is selected; fldigi must have its XML-RPC server enabled. fldigi uses the radio's own audio device, so these modes keep working while the browser monitor is playing.
- The app **follows fldigi's modem** only while a fldigi-backed mode is selected: changing the operating mode in fldigi changes the app's mode within about half a second. Selecting either built-in **DeepCW** decoder is not overridden, so CW can stay on the built-in decoder while fldigi is open in CW. fldigi modes with no app equivalent (Contestia, THOR, MFSK, …) leave the app mode unchanged and are named in the status line. The app never changes fldigi's mode itself.
- JS8Call is detected and reported in the panel, but its integration is not implemented; the panel lists missing tools instead of pretending to decode.
- **Transmit** uses flrig (hamlib) over XML-RPC: Enter sends, Esc stops. PTT is keyed around the audio; TX stops after 120 s hard or 5 s without audio being written. The TX indicator is red and pulsing while keyed.
- **Logging**: one click sends a WSJT-X/N1MM-style QSO datagram to RumLogNG's UDP logging port.

## Changes in 4.6.00

- Selectable buffered QSO output regulator in Casual SSB mode, with independent CF/DPDF analysis, speech-only loudness control and short/long pause suppression. Contest and digital paths are preserved.
- Automatic application-only releases with a permanent latest-download link, source manifest, build identity and per-file checksums.
- Run, Update and Rollback launchers; existing local model files, user data and the Python environment stay at their installed paths across managed updates.
- See `CHANGELOG.md` and the repository's `docs/DISTRIBUTION.md` for the details and known limitations.

## Changes in 4.5.13

- The IF decoder selects a real sideband: a Hilbert transformer rejects the
  unwanted sideband, so USB and LSB are no longer identical. The demodulation
  carrier is held at the radio's 12.0 kHz IF.
- The IF/AF control is a single button showing the mode actually in use; click
  it to switch. The redundant carrier text beside SSB was removed. Carrier
  adjustment steps in 100 Hz.
- The `Input → speaker` delay includes the live PCM queue between the server
  capture stream and the AudioWorklet, not just DSP and browser output.
- The spectrum plot uses a -20 dBFS top with a -120 dBFS floor, so normal radio
  SSB levels use the display instead of the top half sitting empty.

## Changes in 4.5.12

- The Inputs panel is a compact three-row field stack (`Source`, `Interface`,
  `Input`/`File`) matching the Noise filters rows, instead of the previous
  large source boxes and stacked controls. The `Monitoring Conventional DSP`
  status line is removed; transient messages remain in the message bar.
- **Interface** is the rig transport selector in that stack. The band-scope row
  below the waterfall is buttons only again.
- The live input shows the device name without a prefix; Play/Mute and Record
  sit at the right edge, and the sideband button reads `SSB`, then `USB`, then
  `LSB` on successive clicks (no separate AUTO label).

## Changes in 4.5.11

- The **Interface** selector moved from under the band scope into the Inputs panel as a compact field, so the band buttons use the full row again.
- **Reset decode** now keeps the decoded text (and multi-channel lines) while restarting the decoder; changing mode or source still starts a fresh transcript. See `TEST_RESULTS_4.5.11.md`.

## Changes in 4.5.10

- **Rescan** now resets the capture path as well as the list: it stops the
  current stream, closes the input and rebuilds PortAudio's device map, then
  restarts the same input and the browser stream. This clears stale USB device
  ids and a device held by a failed open.
- The header **Rig** selector offers `CI-V · IC-7300`, `flrig`,
  `Hamlib · KX2` and `Hamlib · KX3`. KX2/KX3 run through the bundled
  `rigctld` (model 2044/2045) and use the existing VFO, mode, meter and PTT
  paths; selecting one asks for the serial device once. Profiles live in
  `hamlib/profiles/`; platform binaries in `hamlib/bin/<os>-<arch>/`, with
  `PATH` as fallback. CI-V keeps the IC-7300 port for band-scope frames and
  remains its transport. See `hamlib/README.md` and
  `TEST_RESULTS_4.5.10.md`.

## Changes in 4.5.9

- The **Live audio device** list has a **Rescan** button left of **OK**. It
  re-enumerates the server-side capture devices immediately and keeps the
  current manual device when it is still present; the status line reports the
  device count or an enumeration error. **OK** applies the device and collapses
  the block. See `TEST_RESULTS_4.5.9.md`.
- Capture starts are serialized and a failed `InputStream` is closed, so a
  busy device cannot leak a PortAudio handle. A `-9986`/`-10851` open failure
  rebuilds PortAudio's device cache first (when no recorder or voice-PTT stream
  is active) and retries the same name once.

## Changes in 4.2.4

- IF sideband is selectable: **USB, LSB or Auto** (the last explicit choice). LSB uses the upper band edge as the carrier; the product detector recovers either sideband once the carrier is right. Estimates snap to a 100 Hz grid because radio IFs are round numbers.
- Solar comb tracking fits the lattice phase as well as its spacing, smooths both so it follows drift, requires two agreeing scans before locking, and only accepts lines seen in low-energy frames. Notch depth follows each line's measured prominence.
- MP4/M4V audio is accepted.

## Interface changes in 4.2.3

- Display and Bandpass filters are separate boxes. The spectrum, in-band S/N and the two level meters sit in **Display**; presets, cutoffs and selectivity sit in **Bandpass filters**.
- A new **Noise blanking** box below them toggles impulse blanking, interference suppression and solar comb tracking without opening their panels.
- Inputs, Bandpass filters and Noise blanking form the left column; Display and Noise filters form the right column.
- The two level meters sit side by side under the S/N bar and share its styling; "after restore/limiter" was dropped from the speaker label.
- The optional time-gate selector sits beside its label, and the bandpass On/Off switch sits in its heading.
- Live audio input starts automatically when selected. **Play / Pause** mutes and unmutes the live stream; **Record / Stop record** sits beside it. The redundant monitor, stop, selection and refresh buttons and the "Load a recording…" status box were removed.
- The default upper cutoff is **3.0 kHz**.
- The IF decoder estimates the IF carrier from the raw USB spectrum (occupied-band edges, 8.5-15.5 kHz) and mixes at it instead of assuming 12 kHz. Sideband is selectable: USB, LSB or Auto (the last explicit choice). LSB uses the upper band edge as the carrier, USB the lower edge. Estimates snap to a 100 Hz grid because radio IFs are round numbers; double-sideband IF uses the band centre.
- The backend version line moved to the bottom, with the copyright notice.
- Removed the listening-mode description, the neural-engine placeholder status and the Input-to-speaker delta readout.
- Impulse blanking defaults to the adaptive v3 algorithm in Casual; Contest still forces the classic zero-lookahead blanker.
- In-band S/N recalibrated: a 2 s 10th-percentile noise floor with ~0.3 s smoothing. Noise-only now reads strongly negative instead of a high positive value.
- Automatic notching also handles a single persistent narrow tone when no comb lattice is present.
- MP4/M4V audio files are accepted.
- Sections are numbered 1-5 with badges; the neural diagnostics panel was removed and the advanced neural settings use one column with a buffer selector.
- The three meters sit in a collapsible **Signal meters** section, closed by default. The spectrum legend no longer states the 0-4 kHz range.
- The Interference suppression box carries a one-line summary (blanking mode, interference, solar state). Solar comb switches the notch stage on when enabled; switching the notch stage off disables solar.
- Conventional and output panels use a single heading; the output controls are arranged in two columns.
- The file position clock sits on the same line as its label, right-aligned.
- The stage buttons are titled **Signal chain · advanced settings**.
- Solar comb tracking fits the lattice phase as well as its spacing, smooths both so it follows drift, requires two agreeing scans before locking, and only accepts lines seen in low-energy frames. Notch depth follows each line's measured prominence.

## Features retained

- Modular receiver chain with conventional noise reduction, live audio/file input, browser real-time audio, and Contest/Casual modes.
- **Auto-off** beside the Quit button sets how many minutes the app may run without an active window before it releases the radio and audio devices and exits. The value is saved in `~/Music/SSB Speech Lab/settings.json`.
- Exact evaluated adaptive blanker v3 (12 ms lookahead) in Casual, plus classic zero-lookahead blanker in Contest; blanking precedes bandpass filtering.
- In-band S/N estimate (~0.3 s, 300-3100 Hz, -30 to +30 dB with 0 dB at centre, 0.1 dB display steps), measured on the filtered signal after blanking, bandpass, notches and enhancement, plus two RMS bars (input and speaker output) with their difference. Noise-only audio reads at the -30 dB floor instead of blanking. Measurement only; these meters never change processing.
- Conventional chain default order is **time-frequency mask → spectral → two-frame Wiener** with strengths mask 25 %, spectral 50 %, Wiener 10 % (suppression level 4); the W5/T30/S65 listening profile and the other presets are unchanged.
- CNN-GRU v7 VAD supported; the checkpoint is distributed separately and is not included in this code repository.
- DPDFNet-8 16 kHz SSB fine-tune in the live engine selector. The 8 kHz variant preserved real SSB but added broadband energy above 2.7 kHz; the pretrained 16 kHz model measured cleaner in that band but muted real SSB, treating the empty 4–8 kHz band as noise. The bundled 16 kHz SSB fine-tune (step 1000, trained on 300–3100 Hz band-limited speech) preserves real SSB and matches the 8 kHz model's word recovery (58.5 vs 58.2 weighted WRR) while keeping the 16 kHz model's clean high band. If the fine-tune file is absent the backend falls back to `dpdfnet8_8khz`; `SSB_LAB_DPDF_MODEL` accepts `auto`, `16k-ssb`, `8k`, `16k`, or an explicit `.onnx` path. RNNoise has been removed from the app: on real-noise speech it doubled WER, and on the validated German QSO it deleted 66 % of words at 100 % mix (WER 86 % vs 41 % unprocessed).

## Conventional chain and meters (v4.2.2)

The conventional chain default is **time-frequency mask → spectral → two-frame Wiener** at 50/25/10 % (suppression level 4). It was selected from the speaker-disjoint evaluation recorded in `experiments/cf3-tuning-20261108/README.md`:

- Order: mask→spectral→multi had the best word-recovery rate across the five development SNRs (53.2 vs 52.6 for spectral→multi→mask, 51.9 for multi→spectral→mask) and won at -5 and 0 dB on both splits.
- Strengths: sweeping each axis at ±0.05 and ±0.10, and a noise-floor study from -10 to +5 dB, found nothing that beat 50/25/10 reliably; every apparent gain failed on a second split or fresh noise seeds.
- The previous experimental SNR-calibrated profile has been **removed**. Its anchors (mask 0.60 at -10 dB, 0.80 at -5 dB) measured 126.9 vs 91.3 WER and far worse word recovery than level 4. The receiver does not estimate SNR for the purpose of changing the chain.

An **in-band S/N estimate** (-30…+30 dB, 0 dB centred, ~0.3 s response, 0.1 dB display steps) sits under the spectrum. It is computed from the processed analyser, so it reflects the signal after blanking, bandpass, notches and the selected enhancement; it reports negative values and the -30 dB floor for noise-only audio instead of blanking. Below it are two RMS bars, input and speaker output, on a -60…0 dBFS scale, with their difference. All are display-only.

## Engine selector (v4.2.2)

The enhancement row is **Off / Conventional / DPDFNet-8**. Off leaves the
receiver filters only, for A/B listening; Conventional runs the measured
mask→spectral→Wiener chain; DPDFNet-8 runs the live neural stream. The 1–10
suppression ladder applies to Conventional; DPDFNet uses the neural mix.

## Noise-only gate (v4.5.2)

The output stage now recognizes a large processed/reference gap (more than
12 dB) as stationary-noise suppression and closes a −30 dB noise-only gate
after 450 ms, even if the energy detector mistakes blower modulation for
speech. The gate reopens in about 12 ms at speech onset. The input/speaker
level matcher is also held at unity while that suppression is active, so it
cannot amplify the suppressed noise back to the input level. On the furnace
recording this reduced the output by about 70 dB in the worklet test, while a
speech-plus-noise test stayed at 2–3.5 dB suppression and did not gate.

## Voice PTT and VOX (v4.5.0)

A compact **Voice transmit** box sits under Inputs. PTT is press-and-hold and
streams the selected computer microphone through the radio's USB audio output
while keying PTT through CI-V/flrig. The microphone selection is remembered in
`settings.json`; the radio output is selected automatically. VOX arms the same
stream and keys on the input envelope, with a sensitivity control from −60 to
−10 dBFS and a 450 ms syllable hold. The service releases PTT on VOX timeout,
page unload, server shutdown, or the 120 s hard limit. A **Tune** button sits
between PTT and VOX, with an **SWR** meter beside it (scale 1, 2, 3, 5, ∞).
Tune starts the ATU tune cycle (CI-V 1C 01) and is highlighted while the tuner
is on or tuning; clicking it again turns the tuner off. The VOX row also has a
narrow RF **Power** slider (0–100 %). Power uses CI-V 14 0A on the IC-7300, the
flrig power level, or Hamlib `RFPOWER`; SWR uses CI-V 15 12, flrig, or Hamlib.
Both controls are shared with the remote page.

## Output boost and distortion guard (v4.4.0)

The output stage applies a **1.5× (about +3.5 dB) boost for conventional
enhancement and a 2.0× (about +6 dB) boost for DPDFNet**, after the
input/speaker level match and before the final safety limiter. Placing it there
raises the audible level without changing receiver gain, suppressor thresholds,
AGC targets or the dry reference. The boost resets to the selected engine's
value when the engine changes. A final analyser and the limiter's
gain-reduction value watch for peak limiting; when either indicates sustained
distortion, the boost steps down in 0.1× increments toward 1× and the RMS
activity line under the meters is replaced by a red, bold automatic-reduction
message. The neural path allows more limiting before stepping down. The red
message clears 5 s after the last automatic reduction and the normal line,
which reports the active boost factor, returns.

The output ALC also restores level lost inside the neural model. Its
suppression taper is 12 dB for conventional but 24 dB with a 0.6 floor for
DPDFNet, so a weak signal attenuated by the model is not left inaudible; the
final limiter handles the added peaks. This is level restoration, not an SNR
estimate.

## Neural blend default (v4.2.1)

DPDFNet-8 runs at **95 % neural / 5 % filtered original** by default; the mix
slider is bounded to 80-100 %. The value comes from a speaker-disjoint ASR
evaluation across -10...+5 dB SNR (insertion-weighted WER): 95 % beat 100 %
(over-suppression raises deletions), 90 % and 85 % (residual noise raises
substitutions and insertions). The slider range was narrowed to keep the control
inside the range where the measurement was taken; the bypass checkbox still
provides a true unprocessed reference.

Neural engines run in the **live preview** path. The offline `/api/process`
helper is conventional-only, so a recorded file must be played through live
preview to hear DPDFNet-8. DPDF packets are fed to the model whole;
the default neural streaming block is **20 ms** (measured best level and
waveform match against the native model path; 30/40 ms trade a little accuracy
for fewer HTTP round trips).

## Neural resampling and model choice (v4.4.0)

`dpdfnet.StreamEnhancer` resamples each `process()` chunk with
`librosa.resample`, which has no state across calls. At 20 ms packets that puts
a conversion discontinuity every packet. The app now wraps the model in a
stateful 255-tap Kaiser FIR: 48 kHz is low-passed and decimated to the model's
native rate, the model runs without its own resampling, and its output is
zero-stuffed, filtered and returned to 48 kHz. The filter keeps more than
40 dB of stopband rejection, so raw high-frequency energy cannot fold into the
model band when the shared bandpass is off; its group delay is about 2.7 ms in
each direction. On clean speech this cut the 16 kHz waveform error from 9.8 ms
to 7.2 ms RMS and removed the remaining added energy above 4 kHz; the 8 kHz
variant lost its 4–8 kHz resampling images as well.

The 8 kHz variant was re-evaluated with the same stateful path. It preserved
real SSB but its 3–4 kHz band still added energy. The original 16 kHz
comparison used clean, band-limited LibriSpeech plus stationary noise; the
pretrained 16 kHz checkpoint later proved to mute real SSB (the validated
German QSO and three other QSO recordings fell to −95…−101 dBFS), because the
empty 4–8 kHz band is out of its training distribution. The bundled 16 kHz SSB
fine-tune (step 1000) was trained on 300–3100 Hz band-limited speech and does
not mute: it preserves the real QSOs and streams at 58.5 weighted WRR versus
58.2 for the 8 kHz model. The real-time factors are 0.191 for 8 kHz and 0.221
for 16 kHz, both well inside real time. See `TEST_RESULTS_4.5.8.md` for the
streamed measurements and the `SSB_LAB_DPDF_MODEL` fallback switch.

## Contest mode and neural latency (v4.2.2)

Contest is no longer conventional-only. When DPDFNet-8 is the selected engine,
Contest keeps it and switches the playback/jitter buffer from the casual 120 ms
to **60 ms**, with 20 ms packets. On this Mac that measured about **70–75 ms**
estimated end-to-end; casual reported ~135 ms. The model's algorithmic lookahead
is fixed, so the buffer is the controllable part. 80 ms and larger buffers are
selectable as more conservative fallbacks if a machine or input device shows
dropouts. Changing only the buffer reuses the running model; changing the packet
size rebuilds it. Returning to Casual restores the previous engine, buffer, and
packet size.

Contest no longer skips conventional suppression. With the conventional engine,
the ordered spectral/mask/multi-frame chain and the optional time gate run in a
**1024-sample STFT (21 ms)** instead of the casual 2048-sample window (43 ms).
Bandpass, blanking and notching remain zero-latency in the shared front end.
Measured DSP latency in Contest is 21 ms; with typical browser output latency the
input-to-speaker estimate stays below 50 ms. If every conventional stage is
switched off, Contest returns to the zero-delay fast path.

## Files and maintenance

`app.py` only starts the server. All behaviour lives in the packages under `ssb/`: `server/` (transport and access), `interface/` (page, remote bridge, monitor), `audio/` (capture, recordings, imports, output stage), `radio/` and `radio/ic7300/` (rig ownership, CI-V, IF demodulation), `suppression/cf/` (conventional live and offline processing), `suppression/neural/` (neural engines and VAD), `interference/` (blankers and notch front end) and `digital/` (digital modes). Each package registers its own HTTP routes and assets. The generated bundles in `worklets/` must be retained because browsers load them directly; they are verified or regenerated with `.venv/bin/python build_worklets.py --check` or `.venv/bin/python build_worklets.py`. See `ARCHITECTURE.md` for the ownership rules and `PIPELINE.md` for the processing design.

The evaluation datasets, development tests, historical launchers, retired diagnostic scripts and old release documentation are **not** included in this end-user package. This cleanup does not change DSP processing algorithms. External testing on radio audio hardware and true round-trip latency measurement remain necessary.
