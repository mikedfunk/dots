#!/usr/bin/env bash
# Open (or create) a Rex session from a layout: rex-launch.sh work|home
# Replaces the tmuxinator `work` / `home` aliases. Hooks run only when the session is first created.
set -euo pipefail
name=${1:?usage: rex-launch.sh work|home}
# Outside a Rex terminal, plain `rex` finds (and autostarts) a different server than the app's, so point at the app's.
export REX_SERVER="$HOME/Library/Application Support/rex/server.sock"
if ! [ -S "$REX_SERVER" ]; then
  open -a Rex
  for _ in $(seq 30); do [ -S "$REX_SERVER" ] && break; sleep 0.5; done
fi
case "$name" in
  work) label=" Work"; first_start() { (cd ~/Code/traefik-global && docker compose up -d) && (cd ~/Code/saatchi/xdocker && make start-without-pull); } ;;
  home) label="󰋜 Home"; first_start() { (cd ~/Code/traefik-global && docker compose up -d); } ;;
  *) label="$name"; first_start() { :; } ;;
esac

sid=$(rex ls --json 2>/dev/null | jq -r --arg l "$label" '(.sessions // .)[] | select(.label == $l) | .session_id' | head -1)
if [ -z "$sid" ]; then
  new=$(rex new "$label" --json)
  sid=$(jq -r .session_id <<<"$new")
  first_win=$(jq -r '.initial_windows[0].window_id' <<<"$new")
  rex do layout_open name="$name" -s "$sid"
  rex api call session.close_window "{\"session_id\":\"$sid\",\"window_id\":\"$first_win\"}" >/dev/null # drop the blank first tab
  first_start
fi
# AppleScript "show" hangs on the Automation permission prompt, so ask the app client to switch instead.
open -a Rex
app=$(rex api call client.list | jq -r '[.clients[] | select(.info.kind == "app")][0].client_id // empty')
# needs Rex Settings > General > Remote Control; without it the session still exists, you just pick it in the app
[ -n "$app" ] && { rex -C "$app" do session.select session_id="$sid" 2>/dev/null || echo "rex-launch: turn on Rex Settings > General > Remote Control to auto-switch to $label" >&2; }
exit 0
