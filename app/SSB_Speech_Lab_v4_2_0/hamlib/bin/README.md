# Bundled rigctld

`ssb/radio/hamlib.py` looks for `rigctld` / `rigctl` in this order:

1. `hamlib/bin/<os>-<arch>/` (for example `darwin-arm64`, `linux-x86_64`)
2. `hamlib/bin/`
3. `PATH`

## Included

`darwin-arm64/` — Hamlib **4.7.2** (`rigctld`, `rigctl`) with
`libhamlib.4.dylib` and `libusb-1.0.0.dylib`. The load commands are rewritten to
`@loader_path`, so the directory is relocatable and does not use Homebrew paths.
The files are ad-hoc signed after patching. This is a self-contained bundle,
not a static link: macOS does not offer a portable static Hamlib build, and the
system libraries it still uses (`libSystem`, `libedit`) ship with macOS.

There are no per-radio binaries. One `rigctld` serves IC-7300 (model 3073), KX2
(2044) and KX3 (2045); the profile chooses the model.

`linux-x86_64/`, `linux-aarch64/` and `windows-x86_64/` are drop-in folders.
Add the platform's `rigctld` (and `rigctl` where available) plus any required
libraries there; no code change is needed. On Linux, a distribution static
build or a copy of the distribution's `rigctld` with its libraries works.

## Licences

Hamlib is LGPL-2.1-or-later (`licenses/hamlib-COPYING.LIB`); the command-line
tools carry GPL terms (`licenses/hamlib-COPYING`). libusb is LGPL-2.1-or-later
(`licenses/libusb-COPYING`). Sources: <https://github.com/Hamlib/Hamlib> and
<https://github.com/libusb/libusb>.
