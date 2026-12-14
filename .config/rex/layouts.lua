-- tmuxinator-style layouts for Rex. Layout files live in ~/.config/rex/layouts/NAME.lua.
-- A layout is { root?, windows = { { name, root?, layout?, panes = { { label?, cmd? } } } } }.
-- main-horizontal: first pane on top (80%), the rest side by side below. main-vertical: mirrored.
local M = {}
local HOME = os.getenv("HOME")
local DIR = HOME .. "/.config/rex/layouts"
local ZSH = "/opt/homebrew/bin/zsh"
local SHELL = "com.superlogical.terminal.shell"

local function expand(p)
  if p and p:sub(1, 1) == "~" then return HOME .. p:sub(2) end
  return p
end

-- -ic reads ~/.zshrc so aliases (v, ts, psw...) work; exec keeps a shell open after the command, like tmuxinator.
local function block(p, root)
  local opts = { cwd = expand(root) }
  if p.cmd then opts.command = { ZSH, "-ic", p.cmd .. "; exec " .. ZSH .. " -i" } end
  return rex.layout.block{ flavor = SHELL, options = opts, label = p.label }
end

-- n items in a row, each getting an equal share
local function chain(items, join, i)
  i = i or 1
  local n = #items - i + 1
  if n == 1 then return items[i] end
  return join(1 / n, items[i], chain(items, join, i + 1))
end

local function window_layout(w, root)
  local ps = {}
  for i, p in ipairs(w.panes) do ps[i] = block(p, w.root or root) end
  if #ps == 1 then return ps[1] end
  local main = table.remove(ps, 1)
  if w.layout == "main-vertical" then
    return rex.layout.horizontal(0.5, main, chain(ps, rex.layout.vertical))
  end
  return rex.layout.vertical(0.8, main, chain(ps, rex.layout.horizontal))
end

function M.names()
  local r = rex.exec{ "ls", DIR }
  local out = {}
  for f in (r.stdout or ""):gmatch("[^\n]+") do
    local n = f:match("^(.+)%.lua$")
    if n and n:sub(1, 1) ~= "_" then out[#out + 1] = n end
  end
  return out
end

-- first window with this label in any session (like the old tmux picker)
local function find(label)
  local list = rex.call("session.list") or {}
  for _, s in ipairs(list.sessions or {}) do
    local view = rex.call("session.view", { session_id = s.session_id }) or {}
    for _, w in ipairs(view.windows or {}) do
      if w.label == label then return s.session_id, w.window_id end
    end
  end
end

function M.open(name)
  local ok, cfg = pcall(dofile, DIR .. "/" .. name .. ".lua")
  if not ok or type(cfg) ~= "table" then error("layout " .. name .. ": " .. tostring(cfg), 0) end
  local sid, wid = find(cfg.windows[1].name)
  if sid then
    rex.client.queue("session.select", { session_id = sid, window_id = wid })
    return
  end
  for i, w in ipairs(cfg.windows) do
    rex.session.new_window{ window_label = w.name, layout = window_layout(w, cfg.root), focus = (i == 1) }
  end
end

function M.pick()
  local items = {}
  for _, n in ipairs(M.names()) do items[#items + 1] = { id = n, title = n } end
  local id = rex.ui.pick{ title = "Layout", placeholder = "Filter layouts", items = items }
  if id then M.open(id) end
end

return M
