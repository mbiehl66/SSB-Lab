# SSB Speech Lab — application only

Open `tools/distribution/Manage.command` on macOS to install, update, clean or uninstall the application. Requires Python 3.10–3.13, Git and authenticated GitHub CLI. Sign in to GitHub first; this repository is private. Use a ZIP download or a shallow single-branch clone. Research and experiments remain on main. Both VAD ONNX models are included; PyTorch and training checkpoints are not required at runtime. On update, the launcher checks both ONNX models before uninstalling PyTorch from the app-local environment. Existing custom model files are preserved.
