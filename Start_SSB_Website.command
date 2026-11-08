#!/bin/bash
# Open the downloaded SSB Speech Lab website locally on macOS.
set -euo pipefail
cd "$(dirname "$0")"

fail() {
  printf '\nERROR: %s\n' "$1" >&2
  printf 'Press Return to close this window...'
  read -r _ || true
  exit 1
}

[ -f site/index.html ] || fail 'The site/ folder was not found. Download and extract the entire SSB-Lab GitHub repository, and run this file from the extracted folder.'

if [ ! -f site/media/raw.mp4 ] || [ ! -f site/assets/screenshots/01-dashboard.png ]; then
  echo 'Assembling audio, video and screenshots from the website archive...'
  parts=(site/assets-parts/part-*.bin)
  [ -f "${parts[0]}" ] || fail 'The site/assets-parts files are missing. Download the complete repository ZIP.'
  temp_zip="$(mktemp "${TMPDIR:-/tmp}/ssb-site-assets.XXXXXXXX")"
  trap 'rm -f "$temp_zip"' EXIT
  cat "${parts[@]}" > "$temp_zip" || fail 'Could not assemble the website asset archive.'
  unzip -oq "$temp_zip" -d site || fail 'The website asset archive is incomplete or damaged.'
  rm -f "$temp_zip"
  trap - EXIT
fi

[ -f site/media/raw.mp4 ] || fail 'Audio files were not extracted.'
[ -f site/assets/screenshots/01-dashboard.png ] || fail 'Screenshot files were not extracted.'

if ! command -v python3 >/dev/null 2>&1; then
  fail 'Python 3 was not found. Install Python 3 for macOS, then run this launcher again.'
fi

port=8000
if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
  fail 'Port 8000 is already in use. Stop the other local server and try again.'
fi

printf '\nStarting SSB Speech Lab at http://127.0.0.1:%s/\n' "$port"
python3 -m http.server "$port" --bind 127.0.0.1 --directory site &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' EXIT
sleep 2
kill -0 "$server_pid" 2>/dev/null || fail 'The local web server did not start. Check the Terminal output above.'
if command -v open >/dev/null 2>&1; then
  open "http://127.0.0.1:$port/"
else
  echo "Open http://127.0.0.1:$port/ in your browser."
fi
printf '\nLeave this window open while using the website. Press Control-C here to stop.\n'
wait "$server_pid"
