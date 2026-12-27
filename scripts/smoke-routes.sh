#!/usr/bin/env bash
# Checks that every old tab address lands on its new home at 1440 and 390 wide: the app in demo mode (fictional data) on
# an empty data directory and an internal Docker network, driven by Playwright on the same network. With `clicks` it presses
# every button instead (smoke-clicks.py), and with `setup` it goes through setup in an app of one's own (smoke-setup.py).
set -euo pipefail
top=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
run=jh-routes-$$
demo=1
[ "${1:-}" = setup ] && demo=
data=$(mktemp -d)
chmod 777 "$data"
trap 'docker rm -f "$run" >/dev/null 2>&1; docker network rm "$run" >/dev/null 2>&1; docker rmi "$run" >/dev/null 2>&1; rm -rf "$data"' EXIT
docker build -q --build-arg CODEX=0 -t "$run" "$top" >/dev/null
printf 'FROM mcr.microsoft.com/playwright/python:v1.58.0-noble\nRUN pip install -q --break-system-packages playwright==1.58.0\n' |
    docker build -q -t jh-routes-runner - >/dev/null
docker network create --internal "$run" >/dev/null
docker run -d --name "$run" --network "$run" --network-alias dashboard -e DEMO="$demo" -v "$top:/app:ro" -v "$data:/data" -w /data \
    "$run" python -u /app/backend/server.py >/dev/null
docker run --rm --network "$run" -v "$top/scripts:/scripts:ro" jh-routes-runner \
    sh -c 'for i in $(seq 60); do python -c "import urllib.request as u; u.urlopen(u.Request(\"http://dashboard:8000/setup\", headers={\"Host\": \"dashboard:8000\"}))" 2>/dev/null && break; sleep 1; done; python /scripts/smoke-'"${1:-routes}"'.py'
