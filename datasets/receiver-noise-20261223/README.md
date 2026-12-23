# Receiver noise recordings — 2026-12-23

Three user-supplied audio recordings, preserved as original WAVs and divided into contiguous, non-overlapping PCM excerpts. All are mono 16 kHz signed PCM16. Labels reproduce the supplied descriptions and are provisional. There is no verified speech-free ground truth.

| Source ID | Duration | Intended use |
|---|---:|---|
| af_furnace | 103.744 s | Furnace-labelled noise candidate, including changing levels. Inspect before using as isolated noise. |
| af_noise | 27.520 s | Unspecified AF noise candidate. Source mechanism unverified. |
| af_40m_mixed | 62.699 s | 40 m solar/furnace/voice-labelled mixed recording. Use for qualitative or real-mixture stress tests. Exclude from clean noise injection unless a speech-free region is independently verified. |

## Files and use

- The three source archives (`af_furnace.zip`, `af_noise.zip`, `af_40m_mixed.zip`) each contain `originals/` and `excerpts/` for that source. Extract all into the same directory. The manifests are provided alongside the archives. Original WAV file bytes are preserved. Excerpts retain the original PCM samples and have no gain, filtering, resampling, or fades applied.
- `manifest.csv` and `manifest.json` describe sample bounds (start inclusive, end exclusive), source labels, durations, RMS and peak dBFS, clipping counts and SHA-256. JSON also contains Welch band-power estimates in dBFS. Band estimates use a Hann window with SciPy Welch defaults, up to 8192 samples.
- Nominal excerpt lengths are 10 s for furnace and mixed, 5 s for unspecified noise. A final remainder shorter than 2 s is merged with the preceding excerpt. Excerpts from one recording are correlated and must remain in the same split when testing generalization.
- No clean speech references, exact SNRs, or speech transcripts are supplied for the mixed recording. Use independently sourced clean speech and verified noise-only material for controlled WRR tests. Keep source recordings separate across development and evaluation where possible. There is only one recording per label here, so independent within-label validation is unavailable.
- No sample has been automatically certified as free of speech. Check by listening before using as noise. The 40 m recording is explicitly marked mixed throughout.

## Reproduce

Requires Python 3, NumPy and SciPy. `build_dataset.py --source ORIGINAL_UPLOAD_DIRECTORY --out OUTPUT_DIRECTORY` recreates the archive contents from the three original upload filenames and verifies sample coverage and hashes. The included original files have shorter names, so restore their original names from `manifest.json` before using this command.

`mix_noise.py --speech clean.wav --noise excerpts/af_furnace/FILE.wav --snr-db -5 --out OUTPUT_DIRECTORY` creates float32 speech, noise and mixture components plus a JSON record. Inputs must be mono 16 kHz PCM16. The noise excerpt must be at least as long as the speech, after any `--offset-samples`. No looping is performed. SNR uses full-interval component RMS including speech pauses. A shared peak scale prevents clipping. For speech longer than the available excerpt, use a verified longer original. Do not use the mixed voice recording as noise without independent verification.

These are audio-frequency recordings. They do not establish RF or IQ characteristics. No filter performance or WRR improvement is claimed. No application code or presets were changed.

## Archive SHA-256

- `af_furnace.zip` — `d3f62dafd674c2b1b4e498354688b6a56773e7d4cd8ec87f09db7ffd81704db0`
- `af_noise.zip` — `965b9979e0a72a82cd6a3c32b19d6ffb9e7182f95da8ec172d80654f7a67b0ca`
- `af_40m_mixed.zip` — `6156f54fa9cf7a36af74f84b1ed8cce2202ad8d96b4257a0856b1e334cae78b3`
