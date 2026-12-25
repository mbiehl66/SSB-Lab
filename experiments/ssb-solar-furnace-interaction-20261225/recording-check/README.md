# Uploaded recording check

The latest relevant uploaded recording was LiveAudio_2026-12-23_11-34-15_AF 40m solar furnace voice.wav, 62.70 seconds, 16 kHz mono. A persistent approximately 60 Hz comb is consistent with the solar reference. The strongest global comb phase was 3.46 Hz modulo 60 Hz. This is evidence of a comb signature, not proof of the physical source.

After masking that comb family, two-second spectral comparisons did not consistently match the supplied furnace-1 reference. The furnace source is unconfirmed. A different blower speed or spectral signature could evade this comparison. Speech and recording conditions also limit identification.

The scripts expect the private WAV under noisecheck and the reference files under project_sources. They use NumPy, SciPy and ffmpeg. Logs contain aggregate spectral measurements only. The WAV is not included.
