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
- Enumerating devices does not restart a running capture. **OK** still applies
  the selected device.

Verified in the running app: the button sits between the dropdown and **OK**;
clicking it re-fetches the device list and leaves the current selection intact.
