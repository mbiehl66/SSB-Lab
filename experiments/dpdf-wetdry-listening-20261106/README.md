# SSB Lab — interactive wet/dry listening study (6 November 2026)

**Purpose:** Test the listener's observation that DPDF suppression above 15 dB at −5 dB SNR removes consonants. The player blends the *unchanged original noisy input* with the *existing 15/20/25/30/35 dB post-model DPDF outputs*; conventional-only and CF→DPDF comparator tracks are retained.

## Player

The fully offline playable dataset is attached to the ChatGPT IF Audio Processing conversation as **`SSB_DPDF_WetDry_Slider_20261106.zip`** (32 MB). Extract the ZIP and open `SSB_WetDry_Listening_20261106/index.html`. The accompanying `packs/` directory contains six JavaScript-embedded audio sets so that Web Audio can decode the files locally without requiring a server or browser network access.

The browser player uses a shared clock and two sample-aligned AudioBufferSources:

```text
output[n] = (1 − wet_fraction) × original_noisy[n]
            + wet_fraction × processed[n]
```

The wet/dry slider is continuously variable in increments of one percentage point; a 12-ms smoothed gain change prevents slider clicks. When switching processing methods during playback, a short crossfade preserves approximate position. Raw and processed tracks are the same 16 kHz, mono, PCM16 frame length and are not gain-normalized.

Audio provenance: **`SSB_Latest_Listening_Tests_20261106.zip`**. Six matched cases: speakers 3170 and 3536 × −5, 0, +5 dB SNR. Fifty-two existing processed/original recordings, 22.010 s or 22.495 s. No new model inference or training was performed. Audio SHA-256 and sample-level equivalence to the original FLAC files were checked.

## Rebuilding

With Python, `numpy`, `soundfile`, and the original listening ZIP:

```bash
python build_wetdry.py --source SSB_Latest_Listening_Tests_20261106.zip \
  --output SSB_WetDry_Listening_20261106
```

[Generator](build_wetdry.py) · [Offline player HTML template](index_template.html).

The individual audio packs are deliberately **not** committed to GitHub, consistent with SSB Lab's existing exclusion of audio binaries.

## Empirical scope

This is **a perceptual listening experiment**, not a WER test of the new mixed signals. A wet/dry blend may restore consonant energy from the original noisy audio, while also restoring receiver hiss. The previously agreed maximum acceptable **3 absolute percentage-point WER deterioration** must be assessed with independently scored mixed audio before changing any production preset. Live SSB Lab settings remain unchanged.
