#!/usr/bin/env bash
# Pick a tmuxinator project; jump to its first window if already open, else start it.
dir=$HOME/.config/tmuxinator
name=$(ls "$dir" | sed -n 's/\.yml$//p' | fzf --tmux 20%,20%) || exit 0
# ponytail: matches on the project's first window name only, across all sessions
win=$(awk '/^windows:/{f=1;next} f && /^ *- /{sub(/^ *- */,""); sub(/:.*/,""); print; exit}' "$dir/$name.yml")
id=$(tmux list-windows -a -F '#{window_id} #{window_name}' | awk -v w="$win" 'index($0,$1" ")==1 && substr($0,length($1)+2)==w{print $1; exit}')
if [ -n "$id" ]; then
  tmux switch-client -t "$id"
else
  TMUXINATOR_CONFIG=$dir tmuxinator start "$name" --append --suppress-tmux-version-warning
fi
