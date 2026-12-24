#!/usr/bin/env bash
# Sets up a data directory (DATA_DIR, default ../job-hunt-data beside the checkout) as its own private git repository.
# No remote is added. Secrets and backups are ignored so they never enter its history.
set -euo pipefail
code=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "${1:-${DATA_DIR:-$code/../job-hunt-data}}"
data=$(cd "${1:-${DATA_DIR:-$code/../job-hunt-data}}" && pwd -P)
case "$data/" in "$(cd "$code" && pwd -P)/"*) echo "[init-data] $data is inside the code checkout; pick a folder outside it" >&2; exit 1 ;; esac
[ -d "$data/.git" ] || git -C "$data" init -q -b main
[ -f "$data/.gitignore" ] || cat > "$data/.gitignore" <<'IGNORE'
# secrets: API keys, sign-ins and tokens
llm-settings.json
gmail.key
.env
*.key
.feedback-hook
.codex/
codex-home/
auth.json
# backups the app and the migration write, and temporary files
backups/
research/backups/
vetted/backup-*/
*-backup-*.json
*.tmp
jobbasaur.db-*
.DS_Store
IGNORE
echo "[init-data] $data"
