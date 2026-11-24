# IC-7300 radio-server hardware validation — 2026-11-24

## Scope and setup

Receive-only testing was conducted on the Mac attached to IC-7300 serial number
`02007443`. USB enumeration identified `USB Audio CODEC` (Burr-Brown/TI), with
CoreAudio input device 5 and output device 4. The output device was not used;
local playback used MacBook Pro Speakers (device 8). The serial interface was
`/dev/cu.usbserial-113110`, 115200 baud, CI-V address `0x94`.

The existing `ssb.radio.ic7300.civ.CIV` driver opened the port and returned
VFO `3,518,400 Hz` and mode `USB`, filter 1. Only read commands were issued.
The standalone server was started without `--allow-tune`; no frequency, mode,
PTT, or RF transmit command was sent. The radio remained in receive.

Capture and local playback used 48 kHz, mono float32, one 12-second run per
block size, with `--input af`. The first sweep ran with the server AF receiver
(the default optional AF filters remain off); a second 15-second run at each
profile's default block enabled `--legacy-dsp conventional`. Probe and playback
clients ran concurrently on localhost. ADC-to-callback and callback-to-client
figures use the same Mac monotonic clock. They are stream diagnostics, not an
RF-to-speaker acoustic measurement. No LAN, iPad, or waterfall load was included.

The host sandbox initially denied audio/serial device access and local socket
binding. With approved access to the attached devices, CoreAudio enumerated the
CODEC and the radio driver succeeded. The first unit-suite attempt had 13/14
passing; the browser control test could not bind its local test socket. Rerunning
with local socket access passed all 14 tests.

## Capture block sweep

All runs used contest profile and the specified block override. PortAudio's
reported input latency closely matched the estimated ADC-to-callback median.

| Samples | Block duration (ms) | Packets / 12 s | Missing | Input overflows | ADC→callback median / p99 / max (ms) | Callback→client median / p99 / max (ms) | PortAudio input latency (ms) | Software playback underruns / overruns / gaps | PortAudio output underflows |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 | 1.333 | 9,000 | 0 | 0 | 4.415 / 4.456 / 4.875 | 0.221 / 0.428 / 1.256 | 4.417 | 0 / 5 / 0 | 0 |
| 128 | 2.667 | 4,500 | 0 | 0 | 5.747 / 5.785 / 5.821 | 0.276 / 0.480 / 2.014 | 5.750 | 0 / 2 / 0 | 0 |
| 256 | 5.333 | 2,250 | 0 | 0 | 8.435 / 8.449 / 8.461 | 0.338 / 0.565 / 1.445 | 8.417 | 0 / 2 / 0 | 0 |
| 512 | 10.667 | 1,125 | 0 | 0 | 13.823 / 13.864 / 13.882 | 0.391 / 0.629 / 1.322 | 13.750 | 1 / 2 / 0 | 0 |
| 1024 | 21.333 | 563 | 0 | 0 | 24.499 / 24.536 / 24.555 | 0.436 / 0.668 / 1.678 | 24.417 | 563 / 2 / 0 | 0 |

The audio packet stream itself had no missing sequence numbers or input
overflow flags in these runs. Playback was stable through 256 samples. At 512
samples one client underrun occurred. At 1024 samples the client underruns on
each received block: the 21.33 ms packet cadence cannot be sustained with the
contest client's 12 ms target and 25 ms maximum buffer. A larger block setting
therefore is not currently suitable for contest playback even though capture
reported no PortAudio overflow. The buffer ratio remained close to 1.0; no
meaningful long-term clock-drift conclusion follows from 12 seconds.

## Conventional server DSP and local playback

The unchanged conventional worklet pipeline ran in its bounded Node worker.
Raw audio and processed listening were subscribed independently. The nominal
algorithm lookahead comes from the current 1024-point contest and 2048-point
normal settings; it is listed separately because the transport probe timestamp
does not include that signal delay.

| Profile / block | Processed blocks | Worker completed / dropped / error | Capture overflow / eviction / expiry | ADC→client median / p99 / max (ms) | Callback→client median / p99 / max (ms) | DSP nominal delay (ms) | Software playback underrun / overrun / gap | PortAudio output underflows | Output device latency (ms) |
|---|---:|---|---|---:|---:|---:|---:|---:|
| Contest / 256 | 2,848 | 2,848 / 0 / none | 0 / 0 / 0 | 8.688 / 8.946 / 9.723 | 0.261 / 0.515 / 1.317 | 21.333 | 0 / 2 / 0 | 0 | 19.292 |
| Normal / 512 | 1,441 | 1,441 / 0 / none | 0 / 0 / 0 | 14.180 / 14.492 / 34.383 | 0.361 / 0.685 / 20.586 | 42.667 | 1 / 0 / 0 | 0 | 21.958 |

Both streams were continuous by sequence number during the probe interval.
PortAudio reported no output-device underflows in any run. The normal run
contained one callback-to-client outlier of 20.586 ms and one software buffer
underrun. Contest transport and worker counters were clean apart from two
software client buffer overruns.

Adding nominal DSP delay, ADC-to-client transport age, the observed playback
buffer occupancy, and PortAudio output latency gives an indicative chain near
62.9 ms at contest median and 116.1 ms at normal median. This sum is not a
measured acoustic latency: CoreAudio output latency is a driver report, and no
physical loopback or identifiable injected waveform was recorded. It indicates
that the current contest chain cannot be claimed to meet 50 ms; normal's median
estimate is below 150 ms, but the p99/max and end-to-end acoustic requirement
remain unverified.

## Artifacts

Raw probe and playback JSON files are retained alongside this report:

- `capture-contest-b{64,128,256,512,1024}.json`
- `playback-contest-b{64,128,256,512,1024}.json`
- `dsp-contest-b256-probe.json`, `dsp-contest-b256-playback.json`
- `dsp-normal-b512-probe.json`, `dsp-normal-b512-playback.json`

## Conclusions and next work

The attached USB codec and CI-V serial port are accessible with device
permission; read-only CI-V access was confirmed. The current standalone receive
server, bounded conventional DSP worker, and native playback client all ran on
hardware. The observed contest capture and client defaults are suitable for
continued work at 256 samples, but the 1024-sample contest test exposes a
playback buffering incompatibility. Investigate packet-to-playback priming and
occupancy handling before using large capture blocks.

The two latency limits are **not validated**. Next hardware pass should use an
identifiable low-level test waveform and simultaneous physical/loopback output
recording, run for at least ten minutes, repeat the normal profile, and include
CAT/scope load. Keep raw and processed streams independent. Browser/iPad,
trusted HTTPS/LAN, waterfall load, and adaptive clock-drift tests remain open.
The original application was not changed; no DSP coefficients or established
algorithm settings were modified during these tests.
