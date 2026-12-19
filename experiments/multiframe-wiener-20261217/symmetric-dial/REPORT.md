# Symmetric 15-position IC-7300 MVDR dial — 2026-12-19

Target SNR = 16 - 2*level dB, levels 1–15, NR8=0 dB; level0 bypass. Existing anchor interpolation at +14 through -10 dB, gentle extension to -12/-14. Exponents .28,.54,.8,.9,1,1.14,1.32,1.5,1.62,1.74,1.88,2.04,2.2,2.28,2.36. Fixed MVDR parameters unchanged, no SNR-dependent switching. Reconstructed spectral reference, not stock or exact original production candidate.

Development: 18 fresh local ASR observations on reused speakers 5105/7021/3729, deterministic pink noise, 68 reference words per anchor. At -12 recovered 0/0/0, insertions 0/0/6 at exponents 2.2/2.28/2.36. At -14 recovered 0/0/2, insertions 0/0/203 at exponents 2.2/2.36/2.52. Selected gentle extension before validation to avoid strong extrapolation's insertion errors and speech attenuation. No extreme-SNR recognition improvement established.

Validation: 39 observations (24 fresh ASR, 15 exact waveform/source/reference-matched cached prior MVDR hypotheses), three disjoint-from-screen but previously used speakers 7127 pink, 4992 interference, 8463 flat QSB; 45 reference words per anchor. Synthetic noise as in previous robustness experiment. Original Whisper model/tokenizer hashes verified; CPU int8 beam2 temp0 no VAD/previous text; unsupported Python3.13/CT2 cp312 shim retained. WRR-v2 weights .10/.325/.325/.20/.05 at -10/-5/0/+5/+10. At +/-5 both equidistant new dial choices evaluated, since old anchors not exact on new grid. Results are descriptive for two fixed tie conventions, no individual optimization of all 15 dial positions.

| Metric | Old dial | New weaker ties (levels 10/5) | New stronger ties (11/6) |
|---|---:|---:|---:|
| WRR % |31.8889|32.9444|31.1667|
| WER % |78.6667|78.8889|80.5556|
| noise att dB |12.8452|12.7511|12.9768|
| SNR gain dB |10.5008|10.4256|10.6061|
| pause att dB |16.7119|16.5567|16.9403|

At -12 selected 1/45 recovered, 0 insertions vs old max 1/45,121 insertions. At -14 selected 0/45,45 insertions vs old max 0/45,35 insertions. Highest settings provisional; no formal significance/noninferiority claim.

27 fixed-input conditions (3 validation speakers x 3 modes x -14/0/+14 dB), 432 acoustic observations over both profiles' 16 unique exponents, selected 405 rows; zero reversals across 378 adjacent transitions per metric, minimum .0429185dB scored noise and .0130372dB pause attenuation. Pause is .25–3s of appended noise-only tail, not natural pauses.

Software table and tests committed separately on software/ic7300-nr-mvdr, GitHub head 1dd31eb72892764f821b64dc713292de034c24fb. All three changed blob hashes verified identical to tested local files. C strict compiler and exact table, dynamic dial, off, in-place, invalid-level and silence tests passed. 45 C/Python combinations (15 levels per mode, one speaker per mode), 109890 FFT frames, max relative RMS 2.6997681e-7, absolute complex error 5.5460997e-8. State 12400 bytes, no additional lookahead. No C-output ASR, actual TI timing, verified firmware hook, real RF or flash. Local separate experiment commit a4847286e8b03cf274db97027a42d976d65b899d; software e1f2dffa467d0a905677dbbf916857d39740b9da. Source ZIP, experiment ZIP and combined local Git bundle contain full local source and experiment results. GitHub contains this summary separately from software.
