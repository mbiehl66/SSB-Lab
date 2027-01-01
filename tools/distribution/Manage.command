#!/bin/zsh
set -u
HERE="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
source "$HERE/ensure_python.zsh"
PY="$(ssb_ensure_python)" || PY=""
if [[ -z "$PY" ]]; then
  print -u2 'Python setup failed. See the message above.'
else
  "$PY" "$HERE/manager.py"
fi
read 'reply?Press Return to close...'
