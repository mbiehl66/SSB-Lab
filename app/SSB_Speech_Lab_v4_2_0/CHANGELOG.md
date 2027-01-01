## Rust program: opens the interface by itself — 2026-12-31

Version 0.3.2 of `native/ssb-radio-host`, on the branch `claude/project-thread-tewt17`, not in the released version. The installed application already opened its page on start and is unchanged.

- The program opens the interface in the standard browser of the radio computer as soon as it is ready. Starting it again while it runs opens the page of the running program instead of an error message.
- `--no-browser` or `SSB_LAB_NO_BROWSER=1` prevents it, for a radio computer without a screen.
- Version 0.3.1 serves the corrected DPDF stage and Noise S display, described below, also to installed applications of an earlier version.
- Test: `tests/interface.cjs` checks both starts with a stand-in for the browser on Linux. Not tested with a real desktop on macOS or Windows.

## No second voice with DPDF on weak signals, and Noise S below the radio's range — 2026-12-31

- **Fixed: a weak second voice behind the DPDF voice.** With Wet at 95%, 5% of the unfiltered sound is mixed in. It must be delayed as much as DPDF delays its own output. That delay was estimated from the sound by correlation. It was taken as 0 for the first seconds or until a clear voice came, and jumped to wrong values on weak signals. The unfiltered voice was then up to 67 ms away from the filtered one, and as loud as or louder than it where DPDF attenuated strongly.
- The delay of DPDF is constant: 2654 samples (55.3 ms), for DPDF-8 and DPDF-2, blocks of 20, 30 and 40 ms, and strong and weak voices. This value is now used from the first sample. The estimate and its code are removed, also from `kernel.c`. Models, Wet setting, filters and total delay are unchanged. Blocks that arrive too late are also replaced with aligned sound.
- **Noise S** showed 0.0 when the band noise is below what the radio's S-meter can show. Published measurements of the IC-7300 give no reading below about -98 dBm with the preamp off. The page now shows `<0.5`. The estimate itself is unchanged, and correct with a simulated radio at S3 to S4. That this is the cause at the owner's radio is not confirmed.
- Tests: `tests/test_dpdf_native.py` measures the delay of the real models; `tests/kernel.test.cjs` checks that mixed sound is aligned to the sample from the start. With speech in noise and the real models, the previous version had the second voice displaced in 4 of 57 half seconds with speech, the new one in none of 58. In Chromium the output of the complete interface has one voice path.
- Limitations: tested with recorded speech in generated noise, not with a radio. The remaining 5% of unfiltered sound is still there on purpose; Wet at 100% removes it.

## Shorter credits — 2026-12-31

- Credits lists only the models, adapted code and radio programs that the application uses, each with one short line. The programming language and general libraries (Python, NumPy, SciPy, ONNX Runtime, the audio libraries and similar) are no longer listed, and neither are the application's own parts.
- The libraries and their licences are recorded in `THIRD_PARTY_NOTICES.md`. All licence files stay in the application.
- Receiving, transmitting and settings are unchanged.
- Test: `tests/test_credits.py`, and the section in Chromium.

## CW text appears sooner — 2026-12-31

- Built-in CW text appears about 0.5 s after each letter instead of about 2.5 s. The decoder already produced this text, but the app waited until it was final. The newest letters are now shown dimmed and turn bright when final, 2 to 3 s after they were sent. A dimmed letter can still change, mostly the last one.
- A decoder that falls behind on a busy computer now takes up to 2 s of waiting audio at once and catches up. Previously the delay kept growing. In a test with three signals and 0.5 s added to every decoding step, 6 s of audio were waiting after 20 s before the change, and 2 to 3 s now.
- The CW models use one processor thread. The speed is the same, and the processor time is about one third with the ONNX Runtime version for macOS 10.15.
- The models, the decoding calculations and the final text are unchanged. Remote pages show the newest letters too, not dimmed.
- Tested with synthetic CW and a simulated radio input in Chromium. Not yet tested on the owner's Mac.

## Rust program: radio control, shared settings, several laptops — 2026-12-31

The application itself is unchanged. This is step 3 of `native/ssb-radio-host/PLAN.md`, version 0.3.0, on the branch `claude/project-thread-tewt17`, not in the released version. The owner reports that step 2 works with the radio.

- The Rust program now holds the radio's serial port: CI-V with band scope for the IC-7300, `rigctld` for the KX2/KX3, and flrig. Addresses, answers and commands are those of the application, so the page needs no change.
- It starts the installed application with `launcher.py`, which only replaces its connection to the radio in memory. Voice and digital transmit there key the radio through the Rust program. A running application is closed first, except while it records or transmits. `--app-radio` keeps the previous arrangement.
- A transmission ends when its page closes, when the page is silent for 6 s, when either program ends or is killed, and when an unplugged radio returns.
- An unplugged radio is noticed and connected again. The application keeps a dead port in that case.
- Several laptops can listen at once with their own filters. Frequency, sideband and settings follow on all pages. One page at a time transmits, decodes text or feeds fldigi. Meter readings are shared, so more pages do not slow the serial port.
- The page's settings are kept in `interface-settings.json` on the radio computer, except choices that belong to one computer.
- Tests: `tests/rig.py` compares answers and CI-V commands with the application's own modules, on a simulated IC-7300, `rigctld` and flrig; it found and corrected a wrong span request and a mixed-up answer after a lost connection. Two pages in Chromium with the real application and a simulated radio.
- Limitations: not tested with a real radio, Windows serial ports or on the air. On Windows, `SSB_LAB_CIV_PORT` must name the port, as in the application. Python is still needed.

## Rust program: the usual interface with the filters on the radio computer — 2026-12-31

The application itself is unchanged. This is step 2 of `native/ssb-radio-host/PLAN.md`, on the branch `claude/project-thread-tewt17`, not in the released version.

- The program now shows the usual interface instead of the simple test page, on the radio computer or any other laptop. It takes the page from the installed application and adds `page_addition.js`, so the layout and controls are the same and the application needs no update.
- **Fixed: it listened to the microphone.** Without `--device` it took the system's standard input. It now opens only an input named `USB Audio CODEC`, or the one chosen by hand. The choice is kept in `radio-input.txt` on the radio computer. Without a radio nothing is played; a radio that is connected later starts by itself.
- New in Rust: the 12 kHz IF decoder, the spectrum for the furnace comb, the display signals and the meter messages. Settings and filters are those of the application. The new test `tests/graph.cjs` runs the application's `dsp_worker.js` beside the program: largest difference 0.000000000004 of full scale, and the same messages.
- The program starts the installed application if needed and passes everything else on to it: radio control, DPDF, digital modes, recording, transmit. While DPDF, a digital mode or a trial option is on, the filters run in the browser as before. The page changes over by itself in about a second.
- One page uses the receiver at a time. A new page takes over; the other one says so and can take it back with Play. After a lost connection the page reconnects and continues.
- Encrypted connection with the application's certificate (rustls), and an unencrypted link beside it. Requests of other websites are refused. The key is needed on other computers.
- Voice transmit from another laptop uses that laptop's microphone, as the application's remote page does. Not tested with a radio.
- Delay from input to speaker, as shown by the page: about 250 ms in Casual and 120 to 160 ms in Contest, against about 160 ms in Casual with the application on the same computer. The program needs about 2% of one processor core for the filters and 3.5 Mbit/s of network.
- Limitations: settings are kept in each browser, so a new laptop starts with the normal ones. Python is still needed on the radio computer.
- Tests: the comparison, network and interface tests, and Chromium with a simulated sound card in Casual, Contest, DPDF and digital mode, with an uneven network, a restart, a change of laptop, no radio and Quit. Not tested with a radio, on two real computers, in Firefox or Safari, or on macOS 10.15.

## Separate test program in Rust for the computer at the radio — 2026-12-31

The application itself is unchanged. This is on the branch `claude/project-thread-tewt17`, not in the released version.

- New program `native/ssb-radio-host`: it reads the radio's sound, filters it on that computer, and sends the finished sound to browsers on any other computer. Until now the browser on the radio computer did the filtering. This is step 1 of `native/ssb-radio-host/PLAN.md`.
- It contains the normal SSB receive filters: blanker v3 and classic, bandpass, notches, CF levels 1 to 10, Casual and Contest, output gain, gate and limiter. Settings and delays are those of the application (55 ms in Casual, 21 ms in Contest).
- A simple test page plays the sound and has the main controls. It is not the application's interface. Playback over the network adds a buffer of 120 ms in Casual and 50 ms in Contest, which grows up to 400 ms after gaps.
- Compared with the application's worklets sample by sample: more than 99.9% identical for simulated signals with changing settings, and more than 99.999% for a 28.6 s receiver recording. The largest difference is rounding, below 0.000000000000001; on Apple Silicon below 0.000000001.
- Other computers need the application's access key. Sound and key are not encrypted yet.
- Not included yet: the interface, radio control, IF decoding, DPDF, notch detection, digital modes, transmit and recording. DPDF, mask, MVDR and digital output settings are refused, not ignored.
- Tests: `tests/compare.cjs`, `tests/network.cjs`, and Chromium with a simulated sound card and an uneven network. A GitHub workflow builds and tests it on Linux, Windows, and Intel and Apple Macs. Not yet tested with a radio, on two real computers, or on macOS 10.15.
## DPDF needs about half the processor time — 2026-12-31

- On the owner's two-core Intel Mac, DPDF-8 and DPDF-2 stopped soon after they were selected. The likely reason is processor time: since build 97 the audio runs at full speed there, so DPDF must also process all of it. The message shown on the Mac has not been checked yet.
- Both models now process the four 10 ms frames of a 40 ms block in one run instead of four. The weights, delays and settings are unchanged. The output differs from the earlier models by less than -90 dB in the tests (rounding).
- Time per 40 ms block on the development computer: DPDF-8 31.8 ms before and 11.9 ms now, DPDF-2 12.8 and 6.0 ms. With the ONNX Runtime version for macOS 10.15: 21.2 and 10.9 ms, 8.7 and 6.1 ms.
- Tested in Firefox with its JavaScript compilers switched off, on two processor cores that were also 50% or 80% busy with other work. The previous build switched from DPDF-8 to DPDF-2 within seconds. This one kept DPDF-8 for the whole test (about 25 s per model), with 0.0% of the audio missing at 50% and 0.6% at 80%. The previous build kept DPDF-2 in this test, so the test does not reproduce that failure.
- 20 ms blocks gain less than 40 ms blocks. The models and the script that rebuilt them are in `experiments/dpdf-multiframe-20261231`.
- Not yet tested on the owner's Mac.

## Application guide rewritten — 2026-12-30

- `README.md` now describes the current application. It still named DPDFNet-2 as the default, described the three-stage conventional chain removed in 4.6.02 and offered a buffered QSO output mode that the interface no longer has. The notes for versions 4.2 to 4.6.00 moved unchanged to the repository's `docs/APP_HISTORY.md`.
- Documentation only. No change to processing, settings or the interface.

## Interface audit: less work for the browser, and six fixes — 2026-12-30

The audio processing, its settings and the layout are unchanged.

Fixes:

- With network access on, which is the default, the page could collect remote commands twice. A text sent from a remote page was then transmitted twice. Each command now runs once.
- If the system interrupted a drag on the band slider, the radio was tuned to the lower band edge. It now keeps the last frequency.
- A frequency reading requested before a tuning step could arrive after it and put the display back, so that the next step started from the old frequency. Such readings are ignored, also during a drag.
- If a drag of a filter cutoff in the graph was interrupted, the whole passband jumped to another place. It now keeps the last cutoff.
- The sound on a remote device could turn into noise when the network split a sample between two packets. "Stream unavailable" is now also shown long enough to read.
- The download of the DPDF measurements could be cancelled by the page itself.

Less work:

- The graph is drawn 10 times a second, once per measurement, instead of 30 to 40 times. Notch marks therefore move 10 times a second. Several control changes cause one repaint.
- The page layout is measured only after a size change, not for every drawing. Unchanged texts and scope labels are not written again. The curves are not drawn while the page is hidden; the waterfall continues.
- Audio and state are sent to the app for remote devices only while one is listening or has the page open. Before, this was 23 audio blocks and 4 state updates a second, all the time.
- A remote page draws 14 instead of 98 times a second.
- The meters, curves and automatic notches use the same calculations with fewer steps. Old and new gave identical curves and notches for 2,400 simulated spectra.
- Main thread load, measured in Chromium on Linux with simulated audio and radio: 16% before and 10% now; with both comb filters on 24% and 17%.
- Tests: `tests/interface_efficiency.test.cjs` and `tests/test_remote_demand.py`. The position and size of all 755 page elements were compared with the previous version at three window widths. Not yet tested in Firefox, on macOS or with a radio.

## Finer and quicker audio curves — 2026-12-30

- The input and output curves of build 96.1 were still too slow and too coarse. They now have 176 points, each the strongest level in a 20 Hz band, instead of 71 points and 50 Hz.
- The averaging over time now depends on the change. Below 4 dB, which is mostly noise, it is 0.25 s. Above 10 dB it is 0.03 s, so signals show almost at once. It was 0.2 s for everything. The smoothing of the measured spectrum goes from 0.5 to 0.3, which also makes the audio waterfall slightly quicker.
- Simulated with recorded receiver noise and a synthetic voice, for builds 90.1 / 96.1 / this one. A voice 12 dB above the noise appears after 0.1 / 0.2 / 0.1 s, or 0.3 / 0.4 / 0.3 s with audio at a third of normal speed. The curve follows its syllables by 2.2 / 2.1 / 3.4 dB. With a voice 3 dB below the noise, movement between scans is 2.1 / 0.6 / about 0.85 dB: livelier than 96.1, but far calmer than the jumpy 90.1.
- Limitation: slow audio still delays the curves and discards received sound.
- The transmit curve, meters, automatic notches and received audio are unchanged.
- Tests: `tests/spectrum_curves.test.cjs`, and the application in Chromium with a recorded signal. Not yet tested with a radio, in Firefox or on macOS.

## Sound on slow browsers: filters in WebAssembly — 2026-12-30

- On the owner's two-core Intel Mac, Firefox 162 needs 303% of real time for the filters of build 93 and 118% with the lighter filters below, so the speakers stayed silent. Firefox runs JavaScript about 12 times more slowly there than WebAssembly (183 and 15 ns for the same step). The cause of the slow JavaScript is not known; both of Firefox's compiler settings are on.
- The per-sample loops of the receive filters, blankers, notches, IF decoder, furnace spectrum, CF, DPDF alignment and mixing, and the SSB output stage now run in WebAssembly, which does not depend on that. The algorithms, settings and delays are unchanged.
- Compared with the JavaScript loops sample by sample in `tests/kernel.test.cjs`: identical for the receive filters with both blankers and moving notches, CF including Contest, the output stage and the DPDF path with late and missing packets; within 0.0000001 for decoded IF audio.
- The MVDR, mask, multi-frame and wideband-noise trial options, the CF stage's own gate and digital output matching still run in JavaScript and may be too slow on such a browser. Browsers without WebAssembly use the JavaScript loops.
- Processing load in Firefox 162 on the development computer: 4 to 6% before, 3% now. With Firefox's JavaScript compilers switched off: 345% before, 5% now.
- With the compilers switched off, build 96.1 is silent in this test and its audio clock almost stands still, as on the Mac. This version plays at normal speed in Casual, Contest, DPDF-8 and DPDF-2, and after restarts.
- Switching to Contest while the second route below is in use now shortens its buffer from 120 to 50 ms at once.
- Not yet tested on the owner's Mac.

## Lighter audio filters, and a second route to the speakers — 2026-12-29

- On the owner's two-core Intel Mac, Firefox 162 needed 3.4 times real time for the filters of build 93, so no usable sound was heard. The same code needs about 0.1 times real time in Firefox 162 on the development computer. Switching off Firefox's optimizing JavaScript compiler there gives a similar slowdown; whether that is the cause on the Mac is not yet confirmed.
- The IF decoder now runs only while IF audio is present. It ran for ordinary receiver audio too, and its result was discarded. It starts from the last 43 ms of input, so it is settled when IF audio appears.
- The 8th-order bandpass filters run only while selected or fading. Level diagnostics are calculated when they are displayed instead of for every sample. The CF stage no longer runs its own bandpass and gate while they are off, and FFT factors are calculated once.
- Output compared with build 93 sample by sample: identical for ordinary audio at CF levels 3 and 10, with the CF gate, and with digital output matching; within -187 dB for IF audio. Turning the 8th-order filter on starts it from rest under its existing 30 ms fade (-76 dB difference).
- Processing load in Firefox 162 on the development computer: 8% before, 4% now. Without the optimizing compiler: 113% before, 38% now.
- New route for a browser whose audio callback cannot keep up: the same processors run in a worker and Firefox plays the finished sound (`worker_audio.js`, `dsp_worker.js`). It is selected after the sound check measures a slow audio clock, and kept for that browser version. It adds a buffer of 50 ms in Contest and 120 ms in Casual, which grows up to 400 ms after gaps. Computers that keep up are not affected. Audio files still use the normal route.
- Not yet tested on the owner's Mac.

## The app runs until Quit — 2026-12-28

- Closing the browser tab no longer leads to the app shutting itself down. **Auto-off**, which ended the app after 10 minutes without a focused window, is removed. Only **Quit** or closing its Terminal window stops the app.
- Sound still stops with the tab, because the page does the audio processing. Opening the app again returns to the running copy instead of starting a second one on another port. Copies in other folders remain separate.
- Closing the tab now ends a digital transmission as well as a voice transmission. If the browser crashes, the app ends the transmission itself after 15 s, or 75 s if the page was in the background. The 120 s limit of the Digital **TX** button is now enforced by the app, not only by the page.
- Closing the Terminal window during a transmission now releases the radio before the app ends. Previously the radio could stay keyed.
- With no page and no recording, the audio input is released after 10 minutes. A running recording continues until it is stopped.
- Starting the app twice in quick succession no longer opens two copies, each with its own page.
- A closed browser connection no longer prints a "Connection reset by peer" error in Terminal.
- Tested with a simulated radio on Linux. Not yet tested with a radio on macOS.

## Show weak signals quickly in steady audio curves — 2026-12-28

- With the settings restored in build 91.1, the input and output curves were too sluggish to show signals. The graph and waterfall use the 8192-point window and 0.5 smoothing of build 90.1 again.
- To avoid the jumpiness of build 90.1, the two drawn curves show the strongest level in each 50 Hz band (71 points instead of 1,751), averaged over 0.2 s. The strongest level is used because an average over the band would hide a weak, narrow signal such as CW.
- When the browser runs the audio slowly, the analysis window covers more real time and the curves lag. The page now compares the audio clock with real time once a second and halves the window (4096 points) below 0.7 times normal speed. This does not repair slow audio itself.
- Simulated with recorded receiver noise and a weak synthetic voice signal 3 dB below the noise. Time until the curve showed it, and until it was gone, for builds 91.1 / 90.1 / this one: normal speed 0.3 / 0.1 / 0.2 s and 0.35 / 0.05 / 0.15 s; audio at 0.23 times speed 1.1 / 0.6 / 0.5 s and 1.2 / 0.55 / 0.5 s. Movement between scans at normal speed: 0.8 / 2.1 / 0.6 dB.
- Limitations: a very weak steady CW tone stands out less than with the long window of build 91.1. Noise reads a few dB higher in the curves, because they show the strongest level per band.
- The transmit curve, meters, automatic notches and received audio are unchanged.
- Tests: `tests/spectrum_curves.test.cjs`, and the application in Chromium with a weak signal in recorded noise. Not yet tested with a radio, in Firefox or on macOS.

## CW decoding on macOS 10.15 — 2026-12-28

- Fix CW decoding not starting on macOS 10.15. The DeepCW model files declare ONNX IR version 10, but ONNX Runtime 1.16.3, the version installed there, reads at most 9. The files use nothing newer, so the app now labels them as version 9 while loading. Both runtimes give the same output to within 0.00002. The files themselves are unchanged.
- The 100 Hz to 1 kHz bandwidth buttons centre on 700 Hz in the CW modes when pressed from a filter wider than 1 kHz. From the full 80–3000 Hz band they used its middle, about 1540 Hz, so a 700 Hz note was filtered out. They never search for a signal. A filter of 1 kHz or less keeps its centre, as do the other digital modes.
- Moving the filter while decoding no longer leaves the CW decoder searching only the earlier range.
- A slow computer no longer stops decoding. Waiting audio is sent in one request instead of one request per 43 ms block, and up to 2 s may wait instead of 0.34 s. This applies to all built-in digital modes. With 60 ms added to every request, decoding previously stopped permanently and now continues.
- The CW decoding algorithm, speech processing, SSB mode and transmit are unchanged.
- Tested with synthetic CW and a simulated radio input in Chromium, and with ONNX Runtime 1.16.3 on Linux. CI now decodes CW with that version. Not yet tested on macOS 10.15 or with a radio.

## Live audio slowing down until nothing is heard — 2026-12-28

- Fix live audio overloading the computer. On the owner's Intel Mac (macOS 10.15.7, Firefox 162) the page's audio clock ran at 0.23 times real time, so the graph moved but nothing usable reached the speakers.
- Every switch between DPDF and CF, and every restart of the input, left the old audio processors running until the page was reloaded. They are now stopped.
- Recursive filters that receive exact silence, as from a muted or band-switching radio or in a processor that is no longer connected, decay into subnormal numbers, which Intel processors calculate very slowly. Samples below -180 dBFS are now replaced with noise at -180 dBFS before each processor. All other samples pass unchanged.
- The CF branch stops calculating 1 s after it is disconnected, while DPDF is in use.
- The sound check now also restarts the audio if its clock runs below 0.8 times real time for 4 s, with the same limit of three restarts in two minutes. If that does not help, Messages says that the computer is too busy.
- Measured in Firefox 162 on Linux, audio thread load as a share of one core: 9% at the start; after three DPDF/CF round trips 50% before and 10% now; after three input restarts 34% before and 10% now. After three switches between DPDF-8 and DPDF-2 and back to CF: 90% before and 10% now. With a deliberately overloaded processor, after two round trips and three band changes, the audio clock ran at 0.48 times real time before and 1.0 now.
- `tests/worklet_load.test.cjs` covers stopping, silence and unchanged signals. The silence check in `tests/cf_mvdr_candidate.test.cjs` now allows noise at -180 dBFS instead of requiring exact zeros.
- Suppression settings, latency, Contest mode, levels and digital routing are unchanged. Not yet confirmed on the owner's Mac.

## Sound held back when the page opens — 2026-12-28

- Fix received audio staying silent while the graph moves. Browsers hold back the sound of a newly opened page until it is clicked. The button already said **Mute** at that point, so pressing it to start the sound muted it instead. It now says **▶ Play** until sound can be heard, and the first press starts it.
- Fix the same fault on a page opened from another device or through the network address: the first press of the button started the sound and muted it at once.
- When macOS has selected the radio's own USB Audio CODEC as the sound output, Messages now says that sound is going to the radio and where to choose the speakers. macOS can select a newly connected USB device by itself. Playback still follows the macOS output; Speech Lab does not change that setting.
- Restart the page's audio when the radio signal still arrives but no sound has come out for 2 s, or the audio clock has stopped for 3 s. At most three restarts in two minutes; Mute is kept. Reported after an automatic switch from DPDF to CF. That switch kept its sound in our tests, so the trigger on macOS is not yet known.
- After DPDF switches back to CF, and on **Unmute**, have the browser close and reopen its connection to the speakers. This covers sound lost after the application's processing, which the check above cannot see.
- An invalid (non-finite) sample can no longer silence the shared output stage permanently.
- Keep the reason on screen after DPDF switches back to CF. It was erased immediately.
- Keep trying to reopen a lost radio input every 3 s. Previously it gave up after three attempts.
- Suppression, levels, transmit and digital routing are unchanged. Checked in Chrome with simulated devices. Not yet tested with a radio on macOS.

## DPDF survives short pauses, DPDF-8 by default — 2026-12-28

- DPDF no longer switches to Conventional after one short pause. A pause of the application of about 0.35 s used to end it: one retry timed out, or 0.5 s of audio had queued. The worker now retries the same request for up to 8 s and skips audio that can no longer be played in time. That audio is heard without DPDF, then DPDF continues. The dedicated worker and WebSocket from 2026-11-27 are unchanged otherwise.
- Requests that carry several packets get more time. A computer near its limit could previously time out while catching up.
- Python passes control between busy threads every 0.5 ms instead of 5 ms. In a test with two busy threads and DPDF-2, the time per 40 ms packet (95th percentile) fell from 72 ms, which ended DPDF, to 27 ms.
- Fix choosing the other DPDF model switching straight to Conventional. ONNX Runtime 1.16.3, used on macOS 10.15, freezes the whole application while it loads a model, which ended the DPDF stream that was still playing. Both models are now loaded once when the application starts, and changing models no longer counts as a failure.
- **DPDF-8** and **DPDF-2** are separate Enhancement buttons, always visible. They replace the model list that only appeared while DPDF was selected.
- DPDF-8 is the default. An earlier saved choice of model is ignored once. If more than 12% of recent audio misses its deadline, the application switches to DPDF-2 and says so. If DPDF-2 misses more than 35%, it switches to Conventional and says so. Both need at least 5 s of audio and three late replies.
- Models, filters, wet/dry mix and buffer sizes are unchanged.
- Tested with the real models, server and interface in Chromium and Firefox with a simulated radio input, including frozen and artificially slow servers. Not yet tested on macOS or with a radio.

## Restore the steadier audio curves — 2026-12-28

- The input and output curves were too jumpy after the change earlier today. The graph and waterfall again use the previous 16384-point window and 0.78 smoothing instead of 8192 and 0.5. Their resolution is 3 Hz again instead of 6 Hz.
- As before that change, sounds appear about 0.5 s after they start and disappear about 1.3 s after they stop, instead of 0.3 s and 0.5 s.
- The other improvements from that update stay: less drawing work, the Rescan fix and the USB audio codec fix. Received audio, noise reduction and automatic notches are unchanged.
- Not yet tested with a radio on macOS.

## Radio audio found after connecting, live audio by default — 2026-12-28

- **Rescan** now looks for connected devices again. Previously it repeated the list from when the application started, so a radio connected or switched on later was never found. Starting live audio also rescans when the USB audio codec is missing. Both are refused while other audio is in use, because refreshing would interrupt it.
- Fix the microphone being heard while the screen said USB Audio CODEC. macOS reports the codec with a trailing space, which the browser removes, so the server found no match and opened the default input. Extra spaces are now ignored, a selected input is never replaced by another, and the screen shows the input that was actually opened.
- The graph and waterfall show sounds sooner: about 0.3 s instead of 0.5 s after they start, and about 0.5 s instead of 1.3 s after they stop. The trace is slightly livelier and its resolution is 6 Hz instead of 3 Hz. Received audio, noise reduction and automatic notches are unchanged.
- Reduce the browser's drawing work: level bars no longer animate between readings, and the graph is drawn once per scan.
- Recognize `USB Audio CODEC` with any capitalization or spacing everywhere, including voice transmit.
- Always select and start live audio when the page loads. Audio file remains one click away.
- The input row is now labelled **Radio signal**, and its device name is narrower so that the row's buttons stay on one line. Hold the pointer over the label for an explanation.
- Keyed digital transmit looks up the radio output again immediately before opening it.
- Not yet tested with a radio on macOS.

## Start on macOS 10.15 — 2026-12-28

- Fix startup on macOS 10.15. Its OpenSSL-compatible tool has no `-addext` option, so creating the network certificate failed and stopped the application. The certificate settings now come from a temporary configuration file.
- If network access cannot start for any reason, the local window still opens and the Terminal shows why.
- Existing certificates are kept, so devices that already trust one need no change.

## Manager 1.5 and account-free installation — 2026-12-28

- Fix macOS installation stopping with "Too many open files". When the app-only snapshot was older than main, the Manager used a blob-filtered clone. Git then fetched runtime files one at a time and could exceed the macOS limit of 256 open files. It now makes one depth-one clone of main instead.
- Keep using the app-only snapshot after documentation or research commits. The Manager compares every runtime file with main, so any algorithm change is still delivered, however small.
- Linux and Windows installers and the updater download public releases with curl. GitHub CLI and a GitHub account are no longer needed.
- macOS updates remove old files without asking. Files that are no longer part of the application, and replaced Python environments, move to one dated Trash folder. Custom model weights, the current environment and the rollback copy stay.
- The macOS Manager installs into `/Applications`, or `~/Applications` without write access, instead of `/Applications/Media`. Updates find an existing copy, including one in `Media` or moved elsewhere, and update it in place.
- Find flrig, fldigi, WSJT-X and JS8Call, including versioned names such as `flrig-2.0.12.app`, in `/Applications` and `~/Applications` as well as `/Applications/Media`, and prefer the newest version.
- The macOS Manager prints where the application was installed and shows it in Finder after a new installation.
- Failed commands produce a short message instead of the full command.
- Run the complete regression suite before every release and on pull requests, and add a macOS installer test.
- Reproduced and fixed on Linux with Git 2.24.3 and a reduced open-file limit. macOS 10.15 remains to be confirmed.

## LAN access key enforcement — 2026-12-28

- Treat a request as local only when its connection comes from a loopback address and its Host header is local. Previously the Host header alone decided, so a LAN device sending `Host: localhost` could use the API, including transmit and radio control, without the access key.
- LAN access, the key link, the 30-day cookie and the unrestricted window on the host computer are unchanged.
- Added `tests/test_lan_access.py`, which uses real HTTP requests with simulated peer addresses. Access from a physical second device remains unverified.

## Catalina installer and runtime selection

- Manager 1.4 checks macOS and CPU architecture. When compatible Python is missing, it installs a private checksum-verified Python 3.11.18 under the user's Application Support folder.
- Intel Catalina resolves binary wheels before installing ONNX Runtime 1.16.3 and NumPy 1.x. The app checks imports and bundled VAD models before removing obsolete dependencies. Other macOS versions retain the standard dependency path.
- Actual Catalina installation and audio hardware operation require verification on a Mac.

## Preferred radio capture device — 2026-12-26

- Prefer USB Audio CODEC by device name on automatic radio input selection; enumerate before opening capture. Preserve available manual device choices and fall back to the system default if the preferred input cannot open or is absent.
- UI source change only; DSP and generated worklets unchanged. Live macOS hardware validation remains outstanding.

## Remove hardware squelch control — 2026-12-24

- Restored a standalone radio RF gain slider (CI-V 14 02, 0–255). Removed the combined RF/SQL control and hardware squelch reads and writes from the application. The radio's current squelch setting is left untouched.
- The preamp/attenuator selector and software noise filters remain available. CI-V and UI regression checks cover RF gain and reject hardware SQL writes. Live-radio verification remains outstanding.

## Combined RF/SQL slider — 2026-12-24

- Replaced the two radio sliders with one centered control. Left reduces RF gain, right raises squelch, and center sets RF gain to 255 and SQL to 0. Both settings are read back from the radio.
- Moving the slider sets the other side to neutral. If the radio has both settings reduced/raised independently, the display reports both until the slider is moved. The preamp/attenuator control remains separate.
- Added simulated CI-V sequencing and UI regression tests. Live-radio behavior remains unverified.

## Shared residual interference filters — 2026-12-24

- Furnace, solar, AFN, manual and adjacent notches have independent selection and retirement budgets. The shared front end applies furnace → solar → AFN, with solar and AFN analysers connected to the actual preceding outputs for both conventional and neural processing.
- At 48 kHz the furnace detector uses a causal 97-tap 4.5 kHz FIR, 4:1 decimation, a 1024-point Blackman FFT and an 8 ms hop. The audible path remains at 48 kHz. Furnace retirement uses a 0.05 mix threshold. Other sample rates retain the previous analyser fallback.
- Retain the original solar tracking and notch placement. Two held-centre variants reduced weighted WRR in the matched pilot; remove the unused width calculation. The original tracker can still snap a held tooth to a nearby peak.
- The current solar tracker remains selected. The collective candidate is evaluated separately in [the matched replay](https://github.com/mbiehl66/SSB-Lab/tree/experiment/ssb-residual-integration-20261224/experiments/ssb-residual-integration-20261224).
- Five Node regression tests and generated-worklet checks passed. Real browser and radio validation remain outstanding. See the cross-project index for the pilot protocol and limitations.

## IC-7300 hybrid calibration correction — 2026-12-24

- Match the hybrid MVDR exponent table to the revised 15-level radio candidate and rebuild the live worklet. The app retains its 10-level control and existing blend schedule.
- Add C-generated kernel checkpoints and calibration checks. The isolated 8 kHz kernel comparison passed. The 48 kHz app path and live radio have not been shown to have identical WRR.
- See [the common filter audit](../../docs/IC7300_COMMON_FILTER_AUDIT_20261224.md) for routing, gain and remaining differences.

## Radio RF gain control — 2026-12-24

- Added a separate IC-7300 RF gain slider using CI-V 14 02, with readback and a 0–255 radio scale displayed as a percentage. The existing SQL slider remains on 14 03 and the preamp/attenuator selector remains independent.
- RF gain changes receiver sensitivity. It can reduce background noise and weak signals together. It does not separate speech from noise or implement software automatic gain control. Behavior depends on the radio's RF/SQL configuration and AGC settings.
- Added CI-V encoding, readback and invalid-value regression coverage. Live radio verification remains outstanding.

## Receive spectrum tap correction — 2026-12-23

- Blue input AF spectrum and AF waterfall now read the unchanged demodulated source before blanking, bandpass, AFN, solar/furnace combs and speech NR; green remains measurement-only output port 1 before listener gain/limiting. This applies to file, AF and IF receive, conventional and neural engines, and the remote spectrum snapshot. The existing post-front-end reference and AF/SNR meters are deliberately unchanged.
- Added regression checks for the four filter combinations, raw source routing and the pre-gain output port, and wired them into release CI. Both checks passed locally; all five generated worklets verified current. No filter coefficients, model weights, DSP routing or latency changed. Live device confirmation remains outstanding.
- Solar/furnace research candidates in experiment branches are not thereby deployed. See the cross-project index and the original quantitative reports.

## Receive audio and meter fixes — 2026-12-16

- Receive playback follows the macOS output route. The Yeti can remain assigned to TX without Speech Lab restoring its headphone output for RX. The app defaults to the macOS input, and the radio remains selectable as USB Audio CODEC. An interrupted PCM stream can retry its original capture device up to three times with 750 ms between attempts.
- Detect regular AF and real 12 kHz IF from the USB samples. The AF/IF button shows the detected format and supports manual override. Shift-click resumes detection.
- Show the receiver spectrum after interference filtering and the enhanced spectrum before output gain. Estimate S/N from the twentieth percentile of the latest 80 in-band power samples (about eight seconds at the normal scan interval). Bypass shows the same estimate for input and output.
- Place temporary notices below Noise filters. Omit routine CF level confirmations and intentional DPDF shutdown alerts, and group the current CF and DPDF controls in their respective panels.
- Local checks covered mocked native audio lifecycle, the JavaScript suite, AF and IF detection with generated tones, and S/N estimates with known power ratios. Live IC-7300 capture sustained with the Yeti attached after changing the playback path. Automatic recovery from a physical USB reset and S/N accuracy on real speech remain unverified.

## Receive audio rollback — 2026-12-15

- Restore the ordinary RX input callback and native stream start/stop sequence from the pre-HF-survey baseline `4d1a26295875607e0f91e0f872dc8a6b739eb4c6` (immediately before audio lifecycle refactor `3285fab683148603723044d74c5a40c11e40371c`). Signal-level calculations and PCM queue delivery again occur outside the short capture-state lock. Native receive capture closes with the historical normal stop/close sequence rather than abort/close. Restore the historical RX sink construction and teardown, excluding its redundant native format-probe stream.
- This is a targeted rollback of the normal receive path, not a byte-for-byte revert of the entire audio package. Preserve the safety safeguards: serialized native operations, no private process-global PortAudio terminate/initialize, one input stream shared with raw WAV recording (no extra format-probe stream), safe callback-independent teardown, stream generations, bounded queues, and read-only capture diagnostics. Retain serialized browser stop/start, TX/PTT/VOX, BlackHole digital routing, all DSP and neural models. RX input/output remain 48 kHz, mono input and up to stereo output, 1024-frame native blocks. No experiment collector changes or macOS preference resets.
- Rationale: the owner observed CoreAudio/PortAudio error -10863 during both normal use and a browser-free Speech Lab backend run, after several native stream configurations. The isolated capture received 5,758,976 bytes in 30 s; simultaneous silent MacBook speaker output and radio capture also initially worked. The standalone Sounddevice 0.5.6 / PortAudio 19.7.0-devel test passed 120 s each at 1024 and 512 frames with no warnings; automatic block size was healthy through the reported first 50 s. These observations do not establish the root cause or prove this rollback fixes macOS live audio.
- Verification in Linux: 14 mocked audio lifecycle tests passed, including preserved shared recording, stream stall detection, no global resets, native lifecycle serialization, queue delivery outside the capture-state lock, and reopening native RX output while capturing; Python syntax and all five generated AudioWorklet bundle checks passed. Live Apple Silicon/CoreAudio and IC-7300 validation remain outstanding.

## Native DPDFNet runtime cleanup — 2026-12-13

- Adapt the Apache-2.0 DPDFNet 0.6.0 native streaming path into the app: same FFT, Vorbis window, recurrent metadata state, ORT CPU options and overlap-add; the existing FIR rate conversion and packet alignment remain unchanged. No external dpdfnet, librosa, Numba or llvmlite requirement. Both bundled trained 16 kHz models remain unchanged, and the independent 8 kHz QSO path retains its exact cache resolution, model geometry and calibrated delay.
- Existing app-local environments remove the four obsolete distributions only after real bundled-model smoke tests and a reverse-dependency guard; retain them if other installed packages need them. No deletion of shared caches or research packages. No wider transitive-dependency pruning.
- Release CI adds native-only model packet tests and a separate upstream 0.6.0 numerical comparison on both actual bundled models. Test results are in Actions; no new measured WRR or macOS footprint claimed.

## Runtime cleanup — 2026-12-13

- Keep ONNX Runtime as the shared production inference engine; no PyTorch reintroduction or weight changes. Remove the redundant automatic stock DPDFNet-8 download from bootstrap; validate the two managed trained listening model files instead. Existing shared caches and custom files are not deleted.
- Audible enhancement defaults to the trained DPDFNet-2 high-range 16 kHz model; trained DPDFNet-8 16 kHz remains selectable. Legacy auto resolves to -2, 16k/16k-ssb resolve to trained -8, and missing weights or 8 kHz listening requests fail explicitly rather than silently downloading or falling back. Explicit local custom graphs remain supported with a 16 kHz/20 ms geometry guard.
- Do not change the independent 8 kHz QSO evidence path, its calibrated delay, VAD, DeepCW, DSP settings or worklets. QSO still requires its existing separately cached or explicitly supplied analysis model; this is not a listening fallback.
- Verification: local isolated selection checks passed (both models, aliases, environment override, custom path, missing/empty weights, rejection of 8 kHz); regression coverage added for bootstrap/model selection. Full repository CI, model inference and macOS/live-radio validation not yet verified.

## 4.6.02 — 2026-12-12

- Replace the three-stage conventional Wiener → mask → spectral chain with the soft spectral mask alone. The control is a 1–10 level; level 3 is the default. Its progression resamples the 15-level IC-7300 NR α curve (α 0.95 to 0.20) onto ten levels, normalizes its complement as `(1 - α) / 0.8`, and blends 80% of that curve with 20% linear spacing so all ten settings remain distinct despite plateaus in the IC-7300 profile. Level 3 maps to mask strength 0.14444; level 10 maps to 1.0. This borrows the measured gentle-to-strong progression only; it does not claim parity with IC-7300 NR or transfer its WRR results.
- Keep the same 48 kHz worklet and frame sizes. The existing time-frequency mask and two-frame Wiener implementations remain hidden/inactive; `chain_order`, `chain_enabled`, and `chain_strength` sent to both local and remote processing force spectral-only operation. Existing presets restore a saved 1–10 level when available; older presets fall back to level 3.
- Verification: add coverage for the IC-7300 curve resampling, level bounds/default, spectral-only chain payload, and existing mask operation in normal and low-latency frames. Live radio, speech WER, and listening validation for this level curve remain outstanding.

## 4.6.01 — 2026-12-12

- Replace the conventional spectral subtractor with an app-integrated soft spectral mask. The mask uses a three-bin local power/noise average, logistic speech-presence curve centered at +4 dB with a 2 dB slope, 0.10 minimum gain, and an exponent mapped from slider strength as `0.5 + strength` (0.5–1.5). Gain smoothing is scaled to preserve the offline 0.6 coefficient per 8 ms at the app's existing STFT hop. The existing noise estimator, conventional chain controls, and 2048/1024-sample frame sizes remain in use; no buffering was added.
- Save each band's last radio frequency, SSB/Digital app mode, digital submode, IF sideband selection, suppression/filter controls and chain order in browser-local storage. Tuning across bands saves the outgoing context and restores a known context for the incoming band. Band buttons tune the remembered frequency, or the existing mode-specific viewport centre when no frequency is saved. Remote pages mirror the host and do not write their own band memory.
- Verification: rebuilt all five AudioWorklets; `build_worklets.py --check` passed. Added deterministic regression coverage for noise attenuation, 750 Hz tone retention, normal and low-latency frame sizes, frequency/mode/settings separation by band, restore behavior, and remote-page storage isolation. Live IC-7300 operation, speech WER/listening evaluation, and cross-browser storage behavior remain to be validated.
- Scope: the fast broadband-noise tracker remains an explicit experimental setting; the spectral mask uses the existing PSD estimator and does not change that setting's default. Synthetic noise/tone measurements are integration checks, not intelligibility evidence.

## DPDFNet model choice — 2026-12-10

- Add the trained DPDFNet-2 high-range 16 kHz checkpoint as the default app model, with the trained DPDFNet-8 16 kHz checkpoint as a user-selectable option. The choice is saved locally and applies when a DPDF session starts; only one model is active for inference.
- Both weights are stored under `ssb/suppression/neural/models/` and explicitly included in the runtime bundle policy. The existing 8 kHz model path used by QSO/VAD remains unchanged. UI and backend selection changes; no filter or model weights were modified.
- Verification: confirm both model files, default and persisted selection paths, API forwarding, and app model status reporting. Live Chromebook performance remains dependent on device resources.

## Standalone Manager distribution — 2026-12-01

- Single user-facing Manager.app ZIP, version 1.2, generated deterministically from tracked source, with SHA-256 and verified release packaging. No receiver binaries, models or experiments in the installer itself. The Manager obtains the runtime-only app and maintains its private environment.
- Offer Homebrew installation of missing Python/gh and interactive GitHub sign-in; preserve default option 1. Exact archived original VAD checkpoints may be removed from the receiver, custom weights retained. Uninstall remains confirmed and moves only the application to Trash.
- Five standalone installer fixture tests passed locally; macOS Finder launch, GitHub authentication and live radio remain to be verified. DSP modules and defaults unchanged.

## ONNX VAD runtime migration — 2026-11-30

- Use the exact converted v7 CNN-GRU for ordinary VAD and QSO evidence and normalized v12 for time-gate speech protection. No threshold, frontend, hold time or filtering change. Training and original .pt checkpoints remain under models/vad/ outside application distribution.
- Remove PyTorch dependency. Bootstrap verifies both ONNX graphs using single- and two-channel batches before removing torch from the verified app-local environment; do not uninstall an absent distribution. ONNX Runtime is already required by DeepCW and DPDFNet. Installer defaults to option 1 and only uninstalls RNNoise if installed.
- Both original and ONNX model blobs verified against local Git hashes. Local runtime tests: 399 frames per VAD stream on actual radio audio, maximum packet probability error 1.05e-6 (v7) and 4.18e-7 (v12); identical v12 protection and hold state. 96 QSO frames with actual DPDFNet-2 8 kHz model, maximum probability difference 9.84e-7. Runtime-only smoke test imported no torch. Bootstrap mocked removal safeguards passed. Mac and live-radio validation outstanding.
- Retain both models based on held-out comparison: v7 has higher recall; v12 fewer false positives. No universal winner and no new production thresholds.

## Runtime-only distribution and RNNoise setup cleanup — 2026-11-30

- Remove pyrnnoise installation from launch and explicit neural retry; clear cached obsolete RNNoise installation warnings. Retain DPDFNet 0.6.x and optional WebRTC VAD. Existing local packages are not removed by the launcher.
- Release packaging uses an explicit runtime allowlist; exclude experimental results, research notes, datasets, setup state and caches. Retain required DSP modules, worklets, Hamlib, modem licenses, and active model files.
- Local mocked bootstrap tests passed; fresh macOS install and release publication remain to be validated.

## DPDF persistent WebSocket transport — 2026-11-27

- Dedicated binary WebSocket, isolated from HTTP polling; ordered model processing and identical-payload replay cache shared with legacy HTTP.
- One reconnect and retry after a 160 ms response timeout; existing backlog cutoff and CF fallback retained. Server timing trace accompanies the client export, including inference, lock and response-write events.
- Prevent overlapping scope polls; retain existing meter and rig poll guards. Add wsproto to the app-local dependency installation.
- Local real-model/worklet integration tests: 200 packets per condition under overlapping simulated radio polls; a forced 650 ms post-inference response stall recovered in both buffer modes, with 0% missing enhanced samples at 240 ms and 2.93% at 80 ms with additional UI stalls. Browser/macOS and live-radio validation pending.

## DPDF dedicated transport — 2026-11-27

- Dedicated worker with direct AudioWorklet MessageChannel; batched ordered HTTP, existing retry/CF fallback and buffering retained. Export separate main-thread and worker timing traces.
- Noise S window 60 seconds. Display-only contrast lift on attenuated CI-V scope bins; no change to radio gain, audio SNR or AF indicators. No synthetic signal added for zero bins.
- Locally validated with production model, worklet and HTTP endpoint using Node worker shims: 200 packets per condition, 80/240 ms buffers, including 600 ms deliberate main-thread stalls; no missing samples or backlog failure. Browser/macOS/radio validation pending.

## Pending live-radio validation — 2026-11-27

- Tighten spacing between the stacked Noise S and Signal S readings, including label-to-value spacing. No estimator changes.

- Stack numerical Noise S above Signal S in the existing meter area. Noise S uses the fifth percentile of confirmed RX readings over a rolling 30 seconds, excludes TX and the first 500 ms after the last TX sample, and resets when tuning, radio transport or receiver gain changes. Provisional estimate begins with the first valid RX sample; no extra radio queries. Other transports without confirmed RX state retain Signal S only. Audio SNR and AF level indicators unchanged.

- Label the notch/comb filter group “Notch filters”; align the Suppression label with the CF step controls and label the separate Mask 70 / Spectral 70 row “Presets”. No DSP or handler changes.

- Reorganize Inputs and Voice transmit: move SQL and PreAmp/ATT to Inputs, keep PTT/SWR/Tune together, RF power in transmit header, microphone selector alongside VOX controls, other TX controls in collapsed-by-default Transmit settings with status visible. Existing IDs, handlers, values and radio commands retained.
- Operator-reported latency reference (displayed estimates, not independent measurements): casual baseline 150 ms; blankers add ~10 ms; CF little additional delay; DPDF ~370 ms before failure, ~400 ms tolerable. Contest baseline 100–110 ms, little change with blanking/CF; DPDF ~170–180 ms. Preserve present buffer and filtering settings pending diagnosis.

- Restore RF tuning marker width proportional to the displayed scope span (nominal 3 kHz, minimum 0.5% for visibility), retaining exact centre alignment with blue VFO cursor; clip marker at scope edges. Audio waterfall visibility unchanged.

- Built-in CW RX: serialize decoder stop/start and drain in-flight audio before restart; reject feeds to stopped workers and visibly report overruns. Independent lightweight CW health endpoint shows input dBFS, processed audio time, queue depth and worker errors. Auto-retry at most twice on stopped/stale feed (not on lack of decoded text), preserving transcript. Prevent reuse of a still-stopping worker. No change to CW model or fldigi route.

- Move Signal chain · advanced settings and its expandable panels below the Digital receive/transmit text panel when Digital mode is active; restore existing placement in SSB. Preserve live controls and their state.

- Restore two RX curves (unfiltered and filtered pre-gain) and matching two waterfall sources, with an exclusive outgoing TX trace/legend. Remove redundant final-spectrum FFT and reduce idle TX-spectrum polling. Preserve the final analyser used for native audio routing. Neural transport can combine up to four already-queued frames in a single request (no extra batching wait); recurrent processing remains sequential and frame size unchanged. Retry identical payload on connection or truncated-body failures; invalidate partially failed model sessions; preserve the latest exact DPDF failure including queue timing. No changes to model, wet/dry or suppression settings. Live DPDF failure cause still unconfirmed.

- Use standard non-bold bandpass readings; keep COMP switch label stable, distinguish compressor Level setting from measured compression in dB; hide RF tuning track whenever the audio waterfall (including TX) is visible, including after rig-status refresh.

- Compact one-line Mic Gain / ALC / COMP controls and readouts; standard blue active COMP/PreAmp switches, consistent slim yellow-thumb sliders throughout. All three audio frequency sliders share the graph's 0–3500 Hz horizontal scale and exact plot margins. RF tuning track uses the reported scope edges and a centered yellow frequency tick; restores nominal viewport when scope unavailable. Update the meter regression expectations for the intentional ALC/COMP-before-SWR query order and TX-display mock dependencies. User confirmed CW decoder and fldigi working; no decoder/routing changes.

- TX display exclusively shows outgoing AF in both audio graphs, hides RX markers/curves, temporarily switches Band scope to audio waterfall, restores prior RX view on return, and clears the audio waterfall at direction changes. Confirmed CI-V TX holds TX display across silent gaps; absent app PCM is explicitly labelled (e.g. external fldigi or radio microphone), not displayed as receive audio. Preview also switches the display. TX-state expiry 3 s if CI-V status stops arriving. No RF or PTT behavior changed.

- Add final RX spectrum after gain/limiter but before monitor mute (same signal offered to native RX sinks); Input/Filtered/Output waterfall selector, Output default. App-owned voice, remote voice and native digital TX/preview PCM tapped without routing changes; recent 220 ms peak spectrum auto-selects TX waterfall, including if RX stopped. External fldigi/direct hardware mic audio is not observable. JS syntax and numerical diagnostic tests pending live hardware checks.

- CF quick controls: two rows (− / unboxed status / +; Mask 70 / Spectral 70), unchanged DSP profiles. Shorten receiver gain labels; show ALC over 50% in red/bold.
- PTT: short click (<400 ms) latches, second click releases, longer hold releases on pointer-up; serialize requests and retain existing blur/unload and 120 s server safeguards. Requires live tests with dummy load and remote browser; no physical radio available here.
- Add native IC-7300 Mic Gain (0–100%), Comp level (0–10) and COMP enable on a shared row; CI-V readback after each explicit operator change, no startup writes. Hardware validation pending. Mic Gain is not USB MOD level.
- Prioritize ALC/COMP ahead of SWR in TX meter polling; skip periodic RX-control polls during app-keyed TX. No measured latency improvement yet.
- Restore native receive output after a transient feed error, with generation guard against stale retries. Preserve CF fallback and log DPDF failure reason; underlying DPDF failure and CW receive/send monitoring remain open.

# Application changelog

## 4.6.00 — 2026-11-25

- Introduce automatic app-only releases and manifest-managed Run/Update/Rollback launchers. Keep external model files and .venv at their existing path; preserve user data. Use a unique automatic build identifier and source commit for each release.
- New Casual QSO mode from the preceding commits: 20 ms indexed CF mask/spectral 70/70 and DPDFNet-2 8 kHz VAD evidence, 1000 ms look-ahead plus 300 ms transport allowance, speech target -14 LUFS, short uncertain-pause cap 2.5 dB, extended pause ceiling -55 LUFS and maximum 35 dB. No extra buffer in Contest/digital paths; no global input gain change. QSO is selectable and requires local model files.
- Earlier offline WRR validation: 41.02% complete controller versus 37.89% speech-gain-only and 48.05% raw (256 words per condition). Live waveform parity and Mac operation remain to be tested.
- Distribution regression: eight updater tests and Git package fixture passed locally. Automatic release workflow checks worklet consistency and selected JS/Python regression tests. Code rollback does not roll back pip packages or settings. Initial migration requires copying external models once.

### IC-7300 CAT meter display — 2026-11-26

- Retain the existing S-meter field and radio-derived reading; correct the documented S9/+60 dB calibration, refresh at 750 ms (no overlapping browser requests), and clear missing readings. No audio-derived substitute.
- Add compact ALC (% of 120-count reference) and COMP (dB, piecewise interpolation at 0/130/241 counts) readouts to Voice transmit. Native CI-V only for these new TX meters; they are blank in RX or when unavailable. Read actual radio RX/TX status (1C 00), not just app PTT. Existing SWR, power, tune and VOX unchanged; no voltage/current requests. Other radio backends retain their existing S-meter behavior.
- Uses the existing serialized CI-V transport; no audio-path/worklet changes. Polling responsiveness and meter correspondence require live IC-7300 validation; automated regression tests cover mocked responses and scale points.

### IC-7300 receiver settings — 2026-11-26

- Read and set native hardware SQL (14 03, BCD 0–255, displayed as percent), preamp (16 02, off/P.AMP 1/P.AMP 2), and ATT (11, off/20 dB). Controls sit in Inputs below Interface and reflect the radio, not saved software presets.
- Poll settings every 3 seconds without overlapping settings requests; explicit writes require CI-V ACK and readback. Re-read all three after writes to reflect any coupled preamp/ATT state. Unavailable controls are disabled. No changes to DSP, IF/AF selection, RF gain, or ACC/USB AF SQL routing; no automatic radio writes at startup.
- Native CI-V only; test cases cover encoding, malformed replies, ACK/NAK and invalid inputs. Live radio validation remains outstanding.

### Receiver controls compact layout — 2026-11-26

- Move SQL into a single new row in Voice transmit, with a single gain button cycling OFF → P.AMP 1 → P.AMP 2 → ATT −20 dB → OFF. No duplicate controls in Inputs.
- Read back the actual radio state. Explicitly disable the opposing gain stage before enabling preamp/ATT, stop if the first command fails, and confirm both settings. Add mocked regression tests for all four modes and failure ordering. Existing polling, audio processing, power and TX meters remain unchanged; live hardware verification outstanding.

- SQL uses the same compact voice-slider styling and row spacing as Power, including the shared 36 px percentage readout rule, track, and yellow thumb. The raw 0–255 squelch range, CI-V logic, and gain button remain unchanged.

- SWR bar now uses a true logarithmic 1:1–10:1 display, position = log10(SWR), clamped to full scale at 10. Tick positions are derived from the same function; the endpoint is 10+ rather than infinity. Numeric radio reading and existing color thresholds (2 and 3) are unchanged. Added regression tests for scale positions and saturation.

- Keep the logarithmic SWR meter on a single compact row: overlay the scale labels within the meter track rather than beneath it. Preserve the numerical readout, Tune button, scale mapping and warning colors. No CAT or DSP changes.

- Numerical SWR readout now shows the rolling maximum of fresh samples in the preceding 2 seconds; the bar and color still follow the latest reading. Preserve the existing 1.5 s rig-poll interval, refresh the display expiry every 100 ms without additional CAT commands, prevent overlapping rig polls, and clear missing/stale data. The native CI-V SWR method no longer returns an old value on a failed read. Mocked regression tests cover peak expiry, repeated peaks, invalid samples, and CI-V timeout. Short RF peaks between polls are not captured.

- During confirmed native IC-7300 TX, sample SWR via a dedicated read-only endpoint at a target 250 ms interval, starting immediately on TX detection. Keep RX and other rig status polling at 1.5 s; use the existing 750 ms CAT meter query to detect TX, including external PTT. Prevent overlapping fast queries and discard replies from earlier TX sessions; failed fast samples do not extend the 2 s peak. Bar and numerical peak semantics unchanged. Other CAT backends retain the 1.5 s cadence. Actual TX sample rate depends on serial/scope contention; hardware verification outstanding.

- Increase radio meter polling from 750 ms to a 250 ms target for RX S-meter and TX ALC/COMP, retaining RX/TX selection and the existing non-overlap guard. TX detection now also targets 250 ms; SWR stays at 250 ms in TX and 1.5 s in RX, with its two-second numerical peak hold unchanged. This is a UI polling target, not a guaranteed serial sampling rate. Correct the fast-SWR regression test's cross-VM promise timing by waiting for the event-loop turn before checking results; add a test for the new meter interval, mode-specific readouts and non-overlap. No DSP changes.

- IC-7300 SWR is no longer queried during RX or in the 1.5 s general status poll. Fold the SWR query into the existing 250 ms native TX meter batch, after confirmed radio TX status, alongside ALC and COMP. Remove the duplicate browser SWR polling loop; the legacy SWR endpoint also checks for TX. Keep the last genuine TX peak for up to two seconds after release, then clear it; no RX placeholder sample. Other radio backends retain existing polling behavior. Regression tests cover RX, TX, unknown TX status and ordinary rig polling. No DSP changes.

Future app changes should add entries here before publication.

### Release build corrections

- The first 4.6.00 CI run passed the updater and QSO tests but stopped at packaging a historical `.setup-status.json`. Exclude that setup marker and `.gitkeep` placeholders from the manifest; preserve local setup state.
- The existing digital-mode regression harness lacked the QSO VAD control. Supply the control and add explicit tests for QSO shutoff/restoration and unchanged legacy VAD transitions. Include these tests in release CI. No runtime DSP behavior changed.

- Correct two pre-existing CI harness mismatches exposed by the CAT meter release: mock and verify the existing syncRxOutput call in the digital mode test, and expect the current compact wet percentage label in the CF mix test. Runtime DSP and mode-switch logic unchanged.
