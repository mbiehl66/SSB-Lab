# SSB RX Survey v1.3 — IC-7300 receive-only shared-stream recorder

Restart Speech Lab if the previous recorder timed out. Preserve the previous session directory and the original LiveAudio WAV files. Do not overwrite them. Start live USB audio using USB Audio CODEC (device 5, or the actual ID after reconnecting). Select AF output, NR/NB/notches and VOX off, squelch open; keep antenna, gain and AGC settings fixed. If your version has an Auto-off setting, set it to at least 90 minutes. No typed confirmation is required. Enter receiver and interference-source notes when requested.

Double-click Record_HF.command, or use:

    cd ~/Downloads/SSB_RX_Survey_v1_3
    python3 collect_radio.py --device 5 --limit 1 --seconds 10

Then run `python3 collect_radio.py --device 5` for the full survey. No need to stop live listening: this version uses the raw 48 kHz float32 audio feed from the running app and saves exact sample counts to PCM16 WAV, independently of the app's separate recorder. It converts confirmed AF to 16 kHz in the installed app's Python interpreter. Do not change the radio frequency or audio input manually while it runs. If the input is not active, the script starts it with the selected device. It never calls the record/start, record/stop or audio/stop endpoints. The feed remains running after the survey. The shared feed's aggregate dropped-sample counter is monitored conservatively; a rise invalidates the sample, even if another subscriber caused it. This counter does not measure every possible hardware dropout. Do not run another recorder or offline processing job simultaneously.

The survey retains the previous randomized 5 kHz grid, eight probes per band, up to four full samples per band across 80/40/20/15/10 m. Band-scope-guided tuning is not yet implemented. The V12/WebRTC speech screening remains provisional. Keep every session including probes and failed captures (excluded from benchmark until reviewed). Each JSON sidecar records frequency, UTC times, input, raw waveform quality, receiver metadata, screening evidence and state. Results: ~/Downloads/SSB_HF_Noise/. The existing `--plan frequencies.csv` fixed-frequency option remains available.

No TX, PTT, tuner, power or output-audio writes. Actual RX status and app voice/digital state verified before tuning and during/after recording; unknown or active TX aborts. Physical/external TX cannot be prevented by software polling. Ctrl-C closes the WAV and marks the interrupted sample failed. No automatic frequency restoration.

Fourteen local tests passed, including actual loopback chunked HTTP WAV capture, incomplete-stream preservation, mocked tuning, TX guard, screening and survey selection. Real radio/PortAudio behavior is unverified. This is a collector-only update: no Speech Lab firmware or spectral filter changes.
