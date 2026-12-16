# Equal-duration splice experiment

## Results

Six held-out speakers, 316 reference words per SNR, five SNRs, two DPDF models and five conditions. Each reference comprises the first two scored utterances in its selected clip. The 300 ASR cases are repeated observations on the same six speakers.

| Output edit | DPDF-2 weighted WRR | DPDF-8 weighted WRR |
|---|---:|---:|
| No deletion | 45.52% | 50.66% |
| Fixed hard splice | 46.08% | 48.84% |
| Low-energy selection | 47.84% | 48.57% |
| Waveform-aligned splice | 46.16% | 49.77% |
| Low-energy + alignment | 45.92% | 49.90% |

Differences against the fixed splice, in percentage points, with paired speaker bootstrap 95% intervals (5,000 resamples):

| Edit | DPDF-2 | DPDF-8 |
|---|---:|---:|
| Low-energy | +1.76 [-1.40, +6.19] | -0.28 [-1.72, +1.33] |
| Aligned | +0.09 [-1.93, +1.96] | +0.93 [-0.31, +2.64] |
| Combined | -0.16 [-2.03, +2.14] | +1.05 [-1.59, +4.25] |

All intervals include zero. These are exploratory intervals with six speaker clusters and do not account for other sources of variation. The unedited control is not a guaranteed upper bound on ASR scores.

## Method

- The supplied 16 kHz LibriSpeech clips were bandpass filtered to 300–2700 Hz. Seeded, independently generated band-limited Gaussian noise was added at -10, -5, 0, 5 and 10 dB. The same noise and gain were used for all methods at each SNR.
- Each complete clip was passed through the bundled native-rate DPDF-2 or DPDF-8 stream from time zero. The first two scored utterances were then extracted using the supplied boundaries. The first eight archive-order test clips' speakers and the four protocol example speakers were excluded. Selection was deterministic by hashed clip ID, with one clip per speaker.
- Output edits removed 20 ms every 500 ms. Fixed uses a hard splice. Low-energy selects the lowest-energy observed candidate in an 80 ms queued region. Aligned searches within 2 ms of the fixed point for the highest normalized waveform correlation and crossfades over 5 ms. Combined selects a low-energy candidate, then aligns and crossfades. Crossfades are included in the same 20 ms net removal. The selection uses only processed audio.
- The 80 ms search requires audio already present in the backlog. This offline experiment does not establish zero added latency in a live scheduler. No extra delay was inserted in the simulation. Selection is an energy proxy for speech awareness, without a trained VAD. No input-side dropping, live scheduling, or listening-quality test was performed.
- ASR used the supplied Whisper CTranslate2 model, faster-whisper 1.2.1, CTranslate2 4.8.5, CPU int8, beam 2, temperature 0, English, no VAD or previous-text conditioning. The model and tokenizer hashes match the project protocol. The supplied Python 3.12 wheel set was used.
- Word alignment uses unit-cost Levenshtein distance after uppercase word tokenization, preserving internal apostrophes. Ties favor substitutions, then deletions, then insertions. WRR is 100(N-S-D)/N. Counts are pooled within each SNR before applying weights 0.10, 0.325, 0.325, 0.20 and 0.05. Insertions are retained in the raw counts and excluded from WRR by definition.

## Interpretation

The low-energy method improved DPDF-2 in this sample, and alignment improved DPDF-8. The effects are uncertain. Keep the existing fixed policy until a larger independent evaluation or a controlled listening test supports a change. A waveform-aligned splice is a candidate for reducing discontinuities, which WRR alone cannot establish. Validate that the live backlog contains the entire search region before implementing selection.

## Reproduction

Place the supplied archives in project_sources and the app archive at SSB_Speech_Lab.zip. Extract the wheel archive to experiment_env, create a Python 3.12 venv and install numpy, scipy, soundfile, onnxruntime and faster-whisper with --no-index --find-links experiment_env/SSB_Py312_Linux_Wheels_fixed. Extract the Whisper archive into experiment_env/model, and the app's */ssb/suppression/neural/* into experiment_env/source. The script loads the corpus directly from its archive.

Run for each model dpdf2 and dpdf8 and each SNR group (-10,-5,0 and 5,10):

    experiment_env/venv/bin/python splice_wrr.py --split test --n 6 --models dpdf2 --snrs=-10,-5,0 --ms 20 --out dpdf2_a.jsonl
    experiment_env/venv/bin/python splice_wrr.py --split test --n 6 --models dpdf2 --snrs=5,10 --ms 20 --out dpdf2_b.jsonl
    experiment_env/venv/bin/python splice_wrr.py --split test --n 6 --models dpdf8 --snrs=-10,-5,0 --ms 20 --out dpdf8_a.jsonl
    experiment_env/venv/bin/python splice_wrr.py --split test --n 6 --models dpdf8 --snrs=5,10 --ms 20 --out dpdf8_b.jsonl
    experiment_env/venv/bin/python summarize_splice_wrr.py dpdf2_a.jsonl dpdf2_b.jsonl dpdf8_a.jsonl dpdf8_b.jsonl --out splice_wrr_summary.json

Source SHA-256 values

- Corpus archive: 1db6231e27816b5dd79cda3e82ed70b2880cfe60e543eeea68e8a83daf81c624
- DPDF-2: dd8d4a8cf05140eb73f33d493c03d22fb791e96825387c1716093b39dbcd3410
- DPDF-8: cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37
- Whisper model.bin: 2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef
- Whisper tokenizer.json: 929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df

The raw cases include references, hypotheses and counts. The summary includes per-SNR counts and paired differences. The development pilot was used to verify execution only.
