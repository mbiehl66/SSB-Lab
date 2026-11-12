#!/bin/zsh
# SSB Speech Lab v4.3.01 — install/update local dependencies, then run.
# The script never uses a Python environment from another installation.
set -euo pipefail
HERE="${0:A:h}"
source "$HERE/python_for_bootstrap.zsh"
MODE="launch"
if [[ "${1:-}" == "--retry-neural" ]]; then
  MODE="neural"
elif [[ $# -ne 0 ]]; then
  print -u2 "Usage: ${0:t} [--retry-neural]"
  read 'reply?Press Return to close...'
  exit 2
fi
HOST_PY="$(ssb_find_python)" || { read 'reply?Press Return to close...'; exit 1; }
if ! "$HOST_PY" "$HERE/bootstrap_environment.py" --mode "$MODE"; then
  print -u2 "Setup encountered an error. See the details above."
  read 'reply?Press Return to close...'
  exit 1
fi
PY="$HERE/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  print -u2 "The application's local Python environment is missing."
  read 'reply?Press Return to close...'
  exit 1
fi
"$PY" "$HERE/build_worklets.py" --check || {
  print -u2 'AudioWorklet assets do not match the modular DSP source.'
  read 'reply?Press Return to close...'
  exit 1
}
cd "$HERE"
exec "$PY" "$HERE/app.py"
