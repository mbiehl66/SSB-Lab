# Furnace and solar comb — implementation and test evidence

Test note and media for the two persistent-tone notchers in the SSB Speech Lab
receiver front end. Code lives in the app distribution; the recordings,
prototype outputs and measurements below are the evidence for the behaviour
documented in `app/SSB_Speech_Lab_v4_2_0/TEST_RESULTS_4.5.7.md`.

Both combs are implemented and shipped:

| Comb | Implementation | What it tracks |
|---|---|---|
| Solar | `app/SSB_Speech_Lab_v4_2_0/ssb/interference/solar_comb.js` | Stable multi-tone interference on a 60 Hz lattice (48–220 Hz spacing) |
| Furnace | `app/SSB_Speech_Lab_v4_2_0/ssb/interference/furnace_comb.js` | Dense, drifting blower/furnace lines with no assumed lattice |

They run independently, both feed the same notch stage, and their notch sets
are overlaid when both are enabled. The merged set is capped at 48 notches.

## Solar comb

- 100 ms scans of the 32768-bin analyser; a peak must persist for about 2 s
  and agree with the lattice before it locks. Spacing and phase are smoothed,
  so the comb follows drift (measured about 0.6 Hz/s on a real capture).
- A real comb is present between words: lines seen only in high-energy frames
  are rejected. Measured half-power width must be ≤25 Hz, which keeps broad
  speech formants out of the notch set.
- Notch depth follows each line's measured prominence; no notch is
  extrapolated to a frequency with no observed persistent peak.
- Defaults **off** for new sessions and after Reset; a saved preset may still
  enable it. Switching the interference stage off clears the selection.

Tests (documented in `TEST_RESULTS_4.5.7.md`):

- `LiveAudio_solar.wav` locked 43 lines on the 60.0 Hz lattice.
- `Solar 12.22.wav` locked 42 lines (29 observed, 13 held) on 60.0 Hz.
- Solar plus furnace enabled during playback: both trackers reported locks,
  the merged notch set stayed at the 48 cap, no console errors.
- Noise-only fixtures (furnace, solar, live-solar, radio static) measured a
  0.01–0.11 dB peak-to-floor spread, so the S/N estimate correctly reports no
  signal instead of a false 0 dB.

## Furnace comb

The prototype (`data/other/furnace_comb.py`) measures a local spectral
baseline, finds narrow peaks above it, estimates each peak's width, and
notches the teeth in the same frame. The shipped tracker keeps that model:

- Stateless per scan: `update()` keeps only a status string. Every analyser
  frame is detected and notched on its own, so wandering lines are followed
  instead of associated within a narrow nearest-neighbour window.
- Dedicated 4096-bin analyser (85 ms window, smoothing 0.2) with an 8 ms scan;
  the UI redraw stays at about 10 Hz.
- Local median baseline over ±90 Hz (31 samples), ≥4 dB residual height,
  ≤60 Hz FWHM, merge separation `max(18 Hz, width/2)`, strongest 48 lines.
- Biquad notch width `2×FWHM + 4 Hz` (8–80 Hz) so the −3 dB points cover the
  tooth; depth follows the residual (`score/8`, clamped 0.35–1). Without the
  widening the comb removed about 1 dB and was inaudible.
- Protection band: detection starts at 800 Hz by default. The **filter
  0–800 Hz too** check lowers the floor to 120 Hz (SSB) or 200 Hz (data).
  Enabling Furnace comb forces the interference stage on.

Tests:

| Measurement | Result |
|---|---|
| Prototype, `Furnace 12.24.wav` (62.6 s) | 202,333 tooth detections; median width 46.9 Hz (p10 31.25, p90 62.5); median depth 6.26 dB; output RMS −42.3 → −46.6 dBFS |
| Prototype, `Furnace_2026-11-15_15-01-25_AF(1).wav` (50.2 s) | 160,293 detections; median width 46.9 Hz; median depth 6.21 dB; output RMS −28.3 → −32.2 dBFS |
| Offline hop coverage (previous frame's FWHM+4 Hz set vs current teeth) | 4096 FFT: 0.728 at 100 ms, 0.806 at 33 ms, 0.841 at 16 ms, 0.890 at 8 ms |
| Live browser, both recordings | `Furnace comb: 48 tracked lines` |
| App A/B, 6 s capture from 8 s, furnace off vs on, protection on | 800–3000 Hz −4.77 dB; 120–800 Hz +0.02 dB (48 lines, protected band untouched) |
| After the audibility fix, same A/B | 120–800 Hz +0.11 dB; 800–3000 Hz −4.00 dB; total level −2.01 dB |

Why the comb was initially inaudible: the automatic output level matcher
ignored the RMS-restoration checkbox and restored the 2–3 dB the notches
removed. It is now disabled while either comb runs, so the notched signal is
what reaches the downstream noise filters. The app A/B pair above is the
before/after evidence.

Limits: the prototype removes the line energy, not the broadband furnace
component — total RMS falls about 4–5 dB, not 90%. The notch bank holds at
most 48 lines, and the detector needs a few scans before the status line
reports lines.

## Media

All clips are audio-only MP4/AAC converted from the original 16-bit PCM WAVs
to keep the repository small; the AAC copies are for listening and must not be
used for level measurements. Source recordings and the full WAVs stay under
`data/radio_real/` (not tracked: personal off-air recordings).

| File | Source | Duration | Demonstrates |
|---|---|---|---|
| `media/app-fix-off.mp4` | `app_fix_off.wav` | 5.97 s | App output, furnace comb off, 800 Hz protection on |
| `media/app-fix-on.mp4` | `app_fix_on.wav` | 5.97 s | Same segment, furnace comb on: 800–3000 Hz −4.00 dB, 120–800 Hz +0.11 dB |
| `media/mix-0db.mp4` | `furnace_speech_0dB.wav` | 32 s | 48 kHz, 0 dB furnace-plus-speech mix (speech `fr_40m_7105_20211128.wav` 20–50 s, furnace `Furnace 12.24.wav` 0–30 s) |
| `media/mix-0db-python-comb.mp4` | `furnace_speech_0dB_python_comb.wav` | 32 s | Prototype comb, default −1 dB margin |
| `media/mix-0db-python-comb-strong.mp4` | `furnace_speech_0dB_python_comb_strong.wav` | 32 s | Prototype comb, −8 dB attenuation margin |
| `media/furnace-12-24-python-comb.mp4` | `/tmp/furnace_12_24_comb.wav` | 62.63 s | Prototype comb on the full `Furnace 12.24.wav` recording |
| `media/furnace-aft-python-comb.mp4` | `/tmp/furnace_new_comb.wav` | 50.24 s | Prototype comb on `Furnace_2026-11-15_15-01-25_AF(1).wav` |
| `media/furnace-12-24-summary.txt` | prototype JSON summary | — | Detection counts, width/depth percentiles and parameters for recording 1 |
| `media/furnace-aft-summary.txt` | prototype JSON summary | — | Same for recording 2 |

`app-fix-off/on` are two 6 s captures taken with the app's own Record button,
noise filtering off, level matching off and solar comb off.

## Reproducing

The source recordings are not published. With them under
`data/radio_real/noise_only/`, the prototype runs from the untracked `data/`
tree:

```sh
python3 data/other/furnace_comb.py "data/radio_real/noise_only/Furnace 12.24.wav"
python3 data/radio_real/feedback/furnace_comb_notch.py   # A/B and notch inspection
```

The live path is exercised by opening the app, selecting **Interference
suppression → Furnace comb / Solar comb**, and playing a file or live audio.
The per-frame JSON (about 9 MB per recording) was reduced to the summary files
above; the full JSON is reproducible locally and is not committed.
