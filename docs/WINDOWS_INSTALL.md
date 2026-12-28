# Windows installation (initial x64 target)

Download [SSB_Speech_Lab_Installer.ps1](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Installer.ps1?raw=true). No extraction or companion script is required.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\SSB_Speech_Lab_Installer.ps1 install
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\SSB_Speech_Lab_Installer.ps1 run
```

Online installation uses the curl.exe included with Windows 10 version 1803 and later. No GitHub account is needed. Alternatively download the app release ZIP and its SHA-256 file, and pass -Archive with the ZIP path. Python provisioning and pip require internet access. The launcher uses an existing compatible Python or provisions private Python 3.11.18, verifying the upstream SHA-256. No administrator privileges or system Python changes are intended. Installation lives under %LOCALAPPDATA%\SSB Speech Lab. Windows 10/11 x64 are the intended targets; Windows Server CI is not a substitute for desktop USB audio/CAT testing. ARM64 and 32-bit Windows are excluded. A missing Microsoft Visual C++ runtime may require the official Microsoft redistributable. DSP algorithms unchanged.

For direct CI-V on Windows, select the radio's COM port explicitly before launch (for example `$env:SSB_LAB_CIV_PORT='COM5'`). No arbitrary COM ports are probed. Physical radio testing is outstanding.
