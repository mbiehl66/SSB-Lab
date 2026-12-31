# SSB Speech Lab: Rust program for the computer at the radio

A test version. It receives the radio's sound on the computer that is connected to the radio, filters it there, and sends the finished sound to any browser on the network. The working application in `app/` is unchanged and does not need this program. The plan is in [PLAN.md](PLAN.md).

## Run it

```sh
ssb-radio-host devices             # list the audio inputs
ssb-radio-host --device "NAME"     # listen to the radio
ssb-radio-host --file SOUND.wav    # play a 48 kHz WAV file instead
```

It prints two addresses: one for this computer, and one with a key for every other computer. It uses port 50040, so the application can stay installed. Quit the application first if the audio input can be used by only one program. `--local` allows no other computers.

- **Mac:** the first start asks for access to the microphone, which includes USB audio inputs. The program is not signed: open it from Terminal. If macOS blocks a downloaded copy, run `xattr -d com.apple.quarantine ssb-radio-host`.
- **Windows and Mac firewall:** allow incoming connections for the program.
- The key is the application's own (`Music/SSB Speech Lab/access-key.txt`). Sound and key travel **unencrypted** in this version: use it only on your own network, never through a port opened to the internet.

## What it does now

Normal SSB reception with the page's start settings: adaptive blanker v3 (classic in Contest), bandpass, notches, CF levels 1 to 10, Casual and Contest, output gain and limiter. All connected browsers share the controls.

Not included yet: the application's interface, radio control, 12 kHz IF decoding, DPDF, automatic notches and comb filters (the notch filters exist, the detection does not), digital modes, transmit, recording.

## Build and test

Needs Rust 1.85 or later, and on Linux `libasound2-dev`.

```sh
cargo build --release
cargo test --release
node --test tests/compare.cjs tests/network.cjs
```

`tests/compare.cjs` runs the application's own audio worklets and this program with the same input and settings and compares every sample. `src/dsp/` is a port of `ssb/kernel/kernel.c` and its JavaScript: change both together. `tests/network.cjs` checks access rules, continuous sound and shared controls. GitHub builds the program for Linux, Windows and both kinds of Mac after every push; the files are under Actions, at the bottom of a run.

`cpal`, the library for sound cards, must stay at 0.16: version 0.18 needs macOS 14.
