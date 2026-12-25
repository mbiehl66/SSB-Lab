# IC-7300 combined 8 kHz replay, 2026-12-24

## Finding

On the tested mixed recordings, the full furnace → solar → NR chain scored 50.19% weighted WRR, compared with 52.08% for NR alone and 53.04% for solar → NR. The full chain did not demonstrate an advantage. The paired speaker bootstrap interval for full minus NR alone was −6.54 to +1.89 percentage points. Keep the paths separate and do not promote this serial combination to firmware on this evidence.

For solar-only input the full chain scored 55.48%, versus 58.76% for solar → NR. The difference was −3.29 points (95% paired speaker interval −5.99 to −0.21). Furnace-only full chain scored 53.21%, versus 53.80% for NR alone. Intervals are exploratory, unadjusted for multiple comparisons and conditional on these recordings.

## Design

Eight LibriSpeech test speakers, five SNR anchors (−10/−5/0/+5/+10 dB), three conditions and ten methods produced 1,200 scored outputs from 120 matched inputs. All eight speakers were used in the preceding 48 kHz bank comparison. The selected utterances exclude the four speakers in the earlier 8 kHz comb pilot and other listed prior speakers. The corpus selection rule and IDs are in experiment.py and results_v3/counts.csv.

F is the reconstructed 8 kHz FFT1024/16 ms furnace detector with up to 48 selected teeth. S is the earlier fixed-centre solar candidate, FFT4096, 100 ms scans, three consecutive supported offsets within 1 Hz, up to 60 notches, 8 Hz widths and 150 ms fade. S is acquired on the input to its own stage. It does not retune or release after lock. This is not the adaptive desktop solar implementation. R is the exact C NR kernel from software/ic7300-nr-mvdr commit 1511f2714fa371e8c4ceddabaf5dadc12956242c, using periodic Hann FFT256, hop64, normalized SciPy STFT/ISTFT. Level 8 is fixed across all SNRs. FSR_r5 and FSR_r11 are separate fixed-level sensitivity checks. No automatic SNR switching is used.

The source speech is band-limited to 250–2950 Hz, resampled to 8 kHz, and mixed with the furnace-labelled AF recording or the solar2 recording, or equal-power components of both. The short solar recording is repeated with 100 ms crossfades. Each case has 10 s noise lead and 3 s tail. Mixture RMS SNR is measured over the speech interval, with shared peak scaling. The furnace recording is one provisional source; speech-free status is unverified. The solar and furnace clips are not independent recording sessions. The results do not compare with the IC-7300's installed NR firmware and do not establish DSP timing or live-radio performance.

WRR = 100 H/N, pooling reference words per anchor and applying weights .10/.325/.325/.20/.05. IR = 100 I/N. ASR uses faster-whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, temperature 0, English, no VAD or previous-text conditioning, no timestamps and a 64-new-token limit. Model SHA-256 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef. The bootstrap resamples paired speakers 10,000 times with seed 20261224. Eight speakers and one recording per noise type limit inference.

## Results

See results_v3/summary.csv, anchors.csv, contrasts.csv and counts.csv. Counts include hypotheses, hashes, lock times and insertion counts. FSR uses furnace then solar then NR. All methods share each input hash. All counts satisfy N = H + S + D.

| Method | Furnace WRR | Solar WRR | Mixed WRR |
|---|---:|---:|---:|
| Off | 52.83 | 44.50 | 44.09 |
| F | 52.81 | 48.65 | 46.74 |
| S | 52.83 | 57.32 | 47.26 |
| R | 53.80 | 52.85 | 52.08 |
| FS | 52.81 | 55.88 | 47.65 |
| FR | 53.21 | 53.40 | 50.38 |
| SR | 53.80 | 58.76 | 53.04 |
| FSR | 53.21 | 55.48 | 50.19 |
| FSR, R level 5 | 54.32 | 54.44 | 52.70 |
| FSR, R level 11 | 52.11 | 57.74 | 50.30 |

Solar lock on mixed inputs fell from 30/40 before F to 20/40 after F. This is a detector observation over correlated cases, not 40 independent noise recordings. Furnace-only inputs produced no solar locks. On solar-only input, adding F to SR reduced WRR. These observations motivate testing stage routing and overlap on more recordings before promotion.

## Reproduction

Use Python 3.12, NumPy 2.5.4, SciPy 1.18.1, Numba 0.68.1, SoundFile 0.14.0, ffmpeg, a C99 compiler, and the ASR versions above. The supplied SSB_Py312_Linux_Wheels_fixed.zip contains the offline wheels. Extract the model from wisper.zip. Set SSB_CORPUS, SSB_MODEL, SSB_FURNACE and SSB_SOLAR to the local authorized source paths. The furnace input is originals/af_furnace.wav from af_furnace.zip and the solar input is sources/solar2.mp4 from Solar_samples_sources.zip.

```bash
cc -std=c99 -O3 -Wall -Wextra -Werror -shared -fPIC nr_mvdr.c wrapper.c -lm -o nr.so
python experiment.py
python analyze.py
```

Source SHA-256 values

- SSB_LibriSpeech_FLAC_part_04.zip 1db6231e27816b5dd79cda3e82ed70b2880cfe60e543eeea68e8a83daf81c624
- af_furnace.zip d3f62dafd674c2b1b4e498354688b6a56773e7d4cd8ec87f09db7ffd81704db0
- Solar_samples_sources.zip c1b8f4d2ff804d63f95747e200a7d1b668d0052033050620919abc189c025593
- wisper.zip 59391bd2ecadc4fcfbd96efaf287c56d117ab03b4fb34fa9bba8368f81e5725e

Audio, model and wheel binaries remain in the private Library. No application or firmware source was changed.
