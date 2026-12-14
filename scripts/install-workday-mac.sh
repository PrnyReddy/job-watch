#!/bin/bash
# Set up the hourly Workday fetch on this Mac: a separate clone (your working copy is never touched) and a
# launchd job that runs scripts/workday-mac.sh every hour while you are logged in and the Mac is awake.
# Undo: launchctl bootout gui/$(id -u)/job-watch.workday; rm ~/Library/LaunchAgents/job-watch.workday.plist
set -euo pipefail
DIR="${JOB_WATCH_DIR:-$HOME/.local/share/job-watch-workday}"
REPO_URL="$(git -C "$(dirname "$0")/.." remote get-url origin)"
PLIST="$HOME/Library/LaunchAgents/job-watch.workday.plist"
LOG="$HOME/Library/Logs/job-watch-workday.log"
if [ -d "$DIR/.git" ]; then git -C "$DIR" pull -q --rebase; else mkdir -p "$(dirname "$DIR")"; git clone -q "$REPO_URL" "$DIR"; fi
mkdir -p "$(dirname "$PLIST")"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>job-watch.workday</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/scripts/workday-mac.sh</string></array>
  <key>StartInterval</key><integer>3600</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLIST
launchctl bootout "gui/$(id -u)/job-watch.workday" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed. Clone: $DIR  Log: $LOG"
