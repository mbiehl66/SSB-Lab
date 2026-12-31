# Plan: a Rust program for the computer at the radio

31 December 2026. Goal: any laptop can be connected to the radio, and any other laptop can run the interface in its browser. The sound processing, the sound itself and the layout stay the same.

## How the application works today

- A Python program on the radio computer reads the sound card, controls the radio (CI-V for the IC-7300, Hamlib, flrig), runs the DPDF, voice detection and CW models, and serves the page.
- The **browser on the radio computer** does the sound filtering. That is why a slow browser there means no sound, and why that page must stay open. It also holds the settings.
- Another laptop shows a copy of that page. Its commands go to Python, from there to the browser on the radio computer, and the finished sound takes the same way back.
- The Manager installs Python and its libraries on each computer.

## How it will work

One Rust program on the radio computer reads the sound, filters it, controls the radio and keeps the settings. The present page runs in any browser, plays the finished sound and draws the display. No page has to be open on the radio computer.

The page already has a second sound route in which it only sends settings to the filters and receives finished sound (`worker_audio.js`). The Rust program accepts the same messages. The page can therefore be connected to it without a new layout.

Until everything is moved, the Rust program can pass requests for the missing parts on to the Python program, so that each step is usable.

## Steps

The size is relative to step 1.

| Step | Result | Size |
|---|---|---|
| **1. Sound over the network** (done) | Normal SSB filters in Rust, a simple test page for any laptop, builds for all systems | 1 |
| **2. The real interface** (done) | The present page uses the Rust filters. Adds 12 kHz IF decoding, the curves and waterfall, automatic notches and comb filters, encrypted connection. The Python program still runs beside it for everything else | 2 to 3 |
| **3. Radio control** (built) | IC-7300 (CI-V and band scope), Hamlib radios and flrig. Settings kept on the radio computer; several laptops at once | 2 to 3 |
| **4. DPDF and voice detection** | The same models, run by the Rust program | 2 |
| **5. Transmit, digital modes, recording** | CW, RTTY and PSK decoding, transmit audio and safety limits | 3 to 4 |
| **6. Installer** | The Manager installs one program; Python is no longer needed | 1 to 2 |

After each step you test with your radio before the next one starts. Main changes only when you decide so.

## Risks

- **Delay of the sound.** The filters take 55 ms in Casual and 21 ms in Contest, as today. Playing over the network adds a buffer of about 120 ms in Casual and 50 ms in Contest, which grows if the network is uneven. In Contest on the radio computer itself this can be more than the application needs today. A network cable helps; poor Wi-Fi is the main uncertainty.
- **Old Macs.** Rust still supports macOS 10.12 and later on Intel. The current sound card library needs macOS 14, so the program uses an older version of it. For DPDF, new ONNX Runtime versions have no Intel Mac build, and the usual Rust connection to ONNX Runtime needs a newer version than the 1.16.3 that runs on macOS 10.15. Step 4 needs a solution for this; keeping Python for DPDF on such Macs is the fallback.
- **Unsigned programs.** macOS and Windows warn about programs without a paid signature.
- **Two versions of the filters.** While both exist, a change must be made twice. An automatic comparison with the application's own filters reports any difference.
- **Transmit.** If the network fails during a transmission, the radio computer must stop it by itself. That needs careful tests with a dummy load.
- **Security.** The connection is encrypted with a certificate made on the radio computer, so the browser warns once. An unencrypted link remains for browsers that refuse it.

## Results of step 1

- Same sound: with a 28.6 s receiver recording, more than 99.999% of the samples are identical to those of the application's filters. The largest difference is 0.0000000000000003 of full scale (rounding).
- Processor time for the filters: about 2% of one core on the development computer. The owner's Intel Mac is not measured yet.
- In Chromium on Linux, with a simulated sound card and two pages at once: no gaps in 13 s, also with 5 to 65 ms of varying network delay in each direction.
- Not tested: a real radio or sound card, two real computers, Firefox, Safari.

## Results of step 2

- The usual page runs on any computer with the filters in the Rust program. Its layout and controls are those of the installed application, because that page itself is served.
- Same sound: the complete path with IF decoder, notches and the signals for the display gives the same samples as the application's filters (largest difference 0.000000000004 of full scale). All meter messages are the same too.
- Tested in Chromium on Linux with a simulated sound card: Casual, Contest, DPDF, digital mode, furnace comb, change of laptop, restart of the program, a radio connected later, no radio, Quit. No gaps in 12 s with 3 to 33 ms of varying network delay in each direction.
- Delay from input to speaker, as shown by the page: about 250 ms in Casual and 120 to 160 ms in Contest. Today's application showed about 160 ms in Casual on the same computer. The difference is the buffer against an uneven network.
- Not tested: a real radio or sound card, two real computers, Firefox, Safari, transmit from another laptop, macOS 10.15.

## Results of step 3

- The owner reports that step 2 works with the real radio.
- Same control: with a simulated IC-7300, all tested requests give the same answers and the same CI-V commands as the application, also when the radio refuses or does not confirm. The same holds for the KX2/KX3 commands to a simulated `rigctld` and for flrig.
- Transmit ends within about 1.5 s when its page closes, after 6 s when its network fails, and also when either program is killed.
- In Chromium, two pages at once: own filters without gaps, shared frequency and sideband, DPDF on one of them, the text decoder moving between them, network failure, restart of the program.
- Not tested: a real IC-7300, KX2/KX3 or flrig with this version, Windows serial ports, transmit audio on the air, two real laptops at once.
