# SSB Speech Lab 4.6.02: application guide

SSB Speech Lab makes weak SSB speech easier to understand. It takes the audio of a connected radio or a recording, removes interference and noise, and plays the result. It runs on your computer and is operated in a web browser.

This guide describes the current version. See the [changelog](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/CHANGELOG.md) for recent changes and their test status, and the [history](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/APP_HISTORY.md) for versions 4.2 to 4.6.00.

## Install, update and start

Use the installer for your system. It downloads the application and the enhancement models, and can be kept for updates. No GitHub account is needed.

| System | Installer | Instructions |
|---|---|---|
| macOS | [SSB_Speech_Lab_Manager.zip](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Manager.zip?raw=true) | [macOS and distribution](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/DISTRIBUTION.md) |
| Linux | [SSB_Speech_Lab_Installer.sh](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.sh?raw=true) | [Linux](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/LINUX_INSTALL.md) |
| Windows | [SSB_Speech_Lab_Installer.ps1](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.ps1?raw=true) | [Windows](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/WINDOWS_INSTALL.md) |

The page opens at `http://127.0.0.1:50029/`. The application runs until you press **Quit** or close its Terminal window. Closing the browser tab stops the sound and ends any transmission, because the page does the audio processing. Starting the application again returns to the running copy.

The application folder on macOS also contains:

- `Run.command`: start.
- `Update.command` and `Rollback.command`: install the latest release, or return to the previous one. Quit the application first.
- `Update_or_Run_v4_2.command`: the launcher used by `Run.command`. It keeps the Python packages in the folder's own `.venv`. `--retry-neural` retries optional packages that failed to install.

## Receive

1. Connect the radio's USB audio. **Live audio** is selected when the page opens, and an input named USB Audio CODEC is preferred. If the radio was connected later, open **Change device** and press **Rescan**.
2. Press **▶ Play** if you hear nothing. Browsers hold back sound until the page is clicked.
3. Choose the radio control under **Interface**.

**Audio file** plays a recording through the same processing. MP3, WAV, FLAC, OGG, AIFF, M4A, MP4, AAC, Opus and WMA files can be selected. **Record** saves the live input as a WAV file in your Downloads folder.

The application detects ordinary receiver audio and 12 kHz IF audio. The **IF** button shows the detected format and can override it. For IF audio, the sideband can be **Auto**, **USB** or **LSB**.

## Filters and enhancement

Audio passes through these stages in order:

1. **Impulse blanking** removes clicks. The adaptive blanker used in Casual adds 12 ms of delay. Contest uses the classic blanker, which adds none.
2. **Bandpass** from 80 to 3000 Hz at first. Drag the edges in the graph or use the bandwidth buttons.
3. **Notch filters.** **General** follows steady tones. **Solar comb** and **Furnace comb** follow the lines of solar inverters and furnace blowers. Both are experimental and off at first.
4. **Enhancement**, one of:
   - **Off**: only the filters above.
   - **Conventional**: a soft spectral mask with levels 1 to 10. This is the selection at first, at level 3.
   - **DPDF-8**: the larger neural model.
   - **DPDF-2**: a lighter neural model for slower computers.
5. **Output**: volume, an optional time gate and peak protection. In SSB mode there is no automatic loudness control.

**Wet** sets how much of the enhanced sound is used, from 80 to 100%. The default of 95% leaves a little of the original.

If the computer cannot keep up, the application changes from DPDF-8 to DPDF-2, or from DPDF-2 to Conventional, and says so under **Messages**.

**Contest** has the lowest delay. **Casual** allows more processing and larger buffers: with DPDF, 240 ms instead of 80 ms. The **Input → speaker** field shows the estimated delay.

Less noise does not always mean clearer speech. Compare with **Off** when a weak station is hard to copy.

## Displays

- The spectrum shows the input before filtering and the enhanced sound before volume.
- The waterfall shows the audio, or the radio's band scope with an IC-7300 over CI-V.
- The S/N values are estimates. They and the level bars never change the processing.

## Radio control and voice transmit

| Interface | Radios | Notes |
|---|---|---|
| CI-V | Icom IC-7300 | Also band scope, RF gain, preamp and attenuator, and transmit meters |
| flrig | Radios supported by flrig | flrig is installed separately |
| Hamlib | Elecraft KX2 and KX3; others with a small settings file | Hamlib is installed separately: choose **Set up Hamlib…** under **Interface** |

On Windows, set the CI-V port before starting; see the [Windows instructions](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/WINDOWS_INSTALL.md).

**Voice transmit** sends the selected microphone to the radio's USB audio. A short click on **PTT** keeps transmitting until the next click; holding it transmits until release. VOX, microphone choice and further controls are under **Transmit settings**. **Tune** starts the radio's antenna tuner. Voice transmission stops after 120 s at the latest.

## Digital modes

Press **Digital** at the top of the page.

| Mode | Receive | Transmit |
|---|---|---|
| CW, one or several signals | Built in (DeepCW) | Built in |
| BPSK31, BPSK63 | Built in | Built in |
| QPSK31, QPSK63 | Built in, experimental | Built in |
| RTTY 45.45 baud, 170 Hz | Built in; three further receivers are experimental | Built in |
| Other modes | In fldigi, installed separately | In fldigi |

PSK and RTTY use the included [plugin](plugins/rtty_psk/README.md), a separate program under GPL-3.0-or-later.

**CW speed** affects transmit only. Enter sends the text and Esc stops it. Text transmission stops after 120 s at the latest. A contact can be logged to RUMlogNG. JS8Call can be detected and installed, but it is not connected to the application.

## Use from another device

Network access starts with the application. The address, including its access key, is shown at the bottom of the page and in Terminal. The **Network** button switches it off and on. Set `SSB_LAB_LAN=0` before starting to keep it off at first.

- Other devices use HTTPS on port 50030 and need the key. Opening the full address once is enough for 30 days. The key is stored in `~/Music/SSB Speech Lab/access-key.txt`.
- **Hear audio** plays the processed sound on the other device. Its settings control the application on the computer, whose page must stay open.
- The certificate is made by the application, so browsers show a warning. On iPhone and iPad, open `https://<address>:50030/tls-cert.crt`, install the profile and trust it under **Settings › General › About › Certificate Trust Settings**. Without this, the microphone and audio may not work.
- If other devices cannot connect, allow incoming connections for the application's Python in the macOS firewall.
- Use it only in your own network and do not forward the port to the internet. Anyone with the address can control the radio, including transmit.

## Limits

- Physical radios have not been tested with Linux or Windows.
- Some recent changes have not yet been confirmed with a radio or on a Mac. The changelog says which.
- S/N and delay values are estimates.

## For developers

`app.py` starts the server. The code is in packages under `ssb/`; see [ARCHITECTURE.md](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/ARCHITECTURE.md) for ownership and [PIPELINE.md](https://github.com/mbiehl66/SSB-Lab/blob/main/app/SSB_Speech_Lab_v4_2_0/PIPELINE.md) for the audio processing. The files in `worklets/` are generated: edit the sources in `ssb/`, then run `python3 build_worklets.py`. Research data and tests are in the repository, not in the installed application.
