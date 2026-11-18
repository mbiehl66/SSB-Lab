# SSB Speech Lab 4.5.12 — compact Inputs panel (2026-11-17)

## Layout

The Inputs panel now uses the same `live-stack` / `live-row` grid as the Noise
filters fields: a 72 px label column and one compact control line.

| Row | Content |
|---|---|
| Source | Audio file / Live audio, Play (or Mute), Record |
| Interface | CI-V · IC-7300 / flrig / Hamlib KX2 / KX3 |
| Input (live) | current device label, **Change device**, Set IF, Sideband |
| File (file mode) | file picker and position slider |

- The previous large source fieldset (18 px radios, 10–13 px padding) is now
  13 px radios with 3–8 px padding inside a single row.
- `Change device` is a compact `<details>` summary; Rescan and OK stay inside
  it. The live device list still collapses on OK.
- The `Monitoring Conventional DSP…` line (`#live-status`) is hidden. It stays
  in the DOM for the remote/status bridge and error paths, but never occupies
  layout; transient messages use the existing message bar.
- The Inputs panel no longer uses the `hero` gradient, matching the other
  control panels.

Measured in the browser (1280 px viewport): panel height **177 px** for the
three rows, source row 24.5 px, Interface select 25 px. At 390 px the panel
wraps to **260 px** with no horizontal overflow (`scrollWidth == innerWidth`).

Input-row details:

- The current device shows its name only — no `Auto input:` / `Manual input:`
  prefix.
- The sideband button reads `SSB` in auto mode and cycles `SSB → USB → LSB →
  SSB`; the separate `AUTO` hint is gone. It stays at the right edge of the
  input row.
- Mute/Play and Record are grouped and pushed right (`margin-left: auto`), so a
  gap opens after the Live audio choice.

Verified: `#rig-owner` is in the Inputs stack; `#live-status` computes
`display: none`; band row still renders nine buttons; file and live panes both
fit; no console errors. Device label is `USB Audio CODEC`; the sideband button
reports `SSB/USB/LSB` in that order; the Live-audio-to-Mute gap measures
~200 px on the desktop layout; the sideband button's right edge matches the
panel's right edge.
