-- Rex config, migrated from tmux.conf (phase 1: keys). Prefix is ctrl+a, like tmux.
-- Not ported (no Rex equivalent found): prefix b sync-panes, r rotate, a last-tab, T pane-title toggle,
-- q display-panes, S/V join-pane, C-w layout picker (phase 2).

local P = "ctrl+a>"
local function key(k, action, args) rex.bind(P .. k, action, args) end

-- prefix ctrl+a sends a literal ctrl+a to the pane (tmux: bind C-a send-prefix)
key("ctrl+a", "pane.send_key", { key = "ctrl+a" })

key("shift+r", "client.config.reload") -- tmux: R reload

-- tabs (tmux windows)
key("c", "client.tab.new")
key("n", "client.tab.next")
key("p", "client.tab.previous")
key("shift+n", "client.tab.move", { direction = "forward" })  -- swap-window +1
key("shift+p", "client.tab.move", { direction = "backward" }) -- swap-window -1
key(",", "client.tab.rename")
key("shift+7", "confirm_close_tab") -- tmux: & kills the window, with a confirm
for i = 1, 9 do key(tostring(i), "client.tab.goto", { index = i }) end

-- sessions (work / home)
key("s", "session.switch")
key("shift+9", "session.previous") -- (
key("shift+0", "session.next")     -- )
key("shift+4", "session.rename")   -- $

-- panes
key("z", "pane.zoom")
key("x", "confirm_close_pane") -- tmux: x kills the pane, with a confirm
key("t", "pane.rename")
key("shift+1", "pane.move_to_new_tab") -- !
key("shift+5", "pane.split", { direction = "right" }) -- %
key("shift+'", "pane.split", { direction = "down" })  -- "
key("shift+\\", "pane.split", { direction = "right" }) -- | (pain-control)
key("-", "pane.split", { direction = "down" })
key("h", "pane.focus", { direction = "left" })
key("j", "pane.focus", { direction = "down" })
key("k", "pane.focus", { direction = "up" })
key("l", "pane.focus", { direction = "right" })
key("[", "pane.copy_mode.enter")

-- resize: H/J/K/L once, or ctrl+a r to enter a mode where H/J/K/L repeat until escape
-- (Rex has no repeat timer, and amount is percent of the split, not lines.)
local dirs = { h = "left", j = "down", k = "up", l = "right" }
rex.mode("resize", { exclusive = true })
rex.bind("resize/escape", "client.mode.exit")
for k, d in pairs(dirs) do
  key("shift+" .. k, "pane.resize", { direction = d, amount = 10 })
  rex.bind("resize/shift+" .. k, "pane.resize", { direction = d, amount = 10 })
end
key("r", "client.mode.enter", { name = "resize" })

-- tmux-style confirm before closing: type y or n in the palette, Enter picks (Escape cancels)
local function confirm_close(name, title, action)
  rex.action{
    name = name, title = title,
    run = function()
      local pick = rex.ui.pick{ title = title, items = { { id = "yes", title = "Yes" }, { id = "no", title = "No" } } }
      if pick == "yes" then rex.client.queue(action) end
    end,
  }
end
confirm_close("confirm_close_pane", "Close pane?", "pane.close")
confirm_close("confirm_close_tab", "Close tab?", "client.tab.close")

-- font: run "Font: Iosevka NFM" from the command palette (cmd+shift+p). Tune with cmd+= / cmd+-.
rex.action{
  name = "font_iosevka", title = "Font: Iosevka NFM 14",
  run = function()
    rex.client.queue("client.setting.terminal.typography.font", { value = "Iosevka Nerd Font Mono" })
    rex.client.queue("client.setting.terminal.typography.size", { value = 14 })
  end,
}

-- layouts (tmuxinator replacement): prefix ctrl+w picks one, see layouts.lua
local L = dofile(os.getenv("HOME") .. "/.config/rex/layouts.lua")
rex.action{ name = "layout_pick", title = "Open layout…", run = function() L.pick() end }
rex.action{
  name = "layout_open", title = "Open layout by name", args = { name = "string" },
  run = function(ctx, args) L.open(args.name) end,
}
key("ctrl+w", "layout_pick")

-- claude in a split on the right (tmux: o, O)
rex.action{
  name = "claude_split", title = "Claude in split",
  run = function() rex.exec{ "rex", "split", "--interactive", "--split", "right", "--ratio", "40", "--", "claude" } end,
}
rex.action{
  name = "claude_mcp_split", title = "Claude MCP in split",
  run = function() rex.exec{ "rex", "split", "--interactive", "--split", "right", "--ratio", "40", "--", "claude-mcp" } end,
}
key("o", "claude_split")
key("shift+o", "claude_mcp_split")
