# SSB Lab — low-ceiling consonant preview pilot

Open **`long_listening/index.html`** after extracting the ZIP.

There are four 66–71-second listening conditions (two speakers × −5/0 dB). Each contains distinct spoken passages. Compare original input, steady low DPDF floor (15 dB for −5 dB SNR; 20 dB for 0 dB), 80-ms temporary reduction to 10 dB, and 80-ms temporary reduction to 5 dB. The detector looks for high-frequency changes during ongoing speech and uses 120 ms of input preview. No production application code has been changed.

See `REPORT.md` for measured WER and limitations; `summary.csv`, `long_wer.csv`, and `speaker_bootstrap.csv` contain detailed results. The player uses no external libraries or internet access.

The scores are exploratory and do **not** establish that the short relaxations are better than steady-state suppression. In particular, apparent improvements reverse between short repeated and longer distinct passages. No phoneme-level /s/ or /t/ reference annotations were available.