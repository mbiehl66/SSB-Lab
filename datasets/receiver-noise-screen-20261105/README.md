# New 90-second SSB receiver capture — 2026-11-05

**Status: candidate noise-only segments, pending manual listening approval.** This comes from the user-supplied `ScreenRecording_11-05-2026 23-37-48_1.mov`, with SHA-256 `51b4cfbc562ca8ba12bcca792d7994b08e16ac6c7de5c95f430044214d3da963`. Source audio is AAC at 44.1 kHz with two identical channels. The source video itself contains only a narrow unrelated screen strip; no receiver-frequency or mode metadata was verified.

The audio is 89.86 seconds. Automatic ASR speech gating and visual spectrogram screening indicate:

| Region, original timestamp | Interpreted content | Status |
|---|---|---|
| 2.0–28.0 s | Broadband receiver hiss candidate A | **Unverified speech-free** |
| 30.0–67.0 s | Speech plus receiver hiss; voiced section around 33–65 s | Real speech listening only |
| 68.0–87.0 s | Broadband receiver hiss candidate B | **Unverified speech-free** |

The real-speech reference transcript is **unknown**. Transcripts returned by Faster-Whisper are diagnostic hypotheses only; **not WER** and not reliable ground truth.

The hiss portions have very similar spectral profiles: 300–2700 Hz PSD standard deviation across frequency bins 0.91 and 1.01 dB, respectively (using 2048-point Welch estimates on decoded 16 kHz audio); RMS approximately −28.9 dBFS each. Speech-plus-noise 33–65 s has 2.28 dB spectral spread. These are *spectral* descriptors, not proof of speech-free conditions, and do not establish equal SNR or independence. Both candidates are from **one** receiver session.

An offline listening review and full processed comparisons are attached to the IF Audio Processing conversation as `SSB_Real_Receiver_Noise_Review_20261105.zip`. Binary audio is **not committed to GitHub**, consistent with the repository's established audio exclusion policy.

## Processing used for listening review

The original AAC audio was decoded to stereo PCM16 at 16 kHz, then collapsed to mono because the channels were sample-for-sample equal. Extracted audio was not gain normalized, blanked, or subjected to an additional receiver bandpass.

The full continuous audio (not a fresh 30 s segment) was processed through the original 8 kHz DPDFNet-2 ONNX checkpoint; processing included measured 40 ms delay alignment and an *experimental* 20 dB post-model magnitude floor. Conventional Wiener→mask→spectral paths were evaluated with both W/M/S 0/10/45 and 5/30/65 in the offline Python prototype, independently and before DPDF. The speech section was then taken from 30–67 s, preserving neural warm-up context. No claim of perceptual superiority is established without listening or a transcript.

## Controlled test protocol

After listening approval, mix these *original receiver noise tracks* with previously unused LibriSpeech voices, passband-filtering clean speech once (e.g. 250–2850 Hz for 2.7-kHz simulated SSB). **Do not re-filter the already receiver-filtered noise**. Rescale noise to an exact SNR on the *scored speech*, allow 10 seconds for warm-up, and compare unfiltered, CF only, direct DPDF and CF→DPDF at fixed settings. Retain all ASR errors and word-level transcripts. Neither candidate noise region constitutes a new independent receiver/site; a second WebSDR site/session is still necessary to evaluate cross-source robustness.

Recreate the original unfiltered extraction with [extract_regions.py](extract_regions.py) and the source SHA-256. The associated experiment uses [the existing bandwidth benchmark code](../../experiments/ssb-bandwidth-robustness-20261105/).
