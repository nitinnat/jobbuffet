#!/usr/bin/env bash
# Installs the pre-commit and pre-push hooks (scripts/pii.sh: gitleaks and the identifier denylist, both in Docker) for
# this clone and all its worktrees, and pulls the pinned images.
set -euo pipefail
cd "$(dirname "$0")/.."
hooks=$(git rev-parse --git-path hooks)
mkdir -p "$hooks"
for hook in pre-commit:staged pre-push:push; do
    cat > "$hooks/${hook%%:*}" <<HOOK
#!/usr/bin/env bash
guard="\$(git rev-parse --show-toplevel)/scripts/pii.sh"
[ -x "\$guard" ] || { echo "[pii] \$guard is missing on this branch; not checked" >&2; exit 0; }
exec "\$guard" ${hook#*:}
HOOK
    chmod +x "$hooks/${hook%%:*}"
done
grep -o '^[A-Z]*=[a-z].*@sha256:[0-9a-f]*' scripts/pii.sh | cut -d= -f2 | xargs -n1 docker pull -q
echo "[install-hooks] pre-commit and pre-push installed in $hooks; build the denylist with scripts/pii.sh denylist"
