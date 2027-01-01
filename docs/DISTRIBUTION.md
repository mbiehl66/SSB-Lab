# Application distribution

## macOS download

[SSB Speech Lab Manager.zip](https://github.com/mbiehl66/SSB-Lab/blob/main/tools/distribution/download/SSB_Speech_Lab_Manager.zip?raw=true) is the only download macOS users need. Linux and Windows have their own single-file installers: see [Linux](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/LINUX_INSTALL.md) and [Windows](https://github.com/mbiehl66/SSB-Lab/blob/main/docs/WINDOWS_INSTALL.md). Extract it and open the macOS Manager.app. It installs into the Applications folder. The application can be moved afterwards; updates find it again. Option 1 is the default Install/Update; option 2 uninstalls after explicit confirmation; option 3 installs the newest test version. The Manager can be kept for later receiver updates. The checked-in small ZIP is built reproducibly by tools/distribution/build_manager.py; its adjacent SHA-256 file and a CI test verify the archive against the tracked source. It is also attached to each future automatic release. The stable repository download remains available even when Actions cannot publish releases.

The Manager requires Git. It downloads a private, checksum-verified Python when no compatible version is installed. No GitHub account is needed. The unsigned Mac launcher has not been notarized. Do not disable macOS security features.

## Distribution boundaries

- main: canonical development source, experiments, research and original training checkpoints.
- app-only: generated runtime snapshot of the approved release, with SOURCE_COMMIT identifying the corresponding main revision. app-test is the same for the newest test version. They include no research datasets or training checkpoints. Users need not download these snapshots manually.
- tools/distribution/: Manager source, packaging and snapshot publication; download/ contains the standalone ZIP and checksum only.
- Release assets: immutable versioned Manager ZIP and application-only runtime ZIP/checksums. The latter is retained for internal/legacy managed updates, not a second user-facing installation step.

The Manager uses a depth-one checkout of app-only, or of app-test for option 3. It never installs directly from main. Managers before 1.6 do use main whenever it is newer than app-only, so they also install test versions; replace them with the current download. It builds and checks the per-file manifest and protects modified managed files. It verifies generated worklets, preserves the existing .venv and personal data, and checks both ONNX VAD graphs before removing obsolete PyTorch. It uninstalls RNNoise only if present. Exact original VAD checkpoints are archived on main and may be removed from the receiver during cleanup; custom model weights are preserved. After each install or update, files that are not part of the current application move to one dated Trash folder without a prompt; Python caches are deleted. Uninstall moves only the receiver bundle to Trash; personal recordings/settings outside it remain.

## Test versions and approval

Every application change on main becomes a test version: a GitHub pre-release and the app-test branch. Normal installs and updates on macOS, Linux and Windows do not see it.

1. Install it. On macOS choose option 3 in the Manager. On Linux and Windows download `SSB_Speech_Lab.zip` from the pre-release and pass it to the installer with `--archive` (Linux) or `-Archive` (Windows).
2. Try it with a radio.
3. To make it official, open [Approve release](https://github.com/mbiehl66/SSB-Lab/actions/workflows/approve-release.yml), choose **Run workflow**, and enter the build you tested. Left empty, it approves the newest build.

To withdraw an official version, approve an earlier build the same way. Option 1 in the macOS Manager also returns a test installation to the official version.

## Release and development procedure

main accepts changes only through a pull request whose regression tests pass. Its history cannot be rewritten and it cannot be deleted.

The workflow verifies source, worklets, installer ZIP and updater regressions, VAD runtime, and digital/radio tests. It builds the application-only ZIP and validates the archive and checksums, publishes app-test, and attaches both verified ZIPs and checksums to an immutable vVERSION-build.RUN.ATTEMPT pre-release. Application/distribution changes trigger the workflow. Research-only commits do not require a receiver release; manual runs on main are supported. Rebuild the checked-in Manager ZIP with `python tools/distribution/build_manager.py` whenever its sources change; `--check` verifies the deterministic archive. No full repository ZIP is used for installation.

The feature version is in the application VERSION file. The actual source commit and build ID distinguish iterations. Rollback restores the previous managed code; pip versions are restored by that code's next launch, not by copying a virtual environment. Existing modified/unmanaged installations stop rather than being silently overwritten. Local Linux installer fixture tests do not replace end-to-end Finder/macOS/live-radio validation.
