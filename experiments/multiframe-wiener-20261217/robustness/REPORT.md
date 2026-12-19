# Fixed 50% MVDR robustness — 2026-12-18/19

90 fresh paired local ASR observations: three previously used validation speakers 7127/4992/8463, 45 reference words per SNR, five SNR anchors, three synthetic noise/channel conditions, two methods. Weighted WRR-v2 weights .10/.325/.325/.20/.05 at -10/-5/0/+5/+10; pool counts per anchor before weighting. Same fixed 50% MVDR, 24ms covariance, .35 load, 16ms spacing, three frames, no SNR switching. Reconstructed spectral reference, not exact stock or latest hybrid/gate reference. Local Whisper base.en CPU int8 beam2 temp0 no VAD/previous text; original checkpoint/tokenizer hashes verified; unsupported Python3.13/CT2 cp312 shim, thread count varied 1/2/3 across batches. No external inference. Deterministic new noise seeds by speaker and mode. Pink 1/sqrt(f) shaping, synthetic 940/1730Hz carriers and intermittent broadband bursts, flat QSB 0 to -20dB four-second cycle normalized over scored speech. No actual RF recordings or selective fading/AGC. Three-second noise-only tail appended; pause measurement .25–3s after speech, early .25–1s, late 2–3s. Not natural conversational pauses; tail excluded from ASR.

Weighted results (WRR/WER percentages; acoustic dB):
```csv
mode,method,WRR,WER,noise_att,speech_att,SNR_gain,pause_att,high_band_att,high_band_out_SNR
pink,base,38.7222,78.5000,12.2997,3.7425,8.5572,17.9640,9.2911,.7664
pink,mvdr,41.1111,76.8333,12.9628,3.5084,9.4544,17.8257,9.2833,1.1459
interference,base,48.2222,85.2778,11.5030,2.4954,9.0076,14.5196,8.1323,-2.4736
interference,mvdr,48.0556,82.0000,11.8201,2.2657,9.5544,14.3101,8.3854,-2.5417
qsb,base,26.6111,108.2778,12.6986,1.6837,11.0149,17.7499,11.5908,-4.2347
qsb,mvdr,26.6667,75.1111,13.2904,1.4193,11.8711,17.6129,11.9740,-4.5428
```
No formal noninferiority or significance claim; small reused speakers. Noise/SNR gain improves in every noise type, weighted WRR essentially maintained except +2.39pp pink; pause attenuation slightly reduced, no actual improvement in silence; high-band output SNR slightly worse under QSB/interference. QSB absolute WRR remains low. No noise-type weighting assumed.

Dial: 31 complete paired fixed-input conditions, 930 acoustic observations, 434 adjacent transitions per method/metric, zero reversals in scored-interval noise and pause attenuation. Pink all 3 speakers at -15,-10,0 and one at other anchors; interference/QSB all 3 at 0 and one at other anchors. Incomplete rows retained in raw files, excluded from paired analysis. Initial batched indexing failure and memory-exhausted parallel attempt corrected, resumed sequential. Exact level9 spectral parity and noise synthesis parity checked per condition. Minimum MVDR adjacent steps .068762dB speech-interval noise and .067668dB pause. Existing 15 exponents unchanged; constant 50% MVDR; level0 off. Intermediate levels acoustic only, no individual WRR optimization.

Software implementation committed separately on software/ic7300-nr-mvdr, commit 8452b62ab635c80475ca876ab8313a7081212f66. C99 frame kernel uses precomputed analytic inverse, 12400 bytes state, no additional lookahead/FFT, host strict compiler and unit tests pass. 43956 frames across 18 combinations, max relative RMS spectral error 2.110194e-7, max absolute complex coefficient error 4.496575e-8 vs Python. Exact off bypass, finite dynamic-level output, in-place, invalid level, silence tests passed. No C-output ASR, TI execution or confirmed firmware hook. No actual radio firmware change or production app merge.

Complete raw observations, scripts, summaries, dial records, parity and logs committed in local Git bundle mvdr_robustness.bundle, experiment commit 000e40d5fc06ea2ae23843f9a697aebdb83f13f3, separate software commit ae0fc40d64556c6bb1b535c700383e63de97764d. GitHub stores this report separately from software source; complete raw results are in local bundle and experiment ZIP. Audio and ASR model external.
