#!/bin/sh
# Linux manager entry point; no system Python installation or sudo.
set -eu
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(uname -s)" = Linux ] || fail "Linux only."
case "$(uname -m)" in
  x86_64) arch=x86_64 ;;
  aarch64|arm64) arch=aarch64 ;;
  *) fail "Unsupported CPU architecture." ;;
esac
# Initial target: glibc Linux, not Alpine/musl.
getconf GNU_LIBC_VERSION >/dev/null 2>&1 || fail "A glibc-based Linux distribution is required."
usable() { "$1" -c 'import sys,ssl,venv,ensurepip; assert (3,10) <= sys.version_info[:2] < (3,14)' >/dev/null 2>&1; }
base="$HOME/.local/share/ssb-speech-lab/runtimes"
runtime="$base/python-3.11.18-$arch"
py="$runtime/python/bin/python3.11"
if usable "$py"; then
  exec "$py" "$HERE/linux_manager.py" "$@"
fi
if [ "${SSB_FORCE_PRIVATE_PYTHON:-0}" != 1 ]; then
  for name in python3.12 python3.11 python3.13 python3.10 python3; do
    candidate=$(command -v "$name" 2>/dev/null) || continue
    if usable "$candidate"; then
      exec "$candidate" "$HERE/linux_manager.py" "$@"
    fi
  done
fi
[ ! -e "$runtime" ] || fail "Private Python is unusable: move $runtime aside and retry."
for cmd in curl jq sha256sum tar mktemp; do
  command -v "$cmd" >/dev/null 2>&1 || fail "Missing $cmd; install it with your Linux package manager."
done
mkdir -p "$base"
tmp=$(mktemp -d "$base/.download.XXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
asset="cpython-3.11.18+20261215-$arch-unknown-linux-gnu-install_only.tar.gz"
api=https://api.github.com/repos/astral-sh/python-build-standalone/releases/tags/20261215
curl -fsSL --proto '=https' --tlsv1.2 "$api" -o "$tmp/release.json"
digest=$(jq -er --arg asset "$asset" '.assets[] | select(.name == $asset) | .digest | select(type == "string" and test("^sha256:[a-f0-9]{64}$"))' "$tmp/release.json") || fail "No verified SHA-256 metadata for this runtime."
printf '%s\n' "Downloading private Python 3.11.18 for $arch ..." >&2
curl -fL --proto '=https' --tlsv1.2 "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/$asset" -o "$tmp/runtime.tar.gz"
printf '%s  %s\n' "$digest" "$tmp/runtime.tar.gz" | sed 's/^sha256://' | sha256sum -c - >&2
tar -xzf "$tmp/runtime.tar.gz" -C "$tmp"
usable "$tmp/python/bin/python3.11" || fail "Downloaded Python is incompatible with this Linux system."
mkdir "$runtime"
mv "$tmp/python" "$runtime/python"
usable "$py" || fail "Private Python failed final runtime check."
"$py" "$HERE/linux_manager.py" "$@"
