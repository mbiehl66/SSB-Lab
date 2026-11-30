#!/bin/zsh
set -u
HERE="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PY=""
for candidate in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; assert (3,10)<=sys.version_info[:2]<(3,14)' 2>/dev/null; then
    PY="$(command -v "$candidate")"
    break
  fi
done
if [[ -z "$PY" ]]; then
  print -u2 'Python 3.10–3.13 is required (3.12 recommended).'
else
  "$PY" "$HERE/manager.py"
fi
read 'reply?Press Return to close...'
