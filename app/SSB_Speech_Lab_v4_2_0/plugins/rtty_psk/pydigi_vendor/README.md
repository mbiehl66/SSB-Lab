# pydigi PSK31 and corrected RTTY staging — 2026-11-20

This directory contains an isolated **BPSK31 and corrected RTTY**, GPL-3.0-or-later,
source-attributed port of
[ckoval7/pydigi](https://github.com/ckoval7/pydigi) at upstream commit
[`99646af82ab2ddb7b274bc731ace64ec792bc883`](https://github.com/ckoval7/pydigi/commit/99646af82ab2ddb7b274bc731ace64ec792bc883).

## Scope and provenance

Vendored: `modems/psk_decoder.py`, the PSK-relevant `PhaseAFC` portion of
`core/afc.py`, `core/oscillator.py`, `core/dcd.py`, and
`varicode/psk_varicode.py`. An application-specific
`StreamingPSK31` provides continuous 48 kHz -> 8 kHz conversion and
persisting per-session DSP state. The follow-up RTTY fix adds
`modems/rtty_decoder_fixed.py`, `varicode/baudot.py`, and
`rtty_streaming.py` with per-character start-bit synchronization.
See [RTTY_FIX.md](RTTY_FIX.md). No QPSK, 8PSK, 8PSK-FEC,
Throb or pydigi CW decoder was added.

## PSK31 safety constraints

- `PSKDecoder` defaults to **`afc_enabled=False`** and the streaming
  constructor explicitly disables it. Upstream pydigi's AFC loop accepts
  hard-decision outliers into its frequency integrator.
- We additionally reject errors outside +/- pi/2 in the vendored
  `PhaseAFC.update()` for consistency with fldigi's `psk::phaseafc()`.
  **This gate alone is not a validated reason to re-enable AFC**:
  pydigi also reapplies the cumulative offset to the already-adjusted NCO.
- The user-reported 77-character PSK31 decode was exact with AFC off. A
  194-character stress test degraded around character 81 even with AFC off.
  This second defect remains **unresolved** (symbol timing is a hypothesis).
- For ongoing contacts the text output inserts a non-probabilistic
  constellation-metric warning approximately every 80 characters. It is
  informational only, not a validated character-confidence or resync fix.
- The built-in BPSK31 path keeps one NCO/FIR/bitclk/varicode state per
  active DigitalSession; it does not recreate it per browser HTTP feed.
- The actual connected repository uses Python `app.py`/`digital.py`
  and HTTP `/api/digital/feed`; it does not contain the specified
  `server.mjs` WebSocket or `decoders/rtty-fldigi/` paths.

## Validation

After installing the app's existing NumPy/SciPy requirements, run:

```bash
cd app/SSB_Speech_Lab_v4_2_0
python -m unittest discover -s tests -p 'test_psk31_pydigi.py'
```

These tests cover AFC outlier gating, default AFC-off and chunk-invariant
streaming output/state, not an independently verified real-radio QSO.
For production acceptance, also run genuine 77- and 194-character reference
signals with measured character error rate at the selected PSK31 audio carrier and controlled offsets.

## RTTY candidate

**Follow-up:** The corrected decoder is wired to the existing `rtty`
mode on the *draft feature branch only*. The production/base branch is
unchanged. Its 12 automated synthetic and DigitalSession integration
tests passed, including exact 26/86/560-character transcripts and 0/5 dB
simulated AWGN, US-TTY apostrophe at 2210 Hz, and unequal mark/space
levels. Three real W6IWI on-air recordings were subsequently used for
in-sample optimization: the 20m June 2022 estimated CER dropped from
3.64% to 2.62%; the severely faded 40m March 2022 CER fell from
48.23% to 33.43%. These figures use a reconstructed, not independently
transcribed, reference; **33% CER is still unsuitable for reliable copy**.
Controlled fldigi comparison and out-of-sample on-air validation remain
outstanding. This is not yet a production claim. See [RTTY_FIX.md](RTTY_FIX.md).

**Historical negative baseline:** The original upstream pydigi RTTY
decoder was not adopted as-is. A clean synthetic ITA-2 RTTY
algorithm reproduction at 45.45 baud, 170 Hz shift, mark=915 Hz,
space=1085 Hz, 1 start/5 data/1.5 stop bits failed to reproduce 26-, 86-
and 560-character payloads (and likewise with inverted polarity). We have now also executed the actual pinned upstream
`RTTYDecoder` in GitHub Actions using the independently generated waveform:
- 26-character short: 22 characters output, 6 framing errors; **not exact**.
- 86-character medium: 73 characters output, 13 framing errors; **not exact**.
- 560-character long: 383 characters output, 162 framing errors; **not exact**.

The real-class audit is repeatable via
`../tests/rtty_pydigi_candidate_audit.py` (requires a pinned upstream checkout).
A separate pydigi packaging bug imports nonexistent `psk63f_decoder` from
the package initializer; the audit explicitly bypasses those unrelated
initializers to test the unmodified real RTTY decoder. The upstream RTTY
module initializes a SymbolSlicer but never processes samples with it;
its AFC is also a TODO. Do not rely on the README's unasserted claims of
performance at 5 dB SNR. Neither our synthetic trial nor its failures
establish a precise on-air error rate, but it fails the clean-release gate.

## Licensing and distribution

**GPLv3-or-later obligations carry over** from pydigi, as with
fldigi-derived code. See `../LICENSE` for the license text, preserved per-file
origin notices and modification dates. Before distributing combined
application binaries/source, confirm that the overall distribution,
corresponding source, copyright notices and any bundled dependencies comply
with GPLv3+. SSB Speech Lab itself has a different licence and runs this code only
as a separate program.
