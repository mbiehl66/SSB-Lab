# Hamlib files

Hamlib is separate, free software and is not included with SSB Speech Lab. Each
operator installs it: `brew install hamlib` or `sudo port install hamlib` on a
Mac, `sudo apt install libhamlib-utils` on Debian or Ubuntu, or the installer from
<https://github.com/Hamlib/Hamlib/releases> on Windows. The app looks for
`rigctld` in `PATH` and the usual installation folders. macOS updates keep the
copy that earlier versions placed in `hamlib/bin/`.

One installation serves every supported radio. A radio is selected by its **model
number**; there are no per-radio Hamlib files. `profiles/` holds this app's own
settings for a radio: model number, serial speed and an optional serial device.

To add a radio, find its number with `rigctl -l` and save a file such as
`ft891.json` in the `Hamlib` folder of the user data directory
(`~/Music/SSB Speech Lab/Hamlib` by default):

```json
{"name": "Yaesu FT-891", "model": 1036, "baud": 38400}
```

A file there replaces an included profile of the same name. An Icom radio with a
non-default CI-V address also needs `"civ_address"` as a decimal number.

Relevant stable models from `rigctl -l`:

| Rig | Model | Backend |
|---|---:|---|
| Icom IC-7300 | 3073 | `icom` |
| Elecraft KX2 | 2044 | `kenwood` |
| Elecraft KX3 | 2045 | `kenwood` |

## Serial-port ownership

Only one process can read a serial port. On the IC-7300 the app's CI-V transport
keeps the USB CI-V port open for band-scope frames (0x27 0x00), which Hamlib
does not expose. The Hamlib adapter therefore refuses to start the IC-7300
profile while CI-V owns the port; use CI-V for that radio, or point Hamlib at a
second CAT transport (CI-V remote jack) if one exists. KX2/KX3 have no CI-V
scope stream, so Hamlib owns their serial port.

## Selection

The **Interface** menu offers `CI-V · IC-7300`, `flrig` and one Hamlib entry per
profile, and opens these instructions with **Set up Hamlib…**. Selecting a Hamlib
radio starts `rigctld` and asks for the serial device. The existing rig endpoints and PTT path
then use Hamlib; CI-V remains the IC-7300 owner.

## API

The backend lives in `ssb/radio/hamlib.py` and talks to `rigctld` over TCP.

- `GET /api/radio/hamlib` — install state, version, profiles, selected profile,
  daemon status and last error.
- `POST /api/radio/hamlib/select` `{"profile":"kx3"}` — remember a profile.
- `POST /api/radio/hamlib/start` `{"profile":"kx3","device":"/dev/cu.usbserial-XXXX"}`
  — start `rigctld` for that rig (IC-7300 refused while CI-V owns its port).
- `POST /api/radio/hamlib/stop` — stop the daemon.
- `POST /api/radio/owner` `{"owner":"kx3","device":"/dev/cu.usbserial-…"}` —
  the normal owner switch (also `civ` and `flrig`).

The adapter exposes VFO, mode, PTT and meter over the standard `rigctld`
protocol. Band scope, IF filter and IC-7300 CI-V specifics remain in
`ssb/radio/ic7300/`.
