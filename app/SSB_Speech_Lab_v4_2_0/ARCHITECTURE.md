# SSB Speech Lab — package architecture

Every major function is its own package under `ssb/`. Change the package that
owns the function; do not edit another package's internals for a local change.

## Package map

| Package | Owns | Change here for |
| --- | --- | --- |
| `ssb/server/` | HTTP/HTTPS listeners, access key and TLS, request dispatch | transport, ports, access rules |
| `ssb/interface/` | `interface.html`, remote-control bridge, host lease, monitor broadcast, version/status/quit | page behaviour, remote mirroring, UI-only endpoints |
| `ssb/audio/` | live capture feed, recorder, upload/import conversion, spectrum/source serving, output RMS worklet | device capture, recordings, file conversion, output metering/limiting |
| `ssb/radio/` | serial-port ownership (CI-V, flrig, Hamlib), flrig process control and PTT, Hamlib profiles | rig ownership, flrig/Hamlib lifecycle |
| `ssb/radio/ic7300/` | CI-V CAT, band scope, IF detection and IF demodulation | anything IC-7300 specific |
| `ssb/suppression/cf/` | conventional/spectral suppression, live worklet chain, offline pipeline and job state, self-test | conventional NR, offline processing, level handling |
| `ssb/suppression/neural/` | DPDFNet/RNNoise stream backends, neural worklet, VAD, session transport | neural engines, VAD, inference protocol |
| `ssb/interference/` | impulse blankers, notch/bandpass front end, solar-comb tracker | blanking, notches, band edges, front-end worklet |
| `ssb/digital/` | DeepCW CW, fldigi bridge, RTTY/PSK/Olivia, transmit, RumLogNG logging | digital modes only |
| `ssb/support/` | URL router, external application discovery/launch | shared plumbing |

`ssb/config.py` holds paths, environment switches and the settings file. It
imports no package and is the bottom of the graph.

## Rules

- **One owner per function.** A change to the IC-7300, a suppression engine,
  the interface or a digital mode touches only that package.
- **Routes register themselves.** A package decorates its handlers with
  `@ROUTER.get('/api/…')` / `@ROUTER.post('/api/…')` and registers static files
  with `ROUTER.asset('/name.js', path)`. There is no central route table.
- **Imports point downwards.** A package may import `ssb.config`, `ssb.support`, and another package's explicitly published `service.py` API. Internal mutable state, route handlers and private implementation objects must not cross package boundaries.
- **Runtime architecture is unchanged.** Packages are a source-layout change:
  URL paths, worklet names, audio graph ports and control messages stay stable.

## Worklets

`build_worklets.py` concatenates package sources into standalone bundles in
`worklets/`; edit only the sources under `ssb/`, then:

```sh
python3 build_worklets.py          # regenerate
python3 build_worklets.py --check  # verify, used by the launcher
```

Bundles: `front_end_worklet.js` and `live_worklet.js` share the interference
stages; `neural_worklet.js` adds the neural stage; `output_worklet.js` and
`pcm_source_worklet.js` come from `ssb/audio/`.

## Adding a feature

1. Pick or create the owning package.
2. Add the module there and register its routes/assets from the package's
   `routes.py`.
3. Import the package's route module in `ssb/server/__init__.py` if it is new.
4. Verify with `python3 build_worklets.py --check`, then start the app and
   exercise the page.

## Browser UI modules (phase 1)

`ssb/interface/js/*.js` contains the browser UI in separately owned feature
sources. `build_frontend.py` generates a single `ssb/interface/app_ui.js` classic
script in source order, retaining the original shared JavaScript scope and event
handlers. Do not edit the generated file. The HTML holds markup only and loads
`styles.css`, `digital_ui.js` and `app_ui.js` as external assets.

```sh
python3 build_frontend.py
python3 build_frontend.py --check
```

The next UI contract migration may replace shared globals and inline handlers
with explicit feature APIs, but must be regression-tested independently.

## Phase 3: explicit package contracts

- `ssb/suppression/cf/service.py` is the public offline-job API for selection,
  processing arbitration, selected source, results, and status snapshots.
  Only the CF package directly accesses `JOB`.
- `ssb/audio/service.py` exposes recording status and lifecycle controls
  without exposing `RECORDER` to other feature packages.
- `ssb/radio/service.py` exposes serial ownership safety checks and PTT.
  Digital modes no longer inspect IC-7300 CI-V global state directly.
- `ssb/radio/if_audio.py` exposes IF classification/demodulation to the
  audio conversion package without importing IC-7300 implementation paths.
- `ssb/server/network.py` owns LAN listener lifetime; `server/control.py`
  exposes asynchronous listener shutdown. App startup remains the composition root.

### Frontend contracts

`interface.html` now uses declarative `data-ssb-handler` markers instead
of executable inline event attributes. The maintained
`ssb/interface/js/dom_events.js` binds the original handlers through
`addEventListener` and is last in the frontend bundle. The browser build ID
comes from rendered HTML's `data-ui-build` attribute.

The classic-script bundle still deliberately retains the original shared
lexical scope and audio-node initialization order. It is not yet a collection
of independently imported ES modules. Further state isolation must be
paired with full browser/audio-graph regression tests. AudioWorklet modules
remain standalone with no dynamic per-sample imports.

### Enforcement

GitHub Actions compiles Python, tests public service contracts, checks
cross-package private imports using AST, verifies deterministic bundles,
checks browser event registration, and runs mode-switch regressions.
