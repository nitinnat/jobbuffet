#!/usr/bin/env bash
# Runs what .github/workflows/ci.yml runs, a browser that presses every button and one that goes through setup, on this computer and in Docker, over the commits of this branch. Exits 1 if any
# step fails. It needs a clean checkout, since only commits are merged.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
if [ -n "$(git status --porcelain)" ]; then
    echo "[check] commit your changes first: $(git status --porcelain | wc -l | tr -d ' ') files differ from HEAD" >&2
    exit 1
fi
work=$(mktemp -d)
# its own names, so checks of two checkouts at once never test each other's code
image=jobbuffet-check-$$
trap 'rm -rf "$work"; docker rmi "$image" "$image-web" >/dev/null 2>&1' EXIT
failed=0

step() {
    local name=$1 started
    shift
    started=$(date +%s)
    if "$@" >"$work/log" 2>&1; then
        echo "[check] ok      $name ($(($(date +%s) - started)) s)"
    else
        echo "[check] FAILED  $name"
        grep -vE 'HTTP/1\.1"|^\.*\[' "$work/log" | tail -40
        failed=1
    fi
}

python() { docker run --rm --network none -v "$PWD":/app:ro -w /app -e PYTHONPATH=/app/backend "$image" python "$@"; }
node() { docker run --rm --network none -v "$PWD":/app:ro -v "$work":/work:ro -e FEEDS=/work/feeds.json "$image-web" node "$@"; }
feeds() { python /app/tests/feeds.py >"$work/feeds.json"; }
scan() { echo "HEAD $(git rev-parse HEAD) main $(git merge-base origin/main HEAD)" | scripts/pii.sh push; }

git fetch -q origin main
step 'web build' docker build -q --target web -t "$image-web" .
step 'image' docker build -q --build-arg CODEX=0 -t "$image" .
step 'unit tests, network off' python -m unittest discover -s tests
step 'feeds for the search test' feeds
step 'browser-side tests' node --test /app/desktop/fill.test.js /app/web/src/search.test.js /app/web/src/editor/changes.test.js
step 'every button on every screen' scripts/smoke-routes.sh clicks
step 'setup, once and again' scripts/smoke-routes.sh setup
step 'secrets and identifiers in the commits' scan
[ $failed = 0 ] && echo "[check] $(git rev-parse --short HEAD) passes" || echo "[check] $(git rev-parse --short HEAD) does not pass"
exit $failed
