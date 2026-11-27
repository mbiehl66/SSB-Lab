# Application changelog

## 4.6.00 — 2026-11-25

- Introduce automatic app-only releases and manifest-managed Run/Update/Rollback launchers. Keep external model files and .venv at their existing path; preserve user data. Use a unique automatic build identifier and source commit for each release.
- New Casual QSO mode from the preceding commits: 20 ms indexed CF mask/spectral 70/70 and DPDFNet-2 8 kHz VAD evidence, 1000 ms look-ahead plus 300 ms transport allowance, speech target -14 LUFS, short uncertain-pause cap 2.5 dB, extended pause ceiling -55 LUFS and maximum 35 dB. No extra buffer in Contest/digital paths; no global input gain change. QSO is selectable and requires local model files.
- Earlier offline WRR validation: 41.02% complete controller versus 37.89% speech-gain-only and 48.05% raw (256 words per condition). Live waveform parity and Mac operation remain to be tested.
- Distribution regression: eight updater tests and Git package fixture passed locally. Automatic release workflow checks worklet consistency and selected JS/Python regression tests. Code rollback does not roll back pip packages or settings. Initial migration requires copying external models once.

### IC-7300 CAT meter display — 2026-11-26

- Retain the existing S-meter field and radio-derived reading; correct the documented S9/+60 dB calibration, refresh at 750 ms (no overlapping browser requests), and clear missing readings. No audio-derived substitute.
- Add compact ALC (% of 120-count reference) and COMP (dB, piecewise interpolation at 0/130/241 counts) readouts to Voice transmit. Native CI-V only for these new TX meters; they are blank in RX or when unavailable. Read actual radio RX/TX status (1C 00), not just app PTT. Existing SWR, power, tune and VOX unchanged; no voltage/current requests. Other radio backends retain their existing S-meter behavior.
- Uses the existing serialized CI-V transport; no audio-path/worklet changes. Polling responsiveness and meter correspondence require live IC-7300 validation; automated regression tests cover mocked responses and scale points.

Future app changes should add entries here before publication.

### Release build corrections

- The first 4.6.00 CI run passed the updater and QSO tests but stopped at packaging a historical `.setup-status.json`. Exclude that setup marker and `.gitkeep` placeholders from the manifest; preserve local setup state.
- The existing digital-mode regression harness lacked the QSO VAD control. Supply the control and add explicit tests for QSO shutoff/restoration and unchanged legacy VAD transitions. Include these tests in release CI. No runtime DSP behavior changed.
