#!/bin/bash
# Starts the AppImage, unpacked and without FUSE, in containers of other distributions: only their own libraries and the app.
set -uo pipefail
image=$(ls "$(dirname "$0")"/dist/app/*.AppImage)
debian='apt-get update && apt-get install -y curl procps xvfb xauth util-linux libnss3 libgbm1 libxss1 libxtst6 $(apt-cache show libgtk-3-0t64 >/dev/null 2>&1 && echo libgtk-3-0t64 libasound2t64 || echo libgtk-3-0 libasound2)'
fedora='dnf install -y curl procps-ng xorg-x11-server-Xvfb xorg-x11-xauth util-linux nss mesa-libgbm libXScrnSaver libXtst gtk3 alsa-lib'
failed=0
try() {
  docker run --rm -v "$(realpath "$image")":/app.AppImage:ro "$1" bash -c "($2) >/dev/null 2>&1"' || exit 3
    cp /app.AppImage /run/a && cd /run && ./a >/tmp/direct 2>&1; echo "run directly without FUSE: $(head -n 1 /tmp/direct)"
    ./a --appimage-extract >/dev/null
    xvfb-run -a squashfs-root/AppRun >/tmp/log 2>&1 &
    for _ in $(seq 60); do sleep 1; curl -fs "http://127.0.0.1:$(cat ~/.config/Jobbasaur/port 2>/dev/null)/health" >/dev/null && break; done || true
    curl -fs "http://127.0.0.1:$(cat ~/.config/Jobbasaur/port)/setup" | grep -q "\"needed\": true" || { tail -20 /tmp/log; exit 1; }
    pkill -TERM -o -f "^/run/squashfs-root/jobbasaur"
    for _ in $(seq 20); do pgrep -f "^/run/squashfs-root/" >/dev/null || exit 0; sleep 1; done; exit 2'
  code=$?
  echo "[distros] $1: $([ $code = 0 ] && echo 'started, answered and quit' || echo "failed ($code)")"
  [ $code = 0 ] || failed=1
}
for name in ubuntu:20.04 ubuntu:24.04 ubuntu:26.04 debian:12 debian:13; do try $name "$debian"; done
try fedora:latest "$fedora"
exit $failed
