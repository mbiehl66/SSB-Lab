# IC-7300 solar tracking on two supplied recordings

## Findings

Weighted WRR, with the same eight LibriSpeech development speakers, five SNR anchors and unchanged level-8 7300 C NR kernel:

| Method | Solar 1a | Solar 2a |
|---|---:|---:|
| NR alone | 43.01% | 49.55% |
| Old fixed bank + NR | 43.01% | 49.68% |
| Independent fixed bank + NR | 43.01% | 46.79% |
| Fast tracking + NR | 43.01% | 47.96% |
| 150 ms fade + NR | 43.01% | 47.96% |

Fast minus NR on 2a was -1.59 percentage points, paired speaker bootstrap 95% interval -4.96 to +2.72. On 1a all methods produced identical scored outputs. The detector did not lock on the original 1a recording or in the scored mixtures. Both detectors locked on 2a. No relocks occurred in the scored mixtures. The two files do not establish general performance.

The mono 1a recording has weak average 50 Hz and 60 Hz comb prominence with the diagnostic used here. The 2a recording has strong 60 Hz prominence, with a best offset of 42 Hz. These measurements do not establish the physical origin of the noise. The 1a test used two 15-second windows. The 4.27-second 2a source was crossfade-looped. The repeated windows and speaker trials are not independent noise sessions.

## Method

Sources are the user-supplied Solar noise 1a.mp4 and Solar noise 2a.mp4, decoded to mono at 8 kHz and bandpassed 250–2950 Hz. The paired replay scored 600 outputs over eight speakers, five SNRs and five methods. The WRR is 100 H/N pooled by anchor, with weights .10/.325/.325/.20/.05 for -10/-5/0/+5/+10 dB. Insertions are reported separately. The speaker bootstrap uses 10,000 draws and seed 20261226. This is a controlled added-speech experiment, with potential speech in the recordings, and does not measure ground truth recognition of the live audio.

Faster-Whisper 1.2.1 and CTranslate2 4.8.5 ran on CPU int8, beam 2, temperature 0, without VAD or previous-text conditioning. The model SHA-256 is 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef. The local NumPy and SciPy versions were 2.3.5 and 1.17.0. The detector and tracking code are copied from the preceding 7300 experiments. No production code changed.

## Reproduction

Place the src directory under work7300/src, with the supplied files in the sibling project_sources directory, using their workspace filenames 12-Solar-noise-1a.mp4, 15-Solar-noise-2a.mp4 and 20-SSB_LibriSpeech_FLAC_part_04.zip. Extract wisper.zip to work7300/model. Install numpy, scipy, soundfile, numba, faster-whisper and ctranslate2. A C99 compiler and ffmpeg are required.

From work7300/src run

```bash
cc -std=c99 -O3 -Wall -Wextra -Werror -shared -fPIC nr_mvdr.c wrapper.c -lm -o nr.so
python validate_two.py
python analyze_two.py
python direct_two.py
python spectrum_two.py
```

The results directory contains counts, output hashes, detector events, weighted and per-SNR results, paired intervals, direct detector diagnostics and exploratory spectral diagnostics. Source audio and model binaries are excluded.
