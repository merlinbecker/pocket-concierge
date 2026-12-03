-- Eine Ansicht mit Fenster als Tile-Raster (Spec 033, Spec 042, Profil playdate-400x240):
-- Basis = neueste Hülle mit ansicht "basis" (Tageskarte), darüber die Fenster, älteste zuerst.
-- Fokus ist lokal (XOR Bit 12 auf der Spanne des Fokusziels), läuft mit ▲▼/Kurbel um.
-- A auf einem Fokusziel schickt a an /interaction und setzt sofort die Vormerkung p;
-- choose schließt das Fenster, close auch. B schließt das oberste Fenster.
-- Gezeichnet wird nur bei Änderung (View.dirty oder anderer Statustext).

View = { dirty = true }

local WIN_X <const>, WIN_Y <const>, WIN_H <const> = 2, 1, 13   -- Fenster 46×13 ab (2, 1)
local IDLE_ST <const> = { 8, 2, 46 }

local base = { idx = 1, ident = nil }
local win = { idx = 1, ident = nil, scroll = 0, key = nil }
local lastStatus = nil
local idle = nil

local function ident(f)
  if type(f) ~= "table" then return nil end
  if f.a then return tostring(f.a.item or f.a.value or "") .. "|" .. tostring(f.a.action or "") end
  if f.close then return "close" end
  return nil
end

-- Fokusziele mit gleichem a.item bzw. a.value (Aktion egal: check wird nach dem Abhaken uncheck)
local function sameTarget(f, id)
  if not id or not f then return false end
  local mine = ident(f)
  if not mine then return false end
  return mine:match("^(.*)|") == id:match("^(.*)|")
end

local function targets(env) return env and type(env.r.f) == "table" and env.r.f or {} end

function View.basis()
  for i = #Inbox.cards, 1, -1 do
    local c = Inbox.cards[i]
    if c.ansicht == "basis" then return c end
  end
  return nil
end

function View.windows()
  local out = {}
  for _, c in ipairs(Inbox.cards) do
    if c.ansicht ~= "basis" then out[#out + 1] = c end
  end
  return out
end

local function idleRaster()
  if idle then return idle end
  idle = Tiles.raster(Tiles.COLS, Tiles.ROWS)
  Tiles.center(idle, 5, "A halten und sprechen")
  Tiles.center(idle, 6, "Kurbel: Einträge wählen")
  idle.st = IDLE_ST
  return idle
end

-- aktive Ebene: oberstes Fenster, sonst Basis
local function active()
  local w = View.windows()[1]
  if w then
    if win.key ~= (w.key or w.id) then
      win.idx, win.ident, win.scroll, win.key = 1, nil, 0, w.key or w.id
    end
    return w, win, true
  end
  return View.basis(), base, false
end

-- Fokus nach neuer Fassung halten: gleiches Ziel, sonst gleiche Stelle (begrenzt)
local function resolve(env, sel)
  local fs = targets(env)
  if #fs == 0 then sel.idx = 0; return end
  if sel.ident then
    for i, f in ipairs(fs) do
      if sameTarget(f, sel.ident) then sel.idx = i; sel.ident = ident(f); return end
    end
  end
  if sel.idx < 0 then sel.idx = 0 end
  if sel.idx > #fs then sel.idx = #fs end
  sel.ident = fs[sel.idx] and ident(fs[sel.idx]) or nil
end

local function visibleSet(rows)
  local set = {}
  for _, y in ipairs(rows) do set[y] = true end
  return set
end

local function windowRows(env, scroll)
  return Tiles.rows(env.r, WIN_H, scroll)
end

-- Ein Schritt nach oben (-1) oder unten (+1)
function View.step(d)
  local env, sel, isWin = active()
  if not env then return end
  resolve(env, sel)
  local fs = targets(env)
  View.dirty = true
  if not isWin or env.r.h <= WIN_H then
    if #fs == 0 then return end
    local i = sel.idx == 0 and (d > 0 and 1 or #fs) or ((sel.idx - 1 + d) % #fs) + 1
    sel.idx, sel.ident = i, ident(fs[i])
    return
  end
  -- hohes Fenster: Ziele nur wählen, wenn sichtbar; sonst zeilenweise scrollen; am Ende umlaufen
  local rows, max, scroll = windowRows(env, sel.scroll)
  sel.scroll = scroll
  local vis = visibleSet(rows)
  local cand = nil
  if sel.idx > 0 then
    cand = sel.idx + d
  else
    for i = (d > 0 and 1 or #fs), (d > 0 and #fs or 1), d do
      if vis[fs[i].y] then cand = i; break end
    end
  end
  if cand and fs[cand] and vis[fs[cand].y] then
    sel.idx, sel.ident = cand, ident(fs[cand])
    return
  end
  if (d > 0 and scroll < max) or (d < 0 and scroll > 0) then
    sel.scroll = scroll + d
    rows = windowRows(env, sel.scroll)
    vis = visibleSet(rows)
    if sel.idx > 0 and not vis[fs[sel.idx].y] then sel.idx, sel.ident = 0, nil end
    return
  end
  -- umlaufen
  sel.scroll = d > 0 and 0 or max
  vis = visibleSet((windowRows(env, sel.scroll)))
  sel.idx, sel.ident = 0, nil
  for i = (d > 0 and 1 or #fs), (d > 0 and #fs or 1), d do
    if vis[fs[i].y] then sel.idx, sel.ident = i, ident(fs[i]); break end
  end
end

-- Spec 045: Schließen meldet „close“ an den Server, damit das Fenster nie wiederkommt (auch nicht nach
-- einem Neustart oder Neuabruf). Nach einer Auswahl (sent = true) schließt der Server es schon selbst.
function View.close(sent)
  local w = View.windows()[1]
  if not w then return false end
  if not sent and w.id ~= nil then Outbox.addInteraction(w.id, { action = "close" }) end
  Inbox.remove(w)
  win.key = nil
  View.dirty = true
  return true
end

-- A tippen: Fokusziel aktivieren (Vertrag § 2, Regel 3)
function View.activate()
  local env, sel = active()
  if not env then return end
  resolve(env, sel)
  local f = targets(env)[sel.idx]
  if not f then return end
  if f.close then View.close(); return end
  if type(f.a) ~= "table" then return end
  Outbox.addInteraction(env.id, f.a)
  local r = env.r
  for _, c in ipairs(type(f.p) == "table" and f.p or {}) do   -- Vormerkung [x, y, id] sofort setzen
    local x, y, id = c[1], c[2], c[3]
    if x and y and id and x >= 0 and x < r.w and y >= 0 and y < r.h then r.t[y * r.w + x + 1] = id end
  end
  Inbox.save()
  View.dirty = true
  if f.a.action == "choose" then View.close(true) end
end

function View.hasCards() return View.basis() ~= nil or View.windows()[1] ~= nil end

-- Zeichnen bei Änderung; status = Text für das Feld st der Basis
function View.update(status)
  status = status or ""
  if not View.dirty and status == lastStatus then return false end
  View.dirty, lastStatus = false, status
  local env, sel, isWin = active()
  if env then resolve(env, sel) end
  local b = View.basis()
  local br = b and b.r or idleRaster()
  local bfocus = (not isWin and env) and targets(env)[sel.idx] or nil
  local rows = Tiles.rows(br, Tiles.ROWS, 0)
  playdate.graphics.clear(playdate.graphics.kColorWhite)
  Tiles.draw(br, 0, 0, { key = "base", rows = rows, focus = bfocus, status = Tiles.text(status) })
  if isWin then
    local wrows, _, scroll = windowRows(env, sel.scroll)
    sel.scroll = scroll
    local y0 = WIN_Y + math.max(0, (WIN_H - #wrows) // 2)
    local f = targets(env)[sel.idx]
    -- Fokus in Bildschirmzeilen umrechnen: Ziel nur markieren, wenn seine Zeile sichtbar ist
    Tiles.draw(env.r, WIN_X * Tiles.CW, y0 * Tiles.CH, { key = "win", rows = wrows, focus = f })
  end
  return true
end
