# Sourced by Manage.command. Print only the selected interpreter on stdout.
function ssb_ensure_python() {
  setopt localoptions localtraps
  local os arch base runtime candidate version archive url digest temp actual
  os="$(/usr/bin/sw_vers -productVersion)" || return 1
  autoload -Uz is-at-least
  if ! is-at-least 10.15 "$os"; then
    print -u2 "SSB Manager requires macOS 10.15 or later (found $os)."
    return 1
  fi
  arch="$(/usr/bin/uname -m)"
  case "$arch" in
    x86_64) digest=7131faaefc67e6ac91fe6358c332997b1978e8bffc4d7f876f6c4cc9405b9be3 ;;
    arm64) digest=d9fcb9ccd4e3bc66bc775bdf595789bc5bd1a12716d2742a0f071e7f8502446f ;;
    *) print -u2 "Unsupported Mac architecture: $arch"; return 1 ;;
  esac
  base="$HOME/Library/Application Support/SSB Speech Lab/Manager"
  runtime="$base/python-3.11.18-$arch"
  if [[ -x "$runtime/python/bin/python3.11" ]] &&
     "$runtime/python/bin/python3.11" -c 'import ssl, venv, ensurepip' >/dev/null 2>&1; then
    print -r -- "$runtime/python/bin/python3.11"
    return 0
  fi
  local -a candidates
  if [[ "$os" == 10.15* ]]; then
    candidates=(python3.11 python3.10)
  else
    candidates=(python3.12 python3.11 python3.13 python3.10 python3)
  fi
  for version in "${candidates[@]}"; do
    candidate="$(command -v "$version" 2>/dev/null)" || continue
    if "$candidate" -c 'import sys,ssl,venv,ensurepip; assert (3,10) <= sys.version_info[:2] < (3,14)' >/dev/null 2>&1; then
      print -r -- "$candidate"
      return 0
    fi
  done
  if [[ -e "$runtime" ]]; then
    print -u2 "The private Python runtime at $runtime is unusable. Move it aside and retry."
    return 1
  fi
  [[ "$arch" == arm64 ]] && arch=aarch64
  archive="cpython-3.11.18+20261215-$arch-apple-darwin-install_only.tar.gz"
  url="https://github.com/astral-sh/python-build-standalone/releases/download/20261215/${archive/+/%2B}"
  print -u2 "No compatible Python found for macOS $os. Downloading private Python 3.11.18."
  /bin/mkdir -p "$base" || return 1
  temp="$(/usr/bin/mktemp -d "$base/.python-download.XXXXXX")" || return 1
  trap '/bin/rm -rf "$temp"' EXIT
  if ! /usr/bin/curl --fail --location --proto '=https' --tlsv1.2 --progress-bar "$url" -o "$temp/runtime.tar.gz"; then
    print -u2 "Python download failed. Check your internet connection."
    return 1
  fi
  actual="$(/usr/bin/shasum -a 256 "$temp/runtime.tar.gz")" || return 1
  if [[ "${actual%% *}" != "$digest" ]]; then
    print -u2 "Python checksum mismatch. Download discarded."
    return 1
  fi
  /usr/bin/tar -xzf "$temp/runtime.tar.gz" -C "$temp" || return 1
  if ! "$temp/python/bin/python3.11" -c 'import ssl,venv,ensurepip; import sys; assert sys.version_info[:2] == (3,11)' >/dev/null 2>&1; then
    print -u2 "Downloaded Python cannot run on this Mac."
    return 1
  fi
  /bin/mkdir "$runtime" || return 1
  /bin/mv "$temp/python" "$runtime/python" || return 1
  "$runtime/python/bin/python3.11" -c 'import ssl,venv,ensurepip' >/dev/null 2>&1 || {
    print -u2 "Private Python failed its runtime check."
    return 1
  }
  print -r -- "$runtime/python/bin/python3.11"
}
