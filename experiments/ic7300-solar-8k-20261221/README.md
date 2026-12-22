# IC-7300 solar comb: 8 kHz synthetic engineering screen — 2026-12-21

Executed in ChatGPT local container, complete local Git commit c5300b793c9a8b888acd1552a0792c84a413a751, verified complete Git bundle including Python source, baseline/revised raw CSVs and logs. No new WRR: original Solar2 audio and latest local experiment archives absent; direct Git network access fails and available CT2 wheel is CPython 3.12 versus host 3.13. No production changes.

Eight randomized offsets, two 60Hz families separated by 24Hz, randomized phases/amplitudes, 15 weak teeth, 60Hz amplitude modulation, added bandlimited Gaussian background; four LibriSpeech dev excerpts, five SNRs (-10,-5,0,+5,+10), 12-second speech-start mixtures. Blackman FFT every 100ms, 0.5Hz offset grid, local median power floor, clipped prominence and three consistent scans. Ranking by prominence rather than original excess power; select up to 60 teeth with >=7dB prominence. Full-depth 8Hz SciPy notch bank fixed at lock. Component attenuation is offline steady diagnostic, not live end-to-end output. No depth smoothing, tuning/release, DSP timing, fixed-point or MVDR integration.

| FFT | Locks | Basic false locks | Median 0dB acquisition seconds | Median offset error Hz | Median selected teeth | Noise attenuation dB | Speech attenuation dB |
|---|---|---|---|---|---|---|---|
|2048|40/40|0/12|0.456|0.157|49|9.175|1.000|
|4096|40/40|0/12|0.712|0.147|60|10.179|1.390|
|8192|40/40|0/12|1.224|0.140|54|9.098|0.772|

Initial detector false locked single 60Hz family 6/6 at all FFT sizes, wrong separation (12Hz) 6/6 at 4096/8192. Revised requires >=35% supported teeth independently in each family; 6/6 true structure and 0/24 incorrect structured controls per size, no loss of synthetic acquisition. Other controls: 55Hz spacing and single 120Hz family. Not independent threshold validation.

Next: matched real Solar2 and independent captures, compare FFT2048 and FFT4096, NR off, comb only, MVDR only and combined. Weighted WRR .10/.325/.325/.20/.05 at -10/-5/0/+5/+10. Keep software branch unchanged until these tests. This is an engineering screen, not evidence of real-world WRR or target feasibility.
