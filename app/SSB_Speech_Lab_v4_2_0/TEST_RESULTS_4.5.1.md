# SSB Speech Lab 4.5.1 — PTT hold and output boost (2026-11-15)

## PTT hold

- Mouse and keyboard holds now share one client-side hold set. PTT is sent on
  the first held source and released only when the last source is released.
- Mouse: pointer capture on `#voice-ptt`; release on pointerup, pointercancel,
  lost pointer capture, or a window-level pointerup fallback.
- Keyboard: Space keydown/keyup anywhere outside text inputs, selects and
  contenteditable fields; Space is prevented from scrolling the page.
- Backend `/api/voice/ptt` now serializes on/off calls with a lock so a fast
  release cannot be overwritten by the earlier press opening the audio stream.
- Inline UI JavaScript passes `node --check`; the voice backend compiles.

## Output boost

- Default output boost is now **1.5×** (about +3.5 dB), down from 2.0×.
- The automatic distortion guard still steps down in 0.1× increments toward
  1.0× and replaces the RMS activity line with a red bold warning.
- UI graph creation and initial state both use 1.5×.

## Limits

No RF transmission was keyed during this automated pass. The PTT hold state
machine was verified in source and by syntax checks; an operator test is still
needed for actual CI-V/flrig timing and on-air audio.
