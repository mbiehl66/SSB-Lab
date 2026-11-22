# Preamble-free RTTY pair/frame experiment against Bryce835 off-air recordings

**2026-11-22 — development/validation only, not production.** Feature branch:
\`feature/rtty-contest-locked-pair-cf1-20261122\`. Main unchanged.

## Question

The previous \`ContestRttyStream\` required a clean 220-ms MARK preamble and correctly rejected neighboring synthetic transmissions, but falsely rejected a legitimate off-air station when tuned to its own frequency. Does acquiring from a **coherent 170-Hz tone pair plus correctly framed Baudot** work better without assuming a preamble? And does it help at 50.91-Hz adjacent-station separation?

## Implemented in branch

- New, separately selectable UI/API mode \`rtty_pair\`. The preamble-dependent \`rtty\` remains available for A/B comparison; \`rtty_fldigi\` remains the external fallback.
- \`ssb/digital/rtty_pair_frame.py\`: one fixed operator-selected mark/space pair, no AFC or automatic retuning; 1-second running spectral estimator refreshed every 250 ms; competing 170-Hz pairs searched at ±25–65 Hz audio-centre offsets, excluding nearer offsets that were confounded by RTTY modulation sidebands in the pilot; require **≥3 valid Baudot frames**, spectral pair advantage of **≥3 dB** and pair/noise proxy **≥13 dB** before releasing delayed text; ~500-ms delayed character output.
- Narrower **30-Hz 2-pole** complex-baseband detector filters inside the staged decoder versus its existing 60-Hz detector. It retains the 170-Hz mark/space separation and 45.45-baud framing.
- The experimental mode shares the already chosen RTTY **CF1** default (multi .02 → mask .18 → spectral .28) and a 360-Hz bandpass centred on the selected tone pair. Other RTTY modes retain their original decoder behavior.
- New \`tests/test_rtty_pair_frame.py\` tests the clean signal, adjacent-only rejection, clipped-start acquisition, fixed 170-Hz pair and synthetic A→B→A reacquisition, including 30-/50-Hz offsets.

This is an **experimental pair-power proxy**, not a mathematical guarantee that observed mark and space belong to the same station, nor a full joint demodulator for two simultaneous RTTY senders. The 30-Hz detector and 25-Hz search exclusion require independent replication.

## Independent off-air validation

Original user supplied Bryce835 3587-kHz RTTY recording. From it, two *different times* were sampled: a wanted station centred ~1854.98 Hz, and another station centred ~1905.89 Hz. They are **50.91 Hz apart**, but **not simultaneous in the original recording**. Reproducible synthetic overlaps of their *genuine recorded off-air waveforms* were created at neighbor relative powers −6/0/+6 dB. All five are 7-second, 48kHz WAVs in user-delivered \`rtty_offair_51hz_validation_pack.zip\`.

For the current 5-file comparison, both guards used the **same preprocessed audio** from the local bundled v4.2 conventional worklet, 128-sample quanta, CF1 multi .02/mask .18/spectral .28 (multi→mask→spectral), with a 4-pole 360-Hz bandpass at **1674.98–2034.98 Hz**. Neither neural nor additional time gate, blanker or automatic notch was applied. **Limitation**: that worklet is the locally supplied v4.2 bundle, **not byte-identical to the latest GitHub feature-branch worklet**, and the full uploaded MP3 has not yet been decoded in a live macOS audio pipeline.

The reference below is the *isolated wanted waveform's own decoded text* \` CQ WAE DE NA2NY NA2NY CQ\` (25 characters). This is **NOT independently verified ground truth**. Levenshtein distance to that reference is **not CER or WER**.

| Input / selected receiver centre | Prior preamble guard | New pair/frame guard | Old→new distance to isolated wanted text |
|---|---|---|---|
| Wanted only, centre 1854.98 Hz | \` CQ WAE DE NA2NY NA2NY CQ\` | Same | **0→0** |
| Neighbor only, receiver left at 1854.98 Hz | Empty | Empty | Both properly suppress |
| Neighbor only, receiver deliberately retuned to 1905.89 Hz | **Empty, incorrectly rejected** | \`V W0HRO 599 10 110 AA3SK\` | Not applicable; legitimate exchange now decoded |
| Both mixed, neighbor −6 dB | \`M CQ WAE DE NA2NY NAOES\nX\r\` | \` CQ WAE DE NA2NY NA\n/\` | **7→6** |
| Both mixed, neighbor 0 dB | \`M CQ WABE NA3SLXT\` | \`  NANAL\` | **16→19**; decoder abstains more |
| Both mixed, neighbor +6 dB | \`VXWUWH\nO 599,11036\n3S\` | \`L NL\` | **23→23**; considerable abstention, some stray text |

**Findings:**

1. **Acquisition fix:** A valid off-air station lacking the required opening MARK can be decoded at the selected centre. The new decoder also retains the complete isolated wanted message and excludes a neighbor-only transmission at the wrong centre.
2. **Mixture caveat:** At a 50.91-Hz separation, the weaker neighbor is somewhat better tolerated, but equally strong and stronger simultaneous transmissions are not correctly separated. Output suppression reduces misattribution but sacrifices the wanted transmission. Some spurious text remains at +6 dB.
3. **No quantified CER:** The two recovered callsign fragments are plausible, not manually confirmed. Decoding accuracy against reference transcription cannot yet be computed.
4. **Dataset caveat:** Five related clips, derived from a single MP3 and one synthetic mix construction, do not establish population-level performance over contest conditions. 5–20-Hz offsets, weak signals, rapidly drifting tones and varying inter-burst gaps remain unvalidated by this real-audio exercise.

## Reproducibility and next steps

Source files: \`rtty_pair_frame_offair_results.zip\` (delivered in ChatGPT) includes \`comparison.csv\`, \`comparison.json\`, \`README.md\`, and the local benchmark script. No audio is duplicated, since the original five WAVs were already delivered in \`rtty_offair_51hz_validation_pack.zip\`. The new app code resides in \`ssb/digital/rtty_pair_frame.py\`.

The new class's accumulated \`frames_seen >= 3\` framing gate is a *lifetime*, not rolling, count; longer observations with noise require temporal frame-rate checks and a calibrated DCD rather than treating historical framing as current identity. Preserve the legacy decoder and **do not merge \`rtty_pair\` into \`main\` as a production default** until on-air side-by-side fldigi benchmarking and independent manual transcription.
