# SSB Speech Lab — application only

## Download and install SSB Speech Lab

Download **one installer for your operating system**:

| Operating system | Download | Instructions |
|---|---|---|
| macOS (10.15+, Intel/Apple Silicon) | [Download macOS installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Manager.zip?raw=true) | Extract and open Manager.app |
| Linux (glibc, Ubuntu 22.04/24.04 tested) | [Download Linux installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.sh?raw=true) | `sh SSB_Speech_Lab_Installer.sh` |
| Windows (10/11 x64 target; Server CI tested) | [Download Windows installer](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.ps1?raw=true) | `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\SSB_Speech_Lab_Installer.ps1` |

Linux and Windows require no extraction or companion script. Keep the installer for updates; append `run` to launch on Linux or Windows. All installers check runtime compatibility and provision Python when needed. Internet access and repository access are required. Linux and Windows online installs require authenticated GitHub CLI; native OS prerequisites may be needed. Physical USB audio and CAT on Linux/Windows remain untested.

[macOS documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/DISTRIBUTION.md) · [Linux documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/LINUX_INSTALL.md) · [Windows documentation](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/WINDOWS_INSTALL.md)

Do not use Code → Download ZIP for application installation.

This snapshot contains runtime application files, not research datasets or experiments.
