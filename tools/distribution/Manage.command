#!/bin/zsh
set -u
HERE="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
find_python() {
  local candidate
  local candidates
  if [[ "$(sw_vers -productVersion)" == 10.15* ]]; then
    candidates=(python3.11 python3.10 python3.12 python3.13 python3)
  else
    candidates=(python3.12 python3.13 python3.11 python3.10 python3)
  fi
  for candidate in "${candidates[@]}"; do
    if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; assert (3,10)<=sys.version_info[:2]<(3,14)' 2>/dev/null; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}
PY="$(find_python)" || PY=""
if [[ -z "$PY" ]] && [[ "$(sw_vers -productVersion)" != 10.15* ]] && command -v brew >/dev/null; then
  read 'reply?Install Python 3.12 using Homebrew? [y/N] '
  if [[ "$reply" == [yY] ]]; then
    brew install python@3.12 && PY="$(find_python)"
  fi
fi
if [[ -z "$PY" ]]; then
  print -u2 'Python 3.10–3.13 is required. On macOS 10.15, install Python 3.11 from python.org, then reopen Manager.'
else
  "$PY" "$HERE/manager.py"
fi
read 'reply?Press Return to close...'
