# SSB Speech Lab: Rust program for the computer at the radio

A test version. It shows the usual SSB Speech Lab interface on any computer of your network, and filters the radio's sound on the computer that is connected to the radio. The browser only plays the finished sound and draws the display. The plan is in [PLAN.md](PLAN.md).

The installed application is still needed on the radio computer: it controls the radio, reads the sound card and runs DPDF and the digital modes. This program starts it if it is not running. The installed application is not changed, and works without this program as before.

## Run it

```sh
ssb-radio-host
```

It prints the address for this computer and the link with a key for every other computer. No page has to be open on the radio computer. Close a page of the application itself (port 50029), so that the two do not use the radio at the same time.

- **Certificate warning:** the link for other computers is encrypted with a certificate that this program or the application made itself. The browser warns once: choose Advanced, then continue. The second link works without the warning but is not encrypted. Never open the port to the internet.
- **Sound input:** the radio's `USB Audio CODEC` is found by itself. If there is none, nothing is played, and the page asks you to choose the input under *Change device*. The choice is kept on the radio computer. The microphone is never used by itself.
- **One page at a time:** the page that was opened or started last uses the receiver. The other one says so, and *Play* takes the receiver back.
- **Settings** are kept in each browser, as in the application. A new laptop starts with the normal settings.
- **Mac:** the first start asks for access to the microphone, which includes USB audio inputs. The program is not signed: open it from Terminal. If macOS blocks a downloaded copy, run `xattr -d com.apple.quarantine ssb-radio-host`.
- **Windows and Mac firewall:** allow incoming connections for the program.
- It uses port 50040. Other options: `ssb-radio-host --help`.

`ssb-radio-host --simple` shows a small test page without the application. `--device "NAME"` and `--file SOUND.wav` do the same with this input or a 48 kHz WAV file, and `ssb-radio-host devices` lists the inputs.

## Where the work is done

| Part | Place |
|---|---|
| Blanker, bandpass, notches, combs, CF, time gate, 12 kHz IF decoder, output limiter | This program |
| Finding notches and combs, curves, waterfall, meters, volume limiter after the filters | The browser, as before |
| DPDF, voice detection, radio control, recording, digital decoding, transmit | The application on the radio computer |
| Filters while DPDF, a digital mode or a trial option (MVDR, wide noise, v12 gate protection) is on | The browser, as before. The change takes about a second |

With voice transmit from another laptop, the page uses the microphone of that laptop, which needs the encrypted link.

The connection carries about 3.5 Mbit/s, or 4.5 Mbit/s with the furnace comb.

## Build and test

Needs Rust 1.85 or later and a C compiler, and on Linux `libasound2-dev`.

```sh
cargo build --release
cargo test --release
node --test tests/compare.cjs tests/graph.cjs tests/network.cjs tests/interface.cjs
```

`tests/compare.cjs` and `tests/graph.cjs` run the application's own audio worklets and this program with the same input and settings and compare every sample, every display signal and every message. `src/dsp/` is a port of `ssb/kernel/kernel.c` and its JavaScript: change both together. `src/dsp/graph.rs` corresponds to `ssb/audio/dsp_worker.js`. `tests/network.cjs` checks the simple page's connection, `tests/interface.cjs` the interface with a stand-in for the application.

`src/page_addition.js` is added to the application's page when it is served. It replaces functions of `interface.html` by name, so a change there can need a change here. The installed application needs no update for it. GitHub builds the program for Linux, Windows and both kinds of Mac after every push; the files are under Actions, at the bottom of a run.

`cpal`, the library for sound cards, must stay at 0.16: version 0.18 needs macOS 14.
