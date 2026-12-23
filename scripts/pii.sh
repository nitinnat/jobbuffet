#!/usr/bin/env bash
# Keeps secrets and the owner's identifiers out of git. Prints path:line for each finding, never the matched text.
#   scripts/pii.sh denylist        rebuild DATA_DIR/pii-denylist.txt from DATA_DIR (read-only)
#   scripts/pii.sh staged          gitleaks and the denylist over staged changes (pre-commit)
#   scripts/pii.sh push            the same over the commits being pushed (pre-push; reads the hook's stdin)
#   scripts/pii.sh tree            the denylist over every tracked file
# The denylist is PII_DENYLIST_FILE, else DATA_DIR/pii-denylist.txt (DATA_DIR defaults to job-hunt-data beside the
# main checkout). It never enters this repo.
set -euo pipefail
GITLEAKS=ghcr.io/gitleaks/gitleaks:v8.28.0@sha256:cdbb7c955abce02001a9f6c9f602fb195b7fadc1e812065883f695d1eeaba854
PYTHON=python:3.12-alpine@sha256:cacea6413405af7efdaae645a67f890109dc8a3b5f138162491a2e56e87306a8
top=$(git rev-parse --show-toplevel)
common=$(cd "$(git rev-parse --git-common-dir)" && pwd -P)
data=${DATA_DIR:-$(dirname "$common")/../job-hunt-data}
denylist=${PII_DENYLIST_FILE:-$data/pii-denylist.txt}
cd "$top"

gitleaks() {
    docker run --rm --network none -v "$top:$top:ro" -v "$common:$common:ro" -w "$top" \
        -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0='*' "$GITLEAKS" \
        git --redact --no-banner --log-level error --report-format template \
        --report-template scripts/gitleaks.tmpl --report-path - "$@" .
}

scan() {
    if [ ! -f "$denylist" ]; then
        echo "[pii] no denylist at $denylist; identifier scan skipped (scripts/pii.sh denylist builds it)" >&2
        cat >/dev/null
        return 0
    fi
    docker run --rm -i --network none -v "$top:/repo:ro" -v "$(cd "$(dirname "$denylist")" && pwd -P)/$(basename "$denylist"):/denylist:ro" \
        -w /repo "$PYTHON" python scripts/pii_scan.py /denylist "$@"
}

case ${1:-} in
denylist)
    docker run --rm --network none -v "$top/scripts:/scripts:ro" -v "$(cd "$data" && pwd -P):/data:ro" -w /data "$PYTHON" \
        python /scripts/build-denylist.py > "$denylist.tmp"
    mv "$denylist.tmp" "$denylist"
    echo "[pii] $(grep -vc '^#' "$denylist") identifiers in $denylist"
    ;;
staged)
    status=0
    gitleaks --pre-commit --staged || status=1
    git diff --cached -U0 --no-color --no-ext-diff | scan --diff || status=1
    [ $status = 0 ] || echo "[pii] commit blocked: remove the findings above (path:line)" >&2
    exit $status
    ;;
push)
    status=0
    while read -r _ local _ remote; do
        [ "$local" = 0000000000000000000000000000000000000000 ] && continue
        range="$local --not --remotes"
        [ "$remote" = 0000000000000000000000000000000000000000 ] || range="$remote..$local"
        gitleaks --log-opts="$range" || status=1
        # shellcheck disable=SC2086
        git log -p -U0 --no-color --no-ext-diff --format= $range | scan --diff || status=1
    done
    [ $status = 0 ] || echo "[pii] push blocked: remove the findings above (path:line)" >&2
    exit $status
    ;;
tree)
    files=()
    while IFS= read -r -d '' f; do [ -f "$f" ] && files+=("$f"); done < <(git ls-files -z)
    scan "${files[@]}" </dev/null
    ;;
*)
    sed -n '2,8p' "$0"
    exit 2
    ;;
esac
