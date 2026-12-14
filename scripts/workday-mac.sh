#!/bin/bash
# Fetch the Workday boards and push them, so the hourly GitHub run can use them (Workday rate-limits most
# GitHub-hosted runners). Runs from its own clone, made by scripts/install-workday-mac.sh, every hour.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin"
cd "$(dirname "$0")/.."
echo "== $(date -u '+%Y-%m-%d %H:%M:%S') UTC"
git pull -q --rebase
uv run --no-dev python -m job_watch.workday_cache
git add state/workday_cache.json
git diff --cached --quiet && { echo "no change"; exit 0; }
git commit -q -m "Update Workday jobs (fetched on a Mac)"
# The hourly run commits too; if it got in first, rebase on it and try again.
for _ in 1 2 3; do git pull -q --rebase && git push -q && { echo "pushed"; exit 0; }; sleep 20; done
echo "push failed" >&2; exit 1
