#!/usr/bin/env bash
# Model-checks the TLA+ specs in specs/ with TLC in Docker. <Spec>.cfg and <Spec>.<name>.cfg must hold;
# <Spec>.bug-<name>.cfg model main before a fix and must end in a violation. Arguments filter configs by prefix.
set -uo pipefail
cd "$(dirname "$0")/.."
image=jh-tlc
docker build -q -t "$image" specs >/dev/null || exit 1
failed=0
for config in specs/*.cfg; do
    name=$(basename "$config")
    module=${name%%.*}
    if (($#)) && ! printf '%s\n' "$@" | grep -qx "${name%.cfg}\|$module"; then
        continue
    fi
    started=$(date +%s)
    output=$(docker run --rm -v "$PWD/specs":/specs:ro "$image" java -XX:+UseParallelGC -cp /opt/tla2tools.jar \
        tlc2.TLC -workers auto -metadir /tmp/tlc -config "$name" "$module.tla" 2>&1)
    status=$?
    states=$(grep -E 'states generated, .* distinct states found' <<<"$output" | tail -1 | sed -E 's/^Progress\([0-9]+\)[^:]*: //')
    found=$(grep -E 'is violated|Temporal properties were violated|Deadlock reached' <<<"$output" | head -1)
    case $name in
        *.bug-*.cfg)
            if [[ $status -eq 12 || $status -eq 13 ]]; then verdict="violation found as expected: $found"
            else verdict="expected a violation, TLC exited $status"; failed=1; echo "$output" | tail -40; fi ;;
        *)
            if [[ $status -eq 0 ]]; then verdict=ok
            else verdict="FAILED, TLC exited $status"; failed=1; echo "$output" | tail -80; fi ;;
    esac
    echo "$name: $verdict ($(( $(date +%s) - started )) s; $states)"
done
exit $failed
