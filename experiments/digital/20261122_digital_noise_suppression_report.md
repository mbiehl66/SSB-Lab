# SSB Lab digital PSK/RTTY decoders × noise suppressors: measured evaluation

**Experiment date:** 2026-11-22 UTC. **Code:** [draft PR #24](https://github.com/mbiehl66/SSB-Lab/pull/24). **Production impact:** zero; no changes merged or enabled in live audio pipeline.

## Executive interpretation (pilot results, not final filter tuning)

1. The **speech-trained neural enhancers substantially damage digital-mode text** in the known-text benchmark. Keep digital receivers on an audio path that bypasses RNNoise and DPDFNet speech enhancement. This conclusion is about the pretrained RNNoise and current DPDFNet-8 configuration **only**; it does not evaluate the user's separate DPDFNet-2 ONNX weights or an absent radio-trained RNNoise model.
2. **Causal digital-band filters** sometimes improve errors, at very low computational cost; a fixed 1030-Hz notch sometimes helps BPSK31/QPSK31 but dramatically harms BPSK63/QPSK63, so it must not be a generic PSK-mode default. The notch is tuned to the artificially injected strong station, not automatically detected from real traffic.
3. Conventional **speech-oriented** spectral subtraction, estimated soft mask and multi-frame Wiener have inconsistent modest benefit, and the existing SSB Lab implementation \`broadband_chain.run_chain()\` is currently an **offline STFT prototype**. It must not be presented as a validated continuous low-latency receiver DSP block.
4. **RTTY's false-character problem persists with all suppression filters.** Fix DCD/carrier validity and framing separately; selecting a filter on lowest aggregate CER alone worsens noise-only false characters in some conditions.
5. Already readable **uploaded real digital recordings** do not benefit appreciably from any tested filter. Exact independent reference transcripts were not available for most of these on-air clips; do not invent CER.

## Modem/filter setup

The actual staged receivers in SSB Lab were used: BPSK31/63 = stateful 65-tap Kaiser0.55 receiver FIR; QPSK31/63 = no-audio-buffer 24-symbol code-aware carrier tracker + 32-symbol maximum, 16-symbol minimum survivor-consensus Viterbi; RTTY = corrected pydigi start/stop framing 45.45 baud, 170-Hz shift. The previously identified pydigi PhaseAFC feedback bug remains disabled. All receivers retain state across 4096-sample input blocks. The production decoder settings were not changed.

Sixteen preprocessor profiles: raw, causal wide/target/tight SOS bandpass, fixed 1030-Hz IIR notch and bandpass+notch, two spectral strengths, two estimated-mask strengths, two multi-frame Wiener strengths, and four re-orderable suppressor combinations. Each was applied to two known-text project-modulated message/noise seeds and seven signal conditions (clean, −10dB 200–3500Hz Gaussian, 0dB Gaussian +12dB deterministic QSB, recorded W6IWI HF at −10dB, recorded HF at0dB+QSB, stronger nearby station without/with QSB), plus two noise-only controls. **1,280 trial rows**; [successful 16-job main run](https://github.com/mbiehl66/SSB-Lab/actions/runs/44981870042). The source HF WAV is [W6IWI March 2022](https://w6iwi.org/rtty/audio/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav), SHA256 \`2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6\`, with **on-air transmissions**, NOT noise-only.

**Audio-band SNR** is measured pre-QSB in the 200–3500 Hz audio passband and is **not Eb/N0 or calibrated receiver SNR**.

### Original two-seed profile-selection pilot

Mean CER averaged over **14 known-text conditions per modem**, including severe adjacent interferer cases. Do not infer any frequency-of-occurrence weighting or statistical significance. **The best column is optimistically selected on this same pilot** and must be checked in the predeclared independent-seed test.

| Mode | Raw mean CER | Best causal FIR/IIR mean CER (profile) | Best offline speech STFT mean CER (profile) |
|---|---:|---:|---:|
| BPSK31 | 14.39% | 10.85% (target band +1030-Hz notch) | 10.52% (mask .55) |
| BPSK63 | 32.14% | 31.96% (target band) | 31.50% (multi-frame .35 +mask .35) |
| QPSK31 | 27.74% | 22.61% (target band +1030-Hz notch) | 25.26% (spectral .25) |
| QPSK63 | 33.44% | 29.65% (tight band) | 30.45% (multi-frame .25) |
| RTTY | 55.58% | 51.79% (target band +1030-Hz notch) | 51.79% (multi-frame .25) |

The dedicated notch gave mean CER **50.67% for BPSK63** and **62.63% for QPSK63**, i.e. severe regressions relative to their respective raw **32.14% and 33.44%**. This explains why the notch cannot be enabled generically even when it helped BPSK31/QPSK31 in the same pilot.

In the two noise-only controls (12s total), RTTY emitted 24 false characters raw, 32 with bandpass+notch, 23 with multi-frame Wiener. Stronger spectral filtering reduced some spurious characters but worsened true CER to 65.40%.

Source files for every row: [BPSK31 causal](20261122_suppression_BPSK31_causal.json), [BPSK31 single](20261122_suppression_BPSK31_single.json), [BPSK31 combinations](20261122_suppression_BPSK31_combo.json); analogously for BPSK63, QPSK31, QPSK63, RTTY using \`20261122_suppression_<MODE>_<GROUP>.json\`.

## Neural speech denoisers (actual app streaming backends)

[Six completed neural jobs](https://github.com/mbiehl66/SSB-Lab/actions/runs/44982146702): 2 messages, 4 known-target conditions = 8 reference comparisons per mode and engine; each output tested with raw and actual app \`neural_stream.StreamBackend\`. 20ms packet streaming model audio is processed through the same digital decoder. **This subset was different from the 14-condition conventional pilot**, so compare rows within each neural experiment, not raw values across matrices.

| Tested mode | Raw CER | RNNoise pretrained CER | DPDFNet-8 speech CER |
|---|---:|---:|---:|
| BPSK31 | 0.87% | 44.34% | 47.45% |
| QPSK31 | 0% | **100%** | 52.56% |
| RTTY | 19.53% | 98.44% | 87.11% |

These neural models introduced serious errors even in clean signals. The application's RNNoise *radio-trained* option requires external weights and was not available; the user-uploaded \`dpdfnet2_8khz(1).onnx\` is **DPDFNet-2**, not the app-configured DPDFNet-8 tested here. No inference about that exact DPDFNet-2 checkpoint is supported.

[Neural BPSK31 RNNoise](20261122_neural_BPSK31_rnnoise.json), [QPSK31 RNNoise](20261122_neural_QPSK31_rnnoise.json), [RTTY RNNoise](20261122_neural_RTTY_rnnoise.json); DPDFNet equivalents use \`_dpdfnet.json\`.

## Independent recorded PSK/RTTY audio — original uploaded files byte verified

The four files are public-source **byte-identical to user's uploads** per SHA verification. [Four successful real-audio jobs](https://github.com/mbiehl66/SSB-Lab/actions/runs/44981911080). The real on-air clips lack a complete transmitted transcript: results are excerpts and known phrase counts, **not CER**.

- <https://freesound.org/people/cydon/sounds/168767/> BPSK63 LQ MP3 SHA \`5f90836629858d3871b54c299417b4f5da11c7bbc1466efff20d07d77f22295b\`: all 9 profiles decoded identically, **314 characters** and **3 exact occurrences** each of \`THE QUICK BROWN FOX\` and \`JUMPS OVER THE LAZY DOG\`.
- <https://multipsk.fr/P-Q.zip> SHA \`6800de10946f5774d8a74971a412898aeb5c9757e5c5b401f03d073a882d02ee\`: QPSK31 raw 165 decoded characters, filtered variants 164–167, similar readable excerpts; QPSK63 raw 341, mild spectral/mask 341, tight band 337, notch 330. No exact-text CER.
- <https://w6iwi.org/rtty/audio/websdr_recording_2024-04-15T23_12_30Z_14089.1kHz.wav> SHA \`293b3cf6d82410f46ca028f9fe66351fc659fb4e3ad6ccaf5d864cc4ccc52027\`: an on-air 75s section raw decoded 4 full \`TEST DE W6IWI\` headers and 2 framing errors, same 4 headers for bandpass/mask; combined spectral+mask recovered only 3.

Permanent rows: [BPSK63](20261122_real_uploaded_filtered_BPSK63.json), [QPSK31](20261122_real_uploaded_filtered_QPSK31.json), [QPSK63](20261122_real_uploaded_filtered_QPSK63.json), [RTTY](20261122_real_uploaded_filtered_RTTY.json).

## Six-seed independent profile holdout

**Frozen before running:** 4 profiles per mode (raw, two causal candidates, one offline speech-stage candidate) evaluated against **six new messages/noise seeds**, alternate recorded-HF windows and randomized smooth amplitude fades (not sinusoidal). 48 known-text conditions per profile +6 noise-only controls =216 rows per mode; total **1,080 trial rows** if all five jobs succeed. Paired mean CER differences relative to raw are bootstrapped by **six seed clusters** (4,000 percentile resamples), not by treating 48 correlated tests as independent. Uncertainty remains substantial with only six clusters and same-project TX.

[Heldout CI run](https://github.com/mbiehl66/SSB-Lab/actions/runs/44982422723).

### RTTY completed

| Profile | Mean CER across 48 heldout known-text conditions | False characters in 36s Gaussian-only |
|---|---:|---:|
| Raw | 46.14% | 76 |
| Causal target-band pass | 45.47% | 84 |
| Causal target-band plus fixed notch | 44.79% | 89 |
| Offline multi-frame Wiener .25 | 45.71% | 84 |

Paired improvement from raw: bandpass **0.674 CER percentage points**, bootstrap 95% CI for paired difference **−1.348 to −0.061 points**; bandpass+notch **1.348 percentage points**, CI **−3.002 to +0.858**, thus no reliable proof of positive improvement, and an increase in spurious outputs. Filtering does **not** solve RTTY carrier validity/framing. [All 216 heldout RTTY rows](20261122_heldout_suppression_RTTY.json).

### Full five-mode independent-seed heldout results (all jobs successful)

Pre-declared four-profile comparisons each use 6 new seeds ×8 conditions =48 known-text outcomes per profile plus 36 seconds of AWGN-only input. Mean CER differences and paired 95% percentile bootstrap intervals reflect seed-cluster resampling (only 6 independent clusters); intervals are descriptive, not conclusive.

| Mode/profile | Raw CER | Filtered CER | Filter minus raw (percentage points) | Bootstrap 95% CI for difference |
|---|---:|---:|---:|---|
| **BPSK31 causal target band +1030-Hz notch** | 14.40% | **12.74%** | −1.66 (better) | [−2.84, −0.34] |
| BPSK31 tight causal | 14.40% | 15.34% | +0.95 (worse) | [+0.18, +1.70] |
| BPSK31 offline mask .55 | 14.40% | **12.88%** | −1.52 (better) | [−2.27, −0.91] |
| BPSK63 target-band causal | 30.44% | 30.89% | +0.45 (worse) | [+0.05, +1.00] |
| BPSK63 tight causal | 30.44% | 31.52% | +1.09 (worse) | [+0.19, +1.95] |
| BPSK63 multi-frame + mask (offline) | 30.44% | 30.79% | +0.36 (worse) | [+0.18, +0.49] |
| QPSK31 tight causal | 25.62% | 25.23% | −0.39 (better) | [−2.09, +1.18] |
| QPSK31 target band +1030-Hz notch | 25.62% | 23.82% | −1.80 (better) | [−3.75, +0.36] |
| QPSK31 spectral .25 (offline) | 25.62% | 25.89% | +0.27 (worse) | [−0.14, +0.63] |
| QPSK63 tight causal | 30.76% | 29.64% | −1.12 (better) | [−1.92, −0.32] |
| QPSK63 multi-frame .25 (offline) | 30.76% | 30.67% | −0.09 | [−0.63, +0.32] |
| QPSK63 mask .25 (offline) | 30.76% | 30.81% | +0.04 | [−0.45, +0.45] |

**Interpretation:** BPSK31's selected fixed +30Hz notch improves paired CER in the heldout matrix because it rejects an **artificially constructed adjacent digital carrier at exactly that offset**, but it **harms non-adjacent Gaussian noise**: at −10dB injected audio SNR, its BPSK31 CER rises from 1.80% raw to 5.06%. The +30Hz notch is not a universal or automatic setting; an independent spectral interferer locator and robust gating are required. The offline BPSK31 soft mask .55 also improved paired CER on these seeds, but it cannot be deployed as a live filter without converting/validating its STFT processing and end-to-end delay.

Holdout reverses the tiny BPSK63 pilot gains and favors leaving its dedicated internal Kaiser filter alone. The QPSK63 *additional tight causal passband* is the only reasonably consistent modest additional gain among these; QPSK31's notch gain is concentrated near exactly the injected +30Hz interferer and is uncertain overall. The QPSK31 notch also worsened certain Gaussian-noise cases. None of the received QPSK noise-only controls emitted false characters in these short trials; this is not proof of long-duration DCD reliability.

- [BPSK63 heldout 216 rows](20261122_heldout_suppression_BPSK63.json)
- [QPSK31 heldout 216 rows](20261122_heldout_suppression_QPSK31.json)
- [QPSK63 heldout 216 rows](20261122_heldout_suppression_QPSK63.json)
- [BPSK31 heldout 216 rows](20261122_heldout_suppression_BPSK31.json)

## Mode-specific engineering decision after all five heldout jobs

**All five holdout jobs concluded successfully:** [run 44982422723](https://github.com/mbiehl66/SSB-Lab/actions/runs/44982422723) archived **1,080 raw trial rows**. These five holdouts, the 1,280-row profile-selection pilot, the 36 on-air filter comparisons and 96 neural trials total **2,492 measured trial rows** in GitHub. Four modes with zero noise-only false output in the brief controls; RTTY has severe noise-only spurious output.

**Mode-selection summary (deployed defaults remain untouched):**

| Digital modem variant | Normal receiver input recommendation | Conditionally useful additional filter | Main issue |
|---|---|---|---|
| BPSK31 | Raw audio + existing 65-tap Kaiser | Causal notch if a *specific* nearby interferer at a known offset is detected; otherwise off | Gaussian-noise CER deteriorates with fixed notch |
| BPSK63 | Raw audio + existing 65-tap Kaiser | None consistently beneficial | QRM resistance, especially near strong same-mode station |
| QPSK31 | Raw audio + existing tracker/FEC | Targeted notch under detected narrowband QRM, not blanket default | +30Hz strong station and fades remain difficult |
| QPSK63 | Raw audio + optional tight causal bandpass, measured modest improvement | Tight causal bandpass candidate; verify with independent external modem | Strong adjacent QRM remains difficult |
| RTTY 45.45 | Raw direct device audio; optional ordinary bandpass pending DCD fixes | More complex suppression not justified | Carrier detection / 76 false noise-only chars in 36s raw |

**Speech denoisers should not be placed upstream of PSK/RTTY decoders**. Keep the direct device audio tap. BPSK/QPSK already have their own stateful symbol filtering and QPSK error correction; avoid noise-removal stages that distort phase or frequency modulation. Causal bandpass may sometimes be appropriate around the selected carrier, but evaluate its effect on adjacent conditions and acquisition. Fixed notches only for *identified* narrowband interference and never as global default. RTTY priority remains correct DCD/noise-only false-character rejection and framing.

Not done in this experiment: live IC-7300 hardware input (not accessible remotely), independent known-text external-modem interoperability, user-uploaded furnace/solar MP4 mixing (local only, not transferred to CI), exact user DPDFNet-2 ONNX checkpoint and user-trained RNNoise weights, Mac 2048-sample audio callback CPU/overrun verification. Do not claim those tests ran.

**Results finalized for this pilot, with all 5 heldout jobs successful. Nothing merged into main.** Draft PR24 contains methods/results, not production changes. CI timings on Ubuntu/GitHub runners do not guarantee Mac live audio callback behavior.
