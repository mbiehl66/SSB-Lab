# IC-7300 live solar recording, 26 December 2026

## Finding

The fixed two-family detector rarely passed on the live recording. An experimental detector that fits one 60 Hz family independently, with fast relocking, handled the observed changes better. It is a candidate for further validation. No software-branch or radio firmware was changed.

The source is the user-provided Library file LiveAudio_2026-12-23_11-34-15_AF 40m solar furnace voice.wav, SHA-256 e7c955fcb5821311853a41515df10dcbd8ea9c6f0165034378301efbeebe8d23. It is 62.699 s of 16 kHz mono audio. The physical source of all interference and the times of actual radio tuning changes are not independently labelled.

## Direct recording

On 622 trailing 4096-sample scans at 8 kHz, the original fixed two-family detector passed once and never locked. The independent single-family candidate passed 535 scans. It locked at 9.312 s and relocked at 19.112 and 30.812 s. These are filter event times, not measured delays from radio tuning events.

On 53 one-second windows with a candidate fit, the median reduction in input-selected spectral line excess was 11.02 dB for fast tracking and 0.24 dB for the new fixed bank. Median attenuation outside the selected lines was 0.51 and 0.92 dB respectively. This is a mixture-spectrum diagnostic. It does not isolate speech loss or measure audible quality. The old detector's fixed bank did not engage.

The candidate uses a 60 Hz spacing, independent phase, 8 Hz notches, at most 60 selected notches, and scans every 100 ms. It requires three consistent initial scans and two changed-phase scans to relock. The single-family version can select at most 41 teeth in the tested 300–2700 Hz range. A two-family variant gave identical results on this recording, so simultaneous two-family coverage remains unvalidated. No automatic selection of the operator's filter was added.

The single solar1 reference, eight clean speech clips and ten white-noise controls gave no locks. These controls do not establish a general false-lock rate. See scans, line metrics, events and control script.

## Weighted word recognition rate

Eight LibriSpeech development speakers, five added-speech-to-recording ratios (-10/-5/0/+5/+10 dB), four 15-second windows beginning at 4, 15, 26 and 47 seconds, 640 method outputs. The user recording may contain speech. It was used as recorded interference, so this is a controlled added-speech experiment, not a ground-truth WRR for the live transmission. Repeated windows are not independent noise recordings. The unchanged 7300 C NR kernel ran at level 8.

| Method | Weighted WRR |
|---|---:|
| NR alone | 41.25% |
| Old fixed bank + NR | 41.25% |
| Independent phase, fixed bank + NR | 39.18% |
| Independent phase, fast tracking + NR | 43.66% |

Fast minus NR alone was +2.41 percentage points, paired speaker bootstrap 95% interval -0.23 to +5.09. Fast minus the new fixed bank was +4.48 points, interval +3.19 to +6.01. Results are conditional on the same recording. Weighted H/N uses .10/.325/.325/.20/.05 at the five anchors. Insertions are reported separately. Faster-Whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, temperature 0, no VAD or previous-text conditioning, same model as the preceding experiment.

## Transition fade

The prototype can crossfade the old and new banks over 150 ms. It briefly runs both banks. A four-speaker subset and two measured relock boundaries were tested separately. See fade summary and transition.csv. This does not establish absence of audible clicks or target-DSP timing.

## Reproduction

Copy the Python sources in this experiment to WORK/solar7300/src, and copy run_tracking.py plus the common dsp.py, solar_detector.py, nr_mvdr.c, nr_mvdr.h and wrapper.c from the preceding [7300 tracking experiment](https://github.com/mbiehl66/SSB-Lab/tree/623152a309336eddaf4dbcb9148905ecae9b7303/experiments/ic7300-solar-tracking-20261225/src) and its [8 kHz base](https://github.com/mbiehl66/SSB-Lab/tree/f1572cff3b72153fd0b7fc0576e44b546f1cad8d/experiments/ic7300_combined_8k_20261224). Place the authorized WAV in WORK/live7300 and create WORK/live7300/results. Place the model in WORK/solar7300/model and the LibriSpeech archive in WORK/project_sources/01-SSB_LibriSpeech_FLAC_part_04.zip. The solar1 and solar2 reference clips are from Solar_samples_sources.zip. Use the supplied Python 3.12 wheels and ffmpeg. Compile in src with cc -std=c99 -O3 -Wall -Wextra -Werror -shared -fPIC nr_mvdr.c wrapper.c -lm -o nr.so. Run live_check.py, live_diagnose.py, live_phase_test.py, phase_controls.py, live_wr_bench.py, live_fade_bench.py, transition_check.py, analyze_live.py and analyze_fade.py using Python. Private audio and transcribed hypotheses are excluded from Git. The CSVs preserve word counts and output hashes.

In the four-speaker, 80-input fade subset, weighted WRR was 48.22% with the 150 ms crossfade, 47.69% with immediate bank replacement and 43.46% with NR alone. Fade minus immediate replacement was +0.53 percentage points (paired speaker interval +0.36 to +0.84). This small subset reuses the same live recording. The two observed relock boundaries showed lower high-band RMS with the fade, but no listening test or DSP benchmark was performed.
