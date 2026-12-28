# Linux installation

Download [SSB_Speech_Lab_Manager_Linux.zip](https://github.com/mbiehl66/SSB-Lab/releases/latest/download/SSB_Speech_Lab_Manager_Linux.zip) and extract all files into one folder. No separate manager script download is needed.

On Debian/Ubuntu install native prerequisites: `sudo apt install libportaudio2 libsndfile1 curl jq gh`. On Fedora install portaudio, libsndfile, curl, jq and gh using the package manager. GitHub CLI is only needed for online installation; authenticate with `gh auth login`.

Run `sh Manage_Linux.sh install`, then `sh Manage_Linux.sh run`. For an offline app archive use `sh Manage_Linux.sh install --archive SSB_Speech_Lab.zip` with its matching checksum beside it. Python and package provisioning may still require internet access.

The launcher checks for a usable Python 3.10–3.13, otherwise downloads a private Python 3.11.18 from a fixed upstream release, verifies SHA-256 against the upstream GitHub release metadata, and validates it before use. No global Python changes or automatic sudo. Core wheels are resolved before installation. Initial targets are glibc x86-64 and ARM64; musl and 32-bit systems are not supported. Ubuntu x86-64 smoke tests do not establish physical radio or ARM64 compatibility.

Installation: ~/.local/share/ssb-speech-lab/receiver. Private runtime: ~/.local/share/ssb-speech-lab/runtimes. Rollback: `sh Manage_Linux.sh rollback`. macOS and Windows are outside this change.
