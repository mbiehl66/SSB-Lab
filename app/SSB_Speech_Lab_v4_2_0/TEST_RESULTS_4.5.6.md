# SSB Speech Lab 4.5.6 — cw-dit live queue (2026-11-15)

- The cw-dit streaming queue held only 128 blocks (2.56 s), while the skimmer
  needs a 4 s window before it can decode. The queue is now 512 blocks.
- Real Morse clip through the live stream path now emits e.g. `[1860 Hz] R HAMBU`
  after six seconds.
- The default CW mode is now `CW (multi, cw-dit)` when the bundled cw-dit
  binary is available; `CW (built-in)` remains selectable.
- Auto-tune on the same real clip returns 1850 Hz.
- The built-in decoder remains available but is still materially worse on the
  real recordings; use cw-dit or fldigi for live decoding.
