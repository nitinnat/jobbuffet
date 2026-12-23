#!/bin/bash
# Checks install.sh on a CI Mac or Linux against the build in desktop/dist/app. Never run it on a computer you use.
set -euo pipefail
cd "$(dirname "$0")"
[ "${CI:-}" = true ] || { echo 'this installs, updates and deletes the app: CI only' >&2; exit 1; }
if [ "$(uname -s)" = Darwin ]; then
  app="$HOME/Applications/Jobbasaur.app" program="$HOME/Applications/Jobbasaur.app/Contents/MacOS/Jobbasaur" data="$HOME/Library/Application Support/Jobbasaur"
else
  app="$HOME/.local/opt/jobbasaur" program="$HOME/.local/opt/jobbasaur/jobbasaur" data="$HOME/.config/Jobbasaur"
fi
say() { echo "[install] $*"; }
wait_for() { for _ in $(seq 60); do eval "$1" && return; sleep 1; done; say "gave up waiting: $1"; exit 1; }
served() { curl -fs "http://127.0.0.1:$(cat "$data/port")/health" >/dev/null; }
quit() { pkill -TERM -o -f "^$program"; wait_for "! pgrep -f '^$app/' >/dev/null"; }

python3 -m http.server 8099 --bind 127.0.0.1 --directory dist/app >/dev/null 2>&1 &
trap 'kill $(jobs -p)' EXIT
wait_for "curl -fs '$JOBBASAUR_URL/SHA256SUMS' >/dev/null"

if [ "${1:-}" = uninstall ]; then
  sh dist/app/install.sh --uninstall
  [ ! -e "$app" ] && [ -f "$data/data/marker" ] && say 'uninstalled, data kept'
  sh dist/app/install.sh
  wait_for served
  sh dist/app/install.sh --uninstall --delete-data
  [ ! -e "$app" ] && [ ! -e "$data" ] && say 'uninstalled with its data'
  exit
fi

cp dist/app/SHA256SUMS sums
sed 's/^......../00000000/' sums > dist/app/SHA256SUMS
if sh dist/app/install.sh; then say 'a wrong checksum was accepted'; exit 1; fi
[ ! -e "$app" ] && say 'a wrong checksum installs nothing'
mv sums dist/app/SHA256SUMS

curl -fsSL "file://$PWD/dist/app/install.sh" | sh
wait_for served
say 'installed, opened by the installer and answering'
touch "$data/data/marker"
sh dist/app/install.sh
wait_for served
[ -f "$data/data/marker" ] && say 'updated while open, data kept'
quit
say 'quit, no process left'
if [ "$(uname -s)" != Darwin ]; then
  desktop-file-validate "$HOME/.local/share/applications/jobbasaur.desktop"
  [ -s "$app/.DirIcon" ] && say 'menu entry and icon in place'
  exit
fi

say "Gatekeeper: $(spctl --status 2>&1)"
if grep -q com.apple.quarantine <<< "$(xattr -lr "$app")"; then say 'quarantined'; exit 1; else say 'no com.apple.quarantine on the app'; fi
codesign --verify --deep --strict "$app"
codesign -dv "$app" 2>&1 | grep -E '^(Signature|Identifier|TeamIdentifier)'
say "spctl on the installed app: $(spctl -a -vv "$app" 2>&1 | tr '\n' ' ')"

# the same app as a browser would leave it, to see whether this Mac blocks it
mkdir -p "$RUNNER_TEMP/browser"
ditto "$app" "$RUNNER_TEMP/browser/Jobbasaur.app"
xattr -w com.apple.quarantine "0081;$(printf %x "$(date +%s)");Safari;" "$RUNNER_TEMP/browser/Jobbasaur.app"
open "$RUNNER_TEMP/browser/Jobbasaur.app" & # waits for the answer to Gatekeeper's question
sleep 15
if pgrep -f 'Jobbasaur.app/Contents/Resources/server/' >/dev/null; then say 'a quarantined copy opened too: Gatekeeper does not act on this runner'; else say 'a quarantined copy was held back'; fi
screencapture -x dist/quarantined.png || true
pkill -KILL -f 'browser/Jobbasaur.app' || true
