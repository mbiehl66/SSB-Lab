# SSB Lab residual filter expanded validation

## Result

The expanded replay does not support the small pilot's overall gain as a general improvement. Sequential minus parallel weighted WRR was −0.59 pp for furnace, −2.87 pp for solar, −0.20 pp for mixed and +1.49 pp for Gaussian noise. The solar speaker-bootstrap interval was −5.27 to −0.43 pp. Other intervals included zero (Gaussian lower endpoint was numerically zero). See results/paired.csv and results/summary.csv.

| Condition | Input WRR | Previous parallel | Current sequential |
|---|---:|---:|---:|
| Furnace | 48.92% | 45.21% | 44.62% |
| Solar | 51.15% | 50.93% | 48.05% |
| Mixed | 48.00% | 42.25% | 42.05% |
| Gaussian | 36.42% | 32.09% | 33.58% |

The solar difference was concentrated at −5 dB (−4.96 pp) and 0 dB (−4.44 pp). All four sequential conditions scored below the unfiltered input on this ASR metric. No production changes were made in this experiment. Investigate solar detection and notch placement before promoting the routing as an intelligibility improvement.

## Design

Twenty distinct LibriSpeech speakers contributed one 4.5–8.5 s utterance each. Nineteen were from dev and one from test. Speakers used in the earlier comparison were excluded where listed in validate.py. Selection is deterministic using seed 20261224 and prioritizes available test speakers. Each speaker was tested at −15, −10, −5, 0, +5 and +10 dB in furnace, solar, equal-power furnace plus solar, and band-limited Gaussian conditions. There were 480 paired cases and 1,440 scored outputs. Each condition alternated between two provided furnace and two solar files. Gaussian is a synthetic ordinary-noise proxy, not a measured radio recording.

The old front end is from 5963ff46e868fc3aa1e2e66556a3f9580c122e21; the current front end is from 0cd41d3b31f00451e936d6d776f87e754302a451. This compares the complete front ends, including detector and notch-bank changes. It does not isolate routing alone. Bandpass is 250–2950 Hz, notch strength 0.95, blanker off. No speech NR, DPDF or MVDR was applied. Three seconds of noise precede each utterance for acquisition. The scored interval is the selected utterance. This is an offline 48 kHz worklet replay with a simulated Web Audio analyser, not a live browser test.

WRR is 100 × H/N after word alignment, pooled across speakers at each SNR and weighted by 0.05, 0.10, 0.30, 0.30, 0.20, 0.05 in ascending SNR order. Insertions are separately reported as IR. These weights extend the pilot's SNR grid and differ slightly from its weights. The 95% intervals use 10,000 paired speaker-cluster bootstrap resamples with seed 20261224. They condition on the selected recordings and do not quantify variation across independent noise sessions. ASR uses faster-whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, English, no timestamps and at most 64 tokens.

results/counts.csv contains hypotheses, references, alignment counts, speaker and archive identifiers, and input and output hashes. results/anchors.csv contains per-SNR counts and scores. results/summary.csv and results/paired.csv contain weighted results and intervals. All 480 paired input hashes and all word-count identities were checked.

## Reproduction

Use Python 3.12, Node 24, ffmpeg, numpy 2.5.4, scipy 1.18.1, soundfile 0.14.0, faster-whisper 1.2.1 and ctranslate2 4.8.5. Supply the authorized project archives and base.en model. The source files remain in the private project Library. See input_manifest.json for SHA-256 values.

The renderer supports an optional FFTW bridge for speed. The run began with the JavaScript FFT and enabled the FFTW bridge partway through. Both implement the same windowed transform and smoothing. Sample replay hashes matched across both implementations. Forcing the JavaScript path is possible with SSB_JS_FFT=1. Linux users with libfftw3.so.3 can build the bridge with the command below.

```bash
git worktree add --detach /tmp/ssb-old 5963ff46e868fc3aa1e2e66556a3f9580c122e21
git worktree add --detach /tmp/ssb-new 0cd41d3b31f00451e936d6d776f87e754302a451
cd experiments/ssb-residual-expanded-20261224
gcc -O3 -shared -fPIC fastfft.c -o fastfft.node -Wl,-l:libfftw3.so.3 -lm
python validate.py --sources /path/project_sources \
  --old /tmp/ssb-old/app/SSB_Speech_Lab_v4_2_0 \
  --new /tmp/ssb-new/app/SSB_Speech_Lab_v4_2_0 \
  --model /path/base.en --out /tmp/ssb-expanded --workers 8 --speakers 20
```

Use a fresh output directory for a new run. Checkpoints permit resuming the same run with unchanged inputs and settings. The program uses the JavaScript FFT if the native bridge is absent. The analysis does not establish listening comfort, browser timing or performance with additional noise sources.
