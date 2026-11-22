# SSB Speech Lab 4.5.9 — audio-input rescan (2026-11-17)

The **Live audio device** list in the Inputs panel now has a **Rescan** button
to the left of **OK**.

- It requests `GET /api/audio/devices` immediately, bypassing the 5 s
  enumeration cache, and rebuilds the dropdown from the server's current
  capture devices.
- A manual selection is preserved when its device id still exists. If the
  device disappeared, the list falls back to the remembered device name, then
  the preferred radio input, then the system default, and clears the manual
  flag so capture cannot silently target a stale id.
- The status line reports `Audio inputs rescanned: N devices`, `No audio
  input devices found.`, or the enumeration error. The button is disabled for
  the duration of the scan.
- Enumerating devices does not restart a running capture. **OK** applies the
  selected device and collapses the **Choose a different audio input** block.

Verified in the running app: the button sits between the dropdown and **OK**;
clicking it re-fetches the device list and leaves the current selection intact.

## Live input reliability

- Capture starts are serialized. Two pages (or a page and a remembered-device
  retry) can no longer open the same device concurrently; the loser used to
  fail with `PaErrorCode -9986` and could leave an unreferenced PortAudio
  stream holding the endpoint.
- A stream that fails during `start()` is now stopped and closed before the
  error is returned.
- If PortAudio still reports `-9986` (device unavailable) or CoreAudio
  `-10851` (invalid property) and neither the file recorder nor voice PTT owns
  a stream, the capture rebuilds PortAudio's device cache and resolves the
  requested name again before one final open. This recovers the stale device
  map left after a USB re-enumeration; a fresh process could open the same
  device while the long-running server could not.
- Verified after restarting the app: `POST /api/audio/start` on `USB Audio
  CODEC` returns a running stream (peak/RMS nonzero); the page reports
  `Monitoring USB Audio CODEC`; switching to the MacBook microphone with
  **OK** collapses the details block and restarts capture on that device;
  switching back to the codec does the same.
