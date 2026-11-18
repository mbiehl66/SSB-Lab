# SSB Speech Lab 4.5.11 — compact Inputs and reset behaviour (2026-11-17)

## Interface selector moved into Inputs

The rig **Interface** selector no longer sits in the band-scope row, where its
intrinsic width pushed the band buttons out of view. It is now a standard
`.control` field in the Inputs panel, directly under the source row:

```html
<div class="control input-interface">
  <label for="rig-owner">Interface</label>
  <select id="rig-owner">…</select>
</div>
```

CSS caps it at 220 px (100 % below 520 px), matching the other compact fields.
The band-scope row now contains only `#rig-band-buttons`, which takes the full
width again.

Verified in the browser: `#rig-owner` is inside `.source-compact` and absent
from `.rig-band-row`; nine band buttons render with the band row visible; the
selector measures 220 px on the desktop layout and full width on a narrow
viewport.

## Reset decode keeps the transcript

`digitalReset(clearText=false)` now stops and restarts the decoder without
clearing `digitalTextRaw` / `digitalChannels`. After the restart it reads the
current server sequence (`/api/digital/text?since=0`) into `digitalCursor`, so
the preserved transcript is not appended twice.

A fresh transcript is still produced when the input changes:

- mode dropdown → `digitalReset(true)`
- fldigi-driven mode change → `digitalReset(true)`
- file import → `digitalReset(true)`

The **Reset decode** button calls `digitalReset()` and keeps the text.

Verified in the page: `digitalTextRaw` set to `CQ CQ DE N0CALL` survives
`digitalReset()` with the rendered highlight intact; `digitalReset(true)`
clears it. No console errors.
