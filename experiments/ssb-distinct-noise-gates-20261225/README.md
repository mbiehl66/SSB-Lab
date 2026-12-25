# SSB Lab distinct interference gates

The solar and furnace controls remain independent. Enabling a control permits its detector to run. Notches are applied only after the detector has sufficient evidence.

The solar gate requires at least ten persistent narrow lines consistent with a 60 Hz family, spread over at least four frequency bands and 1,200 Hz. It rejects isolated tones. The furnace gate compares a locally whitened, time-averaged spectrum to the supplied Furnace Noise 1 recording. When a coherent 60 Hz comb is present, the immediate solar teeth are excluded from the motor comparison. Confirmation and release use hysteresis.

The motor signature is specific to the supplied recording. Other motors, changing speeds, weak interference and non-solar 60 Hz sources may be missed or misidentified. The solar gate identifies a spectral pattern and cannot establish its physical origin.

## Results

Eight LibriSpeech speakers, six SNRs (−15, −10, −5, 0, +5, +10 dB), and four conditions were scored with the same ASR model and WRR calculation as the preceding experiment. SNR weights were 0.05, 0.10, 0.30, 0.30, 0.20 and 0.05. The comparison is between the current and gated SSB front ends, including their other enabled stages. Intervals resample speakers jointly across SNRs with 10,000 bootstrap draws.

| Condition | Current weighted WRR | Gated weighted WRR | Change in percentage points | 95% interval |
|---|---:|---:|---:|---:|
| Furnace | 50.54% | 50.10% | −0.45 | −1.14 to +0.18 |
| Solar | 53.98% | 53.28% | −0.70 | −7.50 to +5.54 |
| Mixed | 47.80% | 46.97% | −0.83 | −2.14 to +0.24 |
| Gaussian | 34.71% | 34.75% | +0.03 | −2.53 to +3.00 |

This is a small validation sample. No improvement in WRR is established. The source-only tests show the furnace gate did not engage on either solar recording, the second furnace-labelled recording or Gaussian noise. It engaged on Furnace Noise 1 after 0.58 s. The solar gate engaged on Solar Noise 2 after 3.2 s and did not engage on Solar Noise 1 in this test. On the separately supplied live recording it first engaged at 11.5 s and the furnace gate did not engage. Both gates stayed off on four clean speech clips and a single tone. Tests of mixed signals showed that solar detection can be intermittent. The detector-only mixture test uses raw input for both detectors. The WRR test uses the application cascade.

The initial four-speaker, two-SNR pilot used the unmasked furnace comparison. Its counts and summary are retained in `initial-pilot`. The final version improved mixed-source furnace confirmation in detector-only tests. The final WRR comparison is in `results`.

## Reproduction

The scripts in `repro` preserve the experiment code. They use the workspace layout `expanded/new` for the candidate app, `expanded/baseline` for the app at commit `70864d03ba6789cbaeccbf8dce0392b2da79f6a1`, `expanded/experiment` for these scripts, `expanded/model` for the ASR model and `project_sources` for the supplied noise videos and SSB LibriSpeech archives. Use the SSB project ASR environment and the model bundle used in the preceding validation. The source videos are included under `sources`. The speech archives and model are supplied separately. The selection seed is fixed in `validate.py`.

Build the optional FFTW acceleration module in the scripts directory with `cc -O3 -shared -fPIC fastfft.c -o fastfft.node -l:libfftw3.so.3 -lm` on Linux with FFTW installed. The renderer falls back to JavaScript if the module is absent.

Run `expanded/venv/bin/python expanded/experiment/gate_wrr.py` followed by `python expanded/experiment/gate_summary.py`. The first script writes resumable checkpoints and final CSV files. For detector-only tests, run `expanded/venv/bin/python expanded/experiment/gate_mixtures.py` followed by `node expanded/experiment/gate_mixtures.cjs`. Convert the source videos to mono 48 kHz float PCM with ffmpeg for the source-only tests. The signature derivation and tuning scripts are also included. The supplied noise sources are limited and do not provide independent furnace training and test recordings.

The candidate detector files are included in `candidate` and were committed to the app in [6ee5296f9e5a91e71b21244df29062259c67108e](https://github.com/mbiehl66/SSB-Lab/commit/6ee5296f9e5a91e71b21244df29062259c67108e). To reproduce, copy these two files into the candidate app's `ssb/interference` directory. The original app can be checked out at the baseline commit above. Source videos are in `sources`. The separately supplied live recording was checked locally and is not included here.
