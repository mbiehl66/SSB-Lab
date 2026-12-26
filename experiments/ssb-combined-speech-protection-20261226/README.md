# Speech preservation with simultaneous solar and furnace combs

## Design

The baseline is the manually enabled combs at commit 0a4fcfd. A concurrent commit, 35e8819, added a global 18 dB combined attenuation limit in the interface. This experiment evaluates that version separately using a replay clock. No production files were changed by this experiment.

The candidates include cross-comb overlap attenuation, local attenuation caps, and voiced-harmonic protection. The local caps use a narrowband response approximation at sampled frequencies. The speech protection is a heuristic pitch estimate from the causal furnace spectrum and can respond to interference. The combined candidate applies the 10 dB local cap and 60% harmonic protection. These methods do not guarantee preservation of speech sharing a frequency with interference.

## Confirmation

Thirteen speakers from the supplied training split, six SNRs, one pair of supplied noise recordings and the same ASR model. The noise sources were Furnace Noise 1 and Solar Noise 2. All methods use the same input for each speaker and SNR. The application replay includes the common bandpass and automatic notch stage.

| Method | Weighted WRR |
|---|---:|
| Input | 51.62% |
| Baseline manual combs | 49.53% |
| Current global 18 dB limit | 46.52% |
| Local 10 dB cap | 48.18% |
| Local 10 dB cap with speech protection | 48.07% |
| Solar alone | 48.50% |
| Furnace alone | 46.41% |

The baseline minus global-limit difference was +3.01 percentage points, with a paired speaker-bootstrap 95% interval of −1.18 to +6.61. The local 10 dB cap minus baseline was −1.35 points, interval −3.81 to +1.16. The speech-protected local cap minus baseline was −1.45 points, interval −4.43 to +1.58. None establishes an improvement over the baseline.

Weights for −15, −10, −5, 0, +5 and +10 dB were 0.05, 0.10, 0.30, 0.30, 0.20 and 0.05. The paired analysis resamples speakers jointly across SNRs with 10,000 draws. The input hashes were checked across the baseline and current-version runs.

## Pilot

The first pilot used six test or development speakers at −5 and 0 dB. Baseline scored 41.73%, overlap handling 39.47%, local caps of 6, 10 and 14 dB scored 41.73%, 42.11% and 41.73%, and speech protection alone at 30% and 60% scored 39.10% and 38.35%. The 10 dB cap plus speech protection scored 42.86% in the pilot and did not retain that advantage in confirmation.

The second pilot used six other speakers at −5 and 0 dB. Local caps at 18, 24 and 30 dB scored 25.00%, 26.92% and 26.92%, compared with 31.25% baseline and 34.13% for the global limit. These candidates were not advanced.

## Limits

The test uses one pair of interference recordings. The ASR results have substantial speaker uncertainty and do not measure listening comfort. A spectral estimate cannot uniquely distinguish speech from noise when they overlap. No candidate was validated for deployment. The current 18 dB implementation was evaluated as committed and was left untouched.

## Reproduction

Use the supplied project sources, Python 3.12 with faster-whisper 1.2.1, NumPy, SciPy and soundfile, Node and ffmpeg. Put the ASR bundle in `exp/model` and source archives and videos in `project_sources`. Extract the app at 0a4fcfd into `exp/app` and the app at 35e8819 into `exp/current`. Copy `repro` to `exp/repro`. Build the optional FFTW module with `cc -O3 -shared -fPIC exp/repro/fastfft.c -o exp/repro/fastfft.node -l:libfftw3.so.3 -lm`.

Run `python exp/repro/make_candidates.py`, then `python exp/repro/run.py pilot`, `python exp/repro/run.py confirm`, `python exp/repro/run_current.py`, and `python exp/repro/paired.py`. For the second pilot run `python exp/repro/run2.py pilot2`. The runners write resumable checkpoints. Use the same source files and model to reproduce the hashes. Source videos are in the [earlier experiment](https://github.com/mbiehl66/SSB-Lab/tree/b6b84e3c16843deea0109953ae951db95284baa7/experiments/ssb-distinct-noise-gates-20261225/sources).
