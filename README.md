# SSB Speech Lab

SSB Speech Lab is a computer-based receiver and audio-processing application for amateur radio, designed primarily to **improve the intelligibility of weak single-sideband (SSB) speech in the presence of noise and radio-frequency interference**. It processes audio or intermediate-frequency (IF) signals from a connected radio in real time, using conventional digital signal processing and trained neural speech-enhancement models. Its objective is to make received speech easier to understand, not simply to make the background quieter.

The application runs locally on a computer with a browser-based operating interface. It can be used with live radio signals or previously recorded audio. It complements the radio's own receiver and does not require modified radio firmware.

![SSB Speech Lab playing a receiver recording](https://raw.githubusercontent.com/mbiehl66/SSB-Lab/65e07791023aa3ee077b8ca07df6de9612e84b80/docs/images/ssb-speech-lab.png)

## Download and install SSB Speech Lab

Download **one installer for your operating system**:

| Operating system | Download | Instructions |
|---|---|---|
| macOS (10.15+, Intel/Apple Silicon) | [Download macOS installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Manager.zip?raw=true) | Extract and open Manager.app; it installs into Applications |
| Linux (glibc, Ubuntu 22.04/24.04 tested) | [Download Linux installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.sh?raw=true) | `sh SSB_Speech_Lab_Installer.sh` |
| Windows (10/11 x64 target; Server CI tested) | [Download Windows installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.ps1?raw=true) | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\SSB_Speech_Lab_Installer.ps1` |

Linux and Windows require no extraction or companion script. Keep the installer for updates; append `run` to launch on Linux or Windows. All installers check runtime compatibility and provision Python when needed. Internet access is required, but no GitHub account. Native OS prerequisites may be needed. Physical USB audio and CAT on Linux/Windows remain untested.

[macOS documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/DISTRIBUTION.md) · [Linux documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/LINUX_INSTALL.md) · [Windows documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/WINDOWS_INSTALL.md)

Do not use Code → Download ZIP for application installation.

## Main features

- **Live and recorded audio:** use the radio's USB audio or play a recording. Ordinary receiver audio and 12 kHz IF audio are detected automatically, with USB/LSB selection for IF.
- **Speech enhancement:** a soft spectral noise filter with ten levels, and two neural models trained for SSB speech: DPDF-8 and the lighter DPDF-2. If the computer cannot keep up, the application changes to a lighter filter and says so.
- **Interference removal:** impulse blanking, automatic and manual notches, adjustable bandpass, and experimental comb filters for solar inverter and furnace noise.
- **Two listening modes:** Contest for the lowest delay, Casual for fuller processing.
- **Displays:** input and output spectrum, audio waterfall, IC-7300 band scope, estimated S/N and level bars.
- **Radio control and voice transmit:** CI-V for the Icom IC-7300, flrig for other radios, and Hamlib, which is installed separately, for the Elecraft KX2 and KX3 and others. PTT, VOX, power, SWR and tuner controls depend on the radio.
- **Digital modes:** built-in CW, PSK31/63 and RTTY receive and transmit. QPSK and some RTTY receivers are experimental. Other modes work through fldigi, which is installed separately.
- **Use from another device:** listen and operate from a tablet, phone or second computer in the local network, protected by an access key.

## Documentation

| Resource | Description |
|---|---|
| [Application guide](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/README.md) | Operating instructions and feature details |
| [Audio-processing architecture](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/PIPELINE.md) | Signal flow and modular implementation |
| [Changelog](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/CHANGELOG.md) | Application changes and validation limitations |
| [Application source](https://github.com/mbiehl66/SSB-Lab/tree/main/app/SSB_Speech_Lab_v4_2_0) | Current working application (v4.6.02) |
| [Application history](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/APP_HISTORY.md) | Notes for versions 4.2 to 4.6.00 |
| [Release history](https://github.com/mbiehl66/SSB-Lab/releases) | Published builds |

## Research and development

SSB Speech Lab is also a research platform for evaluating speech intelligibility under realistic radio noise and interference. Filter development is assessed using weighted word recognition rate (WRR), supported by listening tests and documented evaluation protocols. Experimental candidates are not necessarily included in the working application.

**[Experiments and results](https://github.com/mbiehl66/SSB-Lab/blob/main/experiments/README.md)** — research reports, evaluation protocols, listening examples and archived findings.

[Development rules](https://github.com/mbiehl66/SSB-Lab/blob/main/AGENTS.md) · [Cross-project research index](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/CROSS_PROJECT_INDEX.md)

## Licence

Copyright 2026 Markus Biehl, VA3MQS. You may use, change and share SSB Speech Lab for noncommercial purposes under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). For commercial use, ask first.

The [RTTY and PSK plugin](app/SSB_Speech_Lab_v4_2_0/plugins/rtty_psk/README.md) is a separate program under GPL-3.0-or-later. [Other components](app/SSB_Speech_Lab_v4_2_0/THIRD_PARTY_NOTICES.md), models and datasets keep their own licences.
