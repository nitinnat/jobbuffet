#!/bin/sh
# Installs or updates Jobbasaur on a Mac or Linux, for this user only:   curl -fsSL <address of this file> | sh
# Removes it and keeps your data:                                        curl -fsSL <address of this file> | sh -s -- --uninstall
# Add --delete-data to remove your data too. JOBBASAUR_URL names another place holding SHA256SUMS and the app; the desktop
# workflow writes the default, its own repository's releases, into the copy it uploads.
set -eu

url=${JOBBASAUR_URL:-@RELEASES@}
case "$(uname -s)" in
  Darwin)
    system=mac
    app="$HOME/Applications/Jobbasaur.app"
    program="$app/Contents/MacOS/Jobbasaur"
    data="$HOME/Library/Application Support/Jobbasaur"
    ;;
  *)
    system=linux
    app="$HOME/.local/opt/jobbasaur"
    program="$app/jobbasaur"
    data="${XDG_CONFIG_HOME:-$HOME/.config}/Jobbasaur"
    entry="${XDG_DATA_HOME:-$HOME/.local/share}/applications/jobbasaur.desktop"
    ;;
esac

fail() {
  echo "Jobbasaur: $1" >&2
  exit 1
}

# asks the app (the oldest process of its program; the others are its helpers) to quit, then waits for its server to finish writing
quit_app() {
  pkill -TERM -o -f "^$program" || return 0
  for _ in $(seq 40); do
    pgrep -f "^$app/" >/dev/null || return 0
    sleep 0.5
  done
  fail 'the app is still open. Quit it, then run this again.'
}

uninstall() {
  quit_app
  rm -rf "$app"
  [ $system = mac ] || rm -f "$entry"
  if [ "${1:-}" = --delete-data ]; then
    rm -rf "$data" "$HOME/Library/Logs/Jobbasaur"
    echo 'Jobbasaur and its data are removed.'
  else
    echo "Jobbasaur is removed. Your data is still in $data"
  fi
}

# the file to download, by system and processor
wanted() {
  # a terminal running under Rosetta calls Apple silicon x86_64
  [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] && machine=arm64 || machine=$(uname -m)
  case "$system $machine" in
    'mac arm64') echo 'mac-arm64\.dmg' ;;
    'mac x86_64') echo 'mac-x64\.dmg' ;;
    'linux x86_64') echo 'linux-x86_64\.AppImage' ;;
    'linux aarch64') echo 'linux-arm64\.AppImage' ;;
    *) fail "there is no app for $system on $machine." ;;
  esac
}

unpack_mac() {
  hdiutil attach -quiet -nobrowse -readonly -mountpoint "$temp/disk" "$temp/$file"
  ditto "$temp/disk/Jobbasaur.app" "$app.new"
  hdiutil detach -quiet "$temp/disk"
}

# unpacked rather than kept as an AppImage, so it needs no FUSE
unpack_linux() {
  chmod +x "$temp/$file"
  (cd "$temp" && "./$file" --appimage-extract >/dev/null)
  mv "$temp/squashfs-root" "$app.new"
}

menu_entry() {
  mkdir -p "$(dirname "$entry")"
  cat > "$entry" <<END
[Desktop Entry]
Type=Application
Name=Jobbasaur
Comment=A self-hosted job search
Exec="$app/AppRun"
Icon=$app/.DirIcon
Categories=Office;
StartupWMClass=jobbasaur
END
}

install() {
  name=$(wanted)
  mkdir -p "$(dirname "$app")"
  # beside the app: /tmp may not allow programs to run
  temp=$(mktemp -d "$(dirname "$app")/.jobbasaur.XXXXXX")
  trap 'rm -rf "$temp" "$app.new"' EXIT
  curl -fsSL "$url/SHA256SUMS" -o "$temp/SHA256SUMS" || fail "no release found at $url"
  sum=$(grep -E "^[0-9a-f]{64}  Jobbasaur-[0-9A-Za-z.-]+-$name\$" "$temp/SHA256SUMS" | head -n 1)
  file=${sum#*  }
  [ -n "$file" ] || fail 'that release has no app for this computer.'
  echo "Downloading $file"
  curl -fL --progress-bar "$url/$file" -o "$temp/$file"
  command -v sha256sum >/dev/null && check=sha256sum || check='shasum -a 256'
  (cd "$temp" && echo "$sum" | $check -c - >/dev/null 2>&1) || fail 'the download does not match its checksum. Nothing was installed.'
  rm -rf "$app.new"
  unpack_$system
  quit_app
  rm -rf "$app"
  mv "$app.new" "$app"
  if [ $system = mac ]; then
    open "$app"
  else
    menu_entry
    [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || nohup "$app/AppRun" >/dev/null 2>&1 &
  fi
  echo "Jobbasaur is in $(dirname "$app") and is opening. Run this again to update it."
}

main() {
  case "${1:-}" in
    '') install ;;
    --uninstall) uninstall "${2:-}" ;;
    *) fail "unknown option $1" ;;
  esac
}

# last, so a download cut short runs nothing
main "$@"
