# Furnace spectral persistence and detector efficiency — 2026-12-23

Confirmed Furnace Noise 1.mp4 only (source SHA256 in properties.json). Decode 48 kHz mono, trim 100 ms at each end, 250–2950 Hz zero-phase sixth-order Butterworth bandpass. 17.955 s; discard first 1 s for structural comparison. Reconstructed previous notch detector and cascade from ../furnace-optimization-20261222/recover_subset.py. Match closest unused peak within 18 Hz (not proof of physical harmonic identity). Occupancy is fraction of frames containing any selected peak within 18 Hz of a grid point (11.71875 Hz spacing); grid regions overlap. Half-to-half occupancy correlation .98684. Top half of bins by first-half occupancy account for 78.136% of second-half grid occupancy; not direct peak recall. No independent recordings or RPM data.

Persistence (rounded from raw results):
|Lag ms|Reference peaks|Matched|Match %|Median shift Hz|P90 shift Hz|Width unchanged %|Median width change Hz|Median depth change|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|8|34098|26933|78.987|1.98|5.828|55.374|0|.02527|
|16|34076|22978|67.432|4.10|11.12|37.205|5.6875|.04036|
|24|34056|20181|59.258|5.90|13.86|31.559|23.4375|.05250|
|32|34041|17996|52.866|6.95|14.83|30.896|23.4375|.06257|
|64|33970|15225|44.819|7.60|15.44|33.353|23.4375|.07661|
|128|33831|13920|41.146|8.10|15.68|31.774|23.4375|.08607|
|256|33582|14021|41.752|8.09|15.62|30.775|23.4375|.09252|
|512|33055|13367|40.439|8.17|15.77|31.660|23.4375|.09971|
|1000|32069|12907|40.248|7.96|15.62|30.503|23.4375|.09568|
|2000|30034|11626|38.709|8.36|15.84|31.636|23.4375|.10586|

Detector-only decimation by four: causal 97-tap 4.5 kHz FIR via upfirdn, group delay 1 ms; 12 kHz 1024 FFT retains 85.33 ms and 11.71875 Hz. Cascade remains 48 kHz. Smoothing adjusted to .2^(hop_ms/8). Timings median of three wall-clock passes after compilation in shared environment, variable timings not reliable target CPU performance; component medians need not sum to total median. FFT N log2 N proxy falls 79.17% at equal hop, excluding FIR and other work.

Noise-only benchmark (rounded):
|Detector kHz|Hop ms|Detector ms/audio s|Cascade ms/audio s|Total ms/audio s|Attenuation dB|Peak recall %|
|---:|---:|---:|---:|---:|---:|---:|
|48|8|55.655|37.273|85.064|2.461|100|
|48|16|12.376|21.558|34.072|2.467|88.271|
|48|32|7.524|21.617|27.541|2.446|76.723|
|48|64|2.294|20.615|22.399|2.388|63.195|
|12|8|12.111|27.553|35.163|2.458|95.847|
|12|16|7.199|37.360|45.151|2.471|88.702|
|12|32|2.830|20.973|23.803|2.451|76.483|
|12|64|4.038|29.938|34.054|2.375|62.556|

At 12k/8ms matched frequency error median .27 Hz, P90 .76 Hz; unchanged widths 92.04%. Six LibriSpeech test-clean speakers 1089,1188,1221,1320,1580,1995; first 4.5–6.5s utterance encountered in archive order per speaker; differs from prior lexicographic selection. 3s lead, 1s tail, confirmed recording end segments, speech RMS .05, peak guard .95. -10/-5/0/+5/+10 dB weights .10/.325/.325/.20/.05. 30 matched mixtures x six arms =180 acoustic cases; input hashes verified identical across arms and no duplicate cases. Mixture-derived parameters replayed on clean and noise independently, pause measured after first .25s of tail. Weighted results in mixed_summary.csv (factor 4=12kHz, factor 1=48kHz). At 12k/8ms weighted pause +.0007 dB, speech loss +.0044 dB, component SNR gain -.00553 dB vs baseline; paired SNR gain difference range -.07453 to +.01634 dB, median -.00084 dB. Acoustic equivalence is not demonstrated WRR equivalence. No new ASR test, no subjective comparison, no production changes, no radio or browser timing. Candidate 12kHz/8ms for SSB Lab; radio's native sample rate and FFT length require separate calibration.

Full exact code and raw data preserved in local verified git bundle furnace_stability_efficiency_20261223.bundle, commit 0cd4e10f899204dbac76d18f29078adae75812a3, and corresponding ZIP. Remote contains exact properties and weighted summary, plus this report; direct transfer of remaining full files could not be hash-verified. Local SHA256s:
study.py 84863dfc2ea0985f6e8e6d6ffbb55b12ce29933fe64c6bd6a23ca7e7d869e9ac
mixed.py 333e0288a3da15affa6df6720f070d16ef5f51094d7b94a96541f5fb9a03b1f0
persistence.csv 2ac6dfd7c21f958233acfbc6d026ed7fc5c187043fd359c602e979c758ab9316
noise_timing.csv 7f124fee271afbd161585b1607e2198a9b55ef4b2145fec71a0c240444f849a6
occupancy.csv 3091c4f3a5ea043cde3a096548a19c56393e536a1a5afc55f936977d9fd1af6a
mixed_acoustic.csv cb453e61a34a1fae7be30240e1bcd4511b3f9a872472e64f1059e1445e2af51d
mixed_summary.csv 8f0563931e9a7f6bd9e98d5d58fb367062b52a710de1a23e368a01946e1ecbff
