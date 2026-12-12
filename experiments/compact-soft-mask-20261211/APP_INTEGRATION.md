# SSB Lab soft spectral mask integration — 2026-12-12

This note records how the offline soft-mask candidate was adapted to the live SSB Lab conventional chain. The app source is v4.6.02; the existing directory name `app/SSB_Speech_Lab_v4_2_0/` remains unchanged for compatibility.

## Runtime mapping

- The existing **Spectral suppressor** stage now applies a soft gain mask inside the current 48 kHz conventional STFT. It remains part of the normal suppression chain and uses the existing per-stage control and slider; no model, dependency, worklet interface, or chain topology was added.
- The previous 1–10 compound-filter ladder is now a single soft-mask level control. Its shape follows the IC-7300 NR 1–15 mapping report: resample that profile's α values linearly onto ten app levels, normalize `(1−α)/0.8`, and blend 80% of that curve with 20% linear spacing so no two adjacent app levels share a setting. Level 3 is the default and maps to soft-mask strength 0.14444; level 10 maps to 1.0. This uses only the relative light-to-strong progression as guidance; the IC-7300 offline WRR results do not validate the different soft-mask algorithm or its app settings.
- The live app uses `N=2048`, `H=512` in regular mode and `N=1024`, `H=256` in low-latency/Contest mode. The new stage uses the same forward/inverse transforms and overlap-add path as the previous stage. It adds no frame or look-ahead buffering.
- For each bin, it averages the current temporally smoothed power and estimated noise power over that bin and its immediate neighbors (three bins, truncated at DC/Nyquist). It maps the ratio in dB through `sigmoid((ratioDb - 4) / 2)`, applies a floor of `0.10`, then raises the speech-presence estimate to `0.5 + strength` (mask strength 0–1, exponent 0.5–1.5).
- The offline candidate used a gain-smoothing coefficient of 0.6 per 8 ms hop. The live coefficient is `1 - 0.4 ** (hopSeconds / 0.008)`, matching that rate at the app's different hop sizes. The existing app noise PSD estimator is retained. Its **Fast fluctuating broadband-noise tracking** option remains off unless the operator enables it; it can improve tracking of diffuse rises but is marked experimental because faster adaptation can weaken unvoiced speech.
- The settings remembered per band are browser-local: frequency, app mode (`ssb`/`digital`), digital decoder submode, IF sideband selection (`auto`/`usb`/`lsb`), conventional and shared filter controls, chain order, and related options represented by `options()`. A band-button selection uses the saved frequency when it still belongs to that band; otherwise it uses the current mode's band-view centre. Band transitions save the outgoing state and restore a saved incoming state. Native radio sideband follows the manual IF sideband choice in SSB mode; Digital remains USB. Other devices viewing a remote page follow the host's state and do not create local copies.

## Regression checks

Run from the repository root:

```sh
python app/SSB_Speech_Lab_v4_2_0/build_worklets.py
python app/SSB_Speech_Lab_v4_2_0/build_worklets.py --check
node --test tests/cf_spectral_soft_mask.test.cjs tests/radio_band_memory.test.cjs
```

The deterministic synthetic checks cover noise-only attenuation with the broadband tracker enabled, speech-band tone retention with normal and low-latency frame sizes, output meter latency estimates, per-band frequency/mode/settings restoration, and the rule that remote pages do not write local band memory. They do not establish a WER improvement or performance on real radio recordings.

For the fixed-seed 48 kHz white-noise fixture at slider strength 0.7 (bandpass disabled; RMS measured from seconds 3–5), the integrated stage attenuated the output by 0.95 dB in regular mode and 2.79 dB in low-latency mode with the broadband tracker off. With the tracker on, attenuation was 4.08 dB and 11.76 dB, respectively. On the fixed-seed mixture of the same noise and a 750 Hz tone at slider strength 0.65, tone-amplitude retention was 98.56% in regular mode and 94.04% in low-latency mode; the broadband tracker was on. The worklet's frame-length meter reported 43 ms (`N=2048`) and 21 ms (`N=1024`); these are window-length estimates, not total application latency. The automated tests passed all four cases.

## Limitations

- The offline pilot used 8 kHz centered analysis and short development mixtures. The app implementation is causal/overlap-add at 48 kHz and uses the app PSD estimator, so the pilot's WRR values and noise attenuation must not be attributed to this release.
- No live IC-7300/browser test or speech WER/listening evaluation has been run for this integration. In particular, startup and changing-noise behavior should be checked with speech that contains weak /s/, /f/, /t/ and other unvoiced consonants.
- Band memory resides in `localStorage` for the app's browser profile. Clearing browser storage removes these per-band preferences; remote viewers mirror the host but do not persist them.
