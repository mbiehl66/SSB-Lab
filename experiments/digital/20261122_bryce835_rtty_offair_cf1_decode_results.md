# Actual off-air RTTY validation: five Bryce835-derived WAVs, 51-Hz competing pair

**Date:** 2026-11-22. **Status:** measured locally; experimental receiver **NOT READY for contest production**. Applies to branch \`feature/rtty-contest-locked-pair-cf1-20261122\`.

## Provenance and execution

User supplied original \`RTTY on 3587.0kHz.wav by Bryce835(1).mp3\` (278.64 s, mono, 8 kHz, lossy MP3). From the prior preparation step we used the exact five seven-second 48 kHz WAVs in \`rtty_offair_51hz_validation_pack.zip\`: the isolated wanted station from source 242–249 s centred ~1854.98 Hz, the adjacent station from source 2.1–9.1 s centred ~1905.89 Hz, and synthetic **simultaneous** mixes of these two genuinely off-air transmissions with the adjacent station −6, 0 and +6 dB relative to wanted RMS. **The 50.91-Hz pair was not simultaneous in the source recording.**

Tested with a local faithful Python transcription of the branch's staged \`StreamingRTTY\` / \`RTTYDecoder\` (45.45 baud, 170 Hz shift, US-TTY, AFC disabled) and its noise-aware \`ContestRttyStream\` / \`MarkPreambleGuard\`, processing 4096-sample decoder chunks.

Conventional CF1: multi-frame .02, mask .18, spectral .28, order multi→mask→spectral, plus bandpass **1674.98–2034.98 Hz** centred 1854.98 Hz (not the 820–1180 Hz synthetic-test setting). Worklet code came from the *available* \`SSB_Speech_Lab_v4_2_0_Complete_Clean.zip\` local bundle, executed in a Node VM at 48 kHz in 128-sample quanta. **It is not byte-identical to the more recent repository worklet on the feature branch.** Spectral-notch, neural, blanker and gate options were off. Audio was padded by ~0.65 s to flush DSP output.

The local output archive \`rtty_cf1_offair_processed_results.zip\` contains all five CF1-processed WAVs, complete raw/bandpass-only/CF1 decoding JSON, per-sample decoder diagnostics, and README. It was made available in this conversation; its location cannot be inferred as a public GitHub URL.

## CF1 + tuned bandpass + operator-selected contest guard

The isolated wanted-station output (at 1854.98 Hz) is \` CQ WAE DE NA2NY NA2NY CQ\`, which is plausible and stable. We **do not** have independently checked ground-truth text; the following edit distances are *against this isolated decoder output* and **must not be reported as actual CER or WER**.

| Input | Contest guard emitted | Edit distance from isolated wanted output (25 characters) | Acquired/rejected bursts |
|---|---|---:|---|
| Isolated wanted ~1855 Hz | \` CQ WAE DE NA2NY NA2NY CQ\` | 0 | 1 accepted, 0 rejected |
| Isolated adjacent ~1906 Hz, receiver kept at 1855 Hz | empty | 25 | 0 accepted, 1 rejected |
| Mix, neighbor 6 dB weaker | \`M CQ WAE DE NA2NY NAOES\nX\r\` | 7 | 1 accepted, 0 rejected |
| Mix, equal RMS | \`M CQ WABE NA3SLXT\` | 16 | 1 accepted, 0 rejected |
| Mix, neighbor 6 dB stronger | \`VXWUWH\nO 599,11036\n3S\` | 23 | 1 accepted, 0 rejected |

The +6 dB mixture contains the **\`599,110\` pattern** associated with the *neighboring* station's independently recovered message; this is a direct warning of mixed/cross-station text contamination, even though the fixed selected centre and 170-Hz tone spacing never changed. The guard was accepted once at burst onset and did not separate the two simultaneous incoming streams.

## Control: decoder without guard, and tuning to the actual adjacent station

The **unguarded** modem alone received the isolated wanted text at 1855 Hz (\`9 CQ WAE DE NA2NY NA2NY CQ\` with CF1) and the isolated adjacent station when deliberately retuned to 1905.89 Hz (\`CPV W0HRO 599 110 110 AA3SKOBBY\` with CF1). This confirms both sources contain independently decodable RTTY and the carrier labels are appropriately located.

**Critical failure of the preamble detector:** With the contest guard enabled and the decoder tuned **correctly to the adjacent 1905.89-Hz station**, the decoder emitted **no text and rejected its burst**. The initial observed MARK estimate was around **1826.66 Hz**, whereas the selected nominal MARK is 1820.89 Hz, exceeding the fixed ±2.5 Hz allowed deviation. This recording excerpt does not provide a clean long MARK preamble at its start. A real off-air recording can start in the middle of a transmitted character. Therefore the guard has poor acquisition availability even at the *correct* frequency.

Both bandpass-only and CF1 runs retain the same broad behavior. CF1 does **not** demonstrate improved simultaneous-station separation on this holdout: the guarded CF1 relative distances at −6/0/+6 dB are **7, 16, 23**, versus guarded bandpass-only **7, 14, 24**. These distances have no independent error-ground-truth interpretation.

## Implication and release gate

The prior 44/44 synthetic A→B→A tests assumed an explicit 300-ms MARK preamble and 350-ms gap and passed. That finding remains true for **those** signals but is **not sufficient to claim competition-ready decode**. This first actual off-air test demonstrates BOTH (a) false rejection of a valid station on initial acquisition when the preamble is absent/clipped, and (b) leakage/mixing of simultaneously received nearby stations even after a valid target preamble.

Next algorithm work: (1) establish independent dual-tone pair coherence for acquisition and detect valid Baudot framing mid-stream without a mandatory preamble, while still avoiding spurious lock transfer; (2) lock channel identity per burst, not on longest/strongest spectral line; (3) measure short-gap/continuous-noise reacquisition and co-channel contamination using independently annotated real contest recordings, and benchmark against fldigi/GRITTY. Do not silently relabel surrogate character edit distance as CER.

**Main branch unchanged.**
