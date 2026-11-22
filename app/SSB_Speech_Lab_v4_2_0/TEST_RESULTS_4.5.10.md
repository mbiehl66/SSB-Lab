# SSB Speech Lab 4.5.10 — capture reset and Hamlib backend (2026-11-17)

## Rescan now resets capture

**Rescan** no longer only rebuilds the dropdown. When live audio is playing it
stops the browser stream, calls `POST /api/audio/reset`, refreshes the device
list, and restarts the same input and browser stream.

`AudioFeed.reset()` closes the current stream, clears the recorder's 20 s
device cache, and (when the file recorder and voice PTT own no PortAudio
stream) calls `sd._terminate()` / `sd._initialize()` to rebuild PortAudio's
device map. A failed or stale device handle is therefore released, and the
previous input is reopened by name so shifted USB device ids are resolved
again.

API: `POST /api/audio/reset` → `{state, devices}`. The old `GET
/api/audio/devices` behaviour is unchanged for callers that only enumerate.

Verified: with capture running on `USB Audio CODEC` (id 5), reset returned
`running: true`, `device: 5`, and nonzero peak/RMS after the restart; the page
stayed in `playing` state and resumed `Monitoring USB Audio CODEC`.

## Hamlib interface

Installed: **Hamlib 4.7.2** (`brew install hamlib`). Hamlib ships one library
and one daemon; there are no per-radio files. Radios are selected by model:

| Rig | Hamlib model | Backend |
|---|---:|---|
| Icom IC-7300 | 3073 | `icom` |
| Elecraft KX2 | 2044 | `kenwood` |
| Elecraft KX3 | 2045 | `kenwood` |

App-local files live in `hamlib/`:

- `profiles/ic7300.json` — model 3073, 115200 baud, CI-V address 148.
- `profiles/kx2.json`, `profiles/kx3.json` — models 2044/2045, 38400 baud;
  the serial device is supplied on start.
- `bin/` — optional bundled `rigctld`/`rigctl`, preferred over `PATH`.

`ssb/radio/hamlib.py` talks the `rigctld` TCP protocol and exposes VFO, mode,
PTT and meter. Endpoints:

- `GET /api/radio/hamlib` — install/version, profiles, selection, daemon state.
- `POST /api/radio/hamlib/select` `{"profile":"kx3"}`.
- `POST /api/radio/hamlib/start` `{"profile":"kx3","device":"/dev/cu.usbserial-…"}`.
- `POST /api/radio/hamlib/stop`.

### CI-V ownership

The IC-7300 has one CI-V USB port and the app reads its 0x27 0x00 band-scope
frames from it. Hamlib cannot share that port, so starting the `ic7300`
profile is refused while `civ.STARTED` is set. CI-V therefore remains the
IC-7300 CAT/PTT/scope transport; Hamlib covers the KX2/KX3 (and any other rig
without a CI-V scope path). A second CAT transport (CI-V remote jack) can be
used with Hamlib if available.

### Verification

`rigctld -m 1` (dummy) on port 4533, then the adapter:

- `get_freq` → 145000000; `set_freq 7100500` → `get_freq` 7100500.
- `get_mode` → `fm/15000`; `set_mode usb 2400` → `usb/2400`.
- `set_ptt 1` → `1`; `set_ptt 0` → `0`; meter returned the dummy level.
- Profile loading reports models 3073/2044/2045 and Hamlib 4.7.2.

## Rig-owner selector

The header's single flrig toggle is replaced by a **Rig** selector:

- `CI-V · IC-7300` — the current CI-V transport and band scope.
- `flrig` — the existing XML-RPC path.
- `Hamlib · KX2` / `Hamlib · KX3` — starts the bundled `rigctld` with the
  KX2/KX3 profile and asks for the serial device once, remembering it in
  `localStorage` and `settings.json`.

`/api/radio/owner` now accepts `civ`, `flrig`, `kx2` and `kx3` plus an optional
`device`. Existing controls follow the active backend: `/api/rig/set`,
`/api/rig/mode` and `/api/rig/meter` use Hamlib when its daemon is running;
`FLRIG.set_vfo`, `FLRIG.key` and `FLRIG.status` do the same, so voice/data PTT
works without a code change in those callers. CI-V still wins for the IC-7300.

Switching saves the preference before touching the port and holds a lock that
`radio_watch` also takes, so the 3 s watchdog cannot close or reopen the port
mid-switch. A failed switch restores the previous owner and reopens its
transport (CI-V retries for up to 1 s).

Verified with the select in the browser and a dummy `rigctld`:

- Selecting `Hamlib · KX3` → `/api/rig` source `kx3`; VFO set/get 7.1005 MHz;
  mode `cw`; meter returned; voice PTT set the dummy's `t` to 1 and back to 0.
- Selecting `CI-V · IC-7300` → source `ci-v` immediately, 7.1192 MHz.
- Selecting KX2 with a missing device returns HTTP 400 and restores CI-V and
  the selector to `civ`.

## Bundled rigctld

`hamlib/bin/darwin-arm64/` contains Hamlib 4.7.2 `rigctld`/`rigctl` plus
`libhamlib.4.dylib` and `libusb-1.0.0.dylib`, with `@loader_path` install names
and ad-hoc signatures. `ssb/radio/hamlib.py` prefers
`hamlib/bin/<os>-<arch>/`, then `hamlib/bin/`, then `PATH`. Verified with
`env -i PATH=/usr/bin:/bin ./rigctld -m 1 -t 4534`: listened, returned
145000000, and accepted `F 7100500`. Empty `linux-x86_64/`, `linux-aarch64/`
and `windows-x86_64/` folders accept drop-in binaries. This is a relocatable
bundle, not a static link (macOS has no portable static Hamlib build); licence
texts are in `hamlib/bin/licenses/`.
