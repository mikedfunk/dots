#!/bin/sh
# Writes Claude Code's Notification payload to a capped sentinel file,
# but only while Juno monitoring is enabled.

if [ ! -f "$HOME/.claude/juno-monitor-enabled" ]; then
  cat >/dev/null
  exit 0
fi

tmp=$(mktemp "$HOME/.claude/.juno-needs-input.XXXXXX") || exit 0
trap 'rm -f "$tmp"' EXIT HUP INT TERM
head -c 8192 > "$tmp"
mv "$tmp" "$HOME/.claude/juno-needs-input.json"
trap - EXIT HUP INT TERM
