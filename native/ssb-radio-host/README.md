# SSB Speech Lab: Rust program for the computer at the radio

A test version. It shows the usual SSB Speech Lab interface on any computer of your network, and filters the radio's sound and controls the radio on the computer that is connected to it. The browser only plays the finished sound and draws the display. The plan is in [PLAN.md](PLAN.md).

The installed application is still needed on the radio computer: it reads the sound card and runs DPDF, the digital modes and the transmit audio. This program starts it, and closes and restarts it if it is already running (not while it records or transmits). The installed application is not changed, and works without this program as before.

## Run it

```sh
ssb-radio-host
```

It opens the interface in the browser of this computer, and prints its address and the link with a key for every other computer. Starting it again opens the page of the running program. `--no-browser` starts it without a page. No page has to be open on the radio computer. The application's own icon and address then lead to this program's page.

- **Certificate warning:** the link for other computers is encrypted with a certificate that this program or the application made itself. The browser warns once: choose Advanced, then continue. The second link works without the warning but is not encrypted. Never open the port to the internet.
- **Sound input:** the radio's `USB Audio CODEC` is found by itself. If there is none, nothing is played, and the page asks you to choose the input under *Change device*. The choice is kept on the radio computer. The microphone is never used by itself.
- **Several laptops at once:** every page has its own filters, volume and DPDF. The radio is shared: a new frequency or sideband appears on all pages. Only one page can transmit, decode text or feed fldigi at a time. DPDF needs its processor time once for each page that uses it.
- **Transmit safety:** the transmission ends when its page closes, when that page is not heard for 6 seconds, when the application or this program ends or is killed, and when an unplugged radio is connected again. This is no substitute for the radio's own time-out timer.
- **Settings** are kept on the radio computer (`interface-settings.json` in the application's data folder). A new laptop starts with those used last. The microphone and similar choices stay in each browser.
- **Radio connection:** CI-V for the IC-7300, Hamlib for the KX2 and KX3, or flrig, as chosen under *Interface*. On Linux the IC-7300 is found by its name; on Windows set `SSB_LAB_CIV_PORT`, for example to `COM5`. `ssb-radio-host --app-radio` leaves radio control to the application.
- **Mac:** the first start asks for access to the microphone, which includes USB audio inputs. The program is not signed: open it from Terminal. If macOS blocks a downloaded copy, run `xattr -d com.apple.quarantine ssb-radio-host`.
- **Windows and Mac firewall:** allow incoming connections for the program.
- It uses port 50040. Other options: `ssb-radio-host --help`.

`ssb-radio-host --simple` shows a small test page without the application. `--device "NAME"` and `--file SOUND.wav` do the same with this input or a 48 kHz WAV file, and `ssb-radio-host devices` lists the inputs.

## Where the work is done

| Part | Place |
|---|---|
| Blanker, bandpass, notches, combs, CF, time gate, 12 kHz IF decoder, output limiter | This program |
| Finding notches and combs, curves, waterfall, meters, volume limiter after the filters | The browser, as before |
| Radio control, band scope, meters, switching the transmitter | This program |
| DPDF, voice detection, recording, digital decoding, transmit audio | The application on the radio computer |
| Filters while DPDF, a digital mode or a trial option (MVDR, wide noise, v12 gate protection) is on | The browser, as before. The change takes about a second |

With voice transmit from another laptop, the page uses the microphone of that laptop, which needs the encrypted link.

The connection carries about 3.5 Mbit/s, or 4.5 Mbit/s with the furnace comb.

## Build and test

Needs Rust 1.85 or later and a C compiler, and on Linux `libasound2-dev`.

```sh
cargo build --release
cargo test --release
node --test tests/compare.cjs tests/graph.cjs tests/network.cjs tests/interface.cjs
python3 tests/rig.py   # Linux and macOS
```

`tests/compare.cjs` and `tests/graph.cjs` run the application's own audio worklets and this program with the same input and settings and compare every sample, every display signal and every message. `src/dsp/` is a port of `ssb/kernel/kernel.c` and its JavaScript: change both together. `src/dsp/graph.rs` corresponds to `ssb/audio/dsp_worker.js`. `tests/network.cjs` checks the simple page's connection, `tests/interface.cjs` the interface with a stand-in for the application.

`tests/rig.py` sends the same requests to the application's own radio modules and to this program, with a simulated IC-7300, `rigctld` and flrig, and compares every answer and CI-V command. `src/rig/` is a port of `ssb/radio/`. `src/launcher.py` starts the application so that its transmitters key the radio through this program.

`src/page_settings.js` is added before the page's scripts and `src/page_addition.js` after them. The latter is added to the application's page when it is served. It replaces functions of `interface.html` by name, so a change there can need a change here. The installed application needs no update for it. The program also replaces the DPDF stage (`neural_worklet.js`) of applications from before the correction of the doubled voice. GitHub builds the program for Linux, Windows and both kinds of Mac after every push; the files are under Actions, at the bottom of a run.

`cpal`, the library for sound cards, must stay at 0.16: version 0.18 needs macOS 14.
