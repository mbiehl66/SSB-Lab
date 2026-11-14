# SSB Speech Lab — package architecture

Every major function is its own package under `ssb/`. Change the package that
owns the function; do not edit another package's internals for a local change.

## Package map

| Package | Owns | Change here for |
| --- | --- | --- |
| `ssb/server/` | HTTP listener and request dispatch | transport and dispatch |
| `ssb/interface/` | `interface.html`, version/status endpoints | page behaviour, UI-only endpoints |
| `ssb/audio/` | recorder, upload/import conversion, spectrum/source serving, output RMS worklet | recordings, file conversion, output metering/limiting |
| `ssb/radio/ic7300/` | IF detection and IF demodulation | anything IC-7300 IF specific |
| `ssb/suppression/cf/` | conventional/spectral suppression, live worklet chain, offline pipeline and job state, self-test | conventional NR, offline processing, level handling |
| `ssb/suppression/neural/` | DPDFNet/RNNoise stream backends, neural worklet, VAD, session transport | neural engines, VAD, inference protocol |
| `ssb/interference/` | impulse blankers, notch/bandpass front end, solar-comb tracker | blanking, notches, band edges, front-end worklet |
| `ssb/support/` | URL router | shared plumbing |

`ssb/config.py` holds the shared paths. It imports no package and is the
bottom of the graph.

## Rules

- **One owner per function.** A change to the IF path, a suppression engine or
  the interface touches only that package.
- **Routes register themselves.** A package decorates its handlers with
  `@ROUTER.get('/api/…')` / `@ROUTER.post('/api/…')` and registers static files
  with `ROUTER.asset('/name.js', path)`. There is no central route table.
- **Imports point downwards.** A package may import `ssb.config`,
  `ssb.support`, and another feature package's public API (for example
  `ssb.suppression.cf.job`). It never reaches into another package's private
  state or route handlers.
- **Runtime architecture is unchanged.** Packages are a source-layout change:
  URL paths, worklet names, audio graph ports and control messages stay stable.

## Worklets

`build_worklets.py` concatenates package sources into standalone bundles in
`worklets/`; edit only the sources under `ssb/`, then:

```sh
python3 build_worklets.py          # regenerate
python3 build_worklets.py --check  # verify, used by the launcher
```

## Adding a feature

1. Pick or create the owning package.
2. Add the module there and register its routes/assets from the package's
   `routes.py`.
3. Import the package's route module in `ssb/server/__init__.py` if it is new.
4. Verify with `python3 build_worklets.py --check`, then start the app and
   exercise the page.
