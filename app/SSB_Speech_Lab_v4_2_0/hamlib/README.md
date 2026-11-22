# Hamlib files

Hamlib is one LGPL library plus the `rigctl` / `rigctld` tools; there are no
per-radio files to fetch. A radio is selected by its **model number**, and the
compiled backend (`icom`, `kenwood`, ...) knows the protocol. This directory
keeps the app-local part of that setup:

```
hamlib/
  profiles/       one JSON profile per radio (model, serial device, speed)
  bin/            optional bundled rigctld/rigctl; PATH is used otherwise
```

Installed on this machine: Hamlib 4.7.2 (`brew install hamlib`).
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

The header **Rig** selector offers `CI-V · IC-7300`, `flrig`, `Hamlib · KX2`
and `Hamlib · KX3`. Selecting a KX profile starts the bundled `rigctld` and
prompts once for the serial device. The existing rig endpoints and PTT path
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
