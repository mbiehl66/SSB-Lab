#!/bin/zsh
set -euo pipefail
HERE="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
source "$HERE/python_for_bootstrap.zsh"
HOST_PY="$(ssb_find_python)" || { read 'reply?Press Return to close...'; exit 1; }
if ! "$HOST_PY" "$HERE/release_update.py" rollback; then
  read 'reply?Press Return to close...'
  exit 1
fi
exec "$HERE/Update_or_Run_v4_2.command"
