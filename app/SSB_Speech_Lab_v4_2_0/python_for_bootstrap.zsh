# Source from macOS launchers. Do not use Python binaries from other releases.
# Prefer Python 3.12 when available (this is not activated into the shell).
function ssb_find_python() {
  local c p result
  if [[ -n "${SSB_BOOTSTRAP_PYTHON:-}" ]]; then
    c="$SSB_BOOTSTRAP_PYTHON"
    [[ -x "$c" ]] || { print -u2 "Configured SSB_BOOTSTRAP_PYTHON is not executable: $c"; return 1; }
    "$c" -c 'import sys; assert (3,10) <= sys.version_info[:2] < (3,14)' >/dev/null 2>&1 || return 1
    print -r -- "$c"
    return 0
  fi
  for p in python3.12 python3.11 python3.13 python3.10 python3; do
    c="$(command -v "$p" 2>/dev/null)" || continue
    [[ -x "$c" ]] || continue
    if "$c" -c 'import sys; assert (3,10) <= sys.version_info[:2] < (3,14)' >/dev/null 2>&1; then
      print -r -- "$c"
      return 0
    fi
  done
  print -u2 'Python 3.10–3.13 not found. Install Python 3.12 (python.org or Homebrew) and retry.'
  return 1
}
